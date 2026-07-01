#!/usr/bin/env python3
"""
agent_mcp - narrow MCP server exposing first-class tools to the Agent FC agent.

Runs as `python3 scripts/agent_mcp.py` over stdio. Any MCP-capable agent runtime
can spawn it as a child process. Tools wrap the Python modules under
`scripts/agent/` and the schema in `scripts/agent_db.py`.

All tools return {"ok": bool, ...}.
"""

from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

sys.path.insert(0, str(Path(__file__).parent))

# These work both locally (loaded via .env) and on a server (via AGENT_ENV_FILE).
from agent import _env  # noqa: E402 - env loader (cheap; safe to keep)
from agent.image import ImageBrief, make_image, normalize_to_45  # noqa: E402
from agent.captions import (  # noqa: E402
    recaption_styled_draft as _recaption_impl,
    resolve_publish_caption,
)
from agent import news_image as ni  # noqa: E402
from agent import stylize as st  # noqa: E402
from agent import stylize_async as sta  # noqa: E402
from agent import vision_check as vc  # noqa: E402
from agent import wikimedia as wm  # noqa: E402

DATA_DIR = _env.data_dir()
DB_PATH = DATA_DIR / "db.sqlite"
QUEUE_ROOT = DATA_DIR / "queue"
IMAGES_DIR = DATA_DIR / "images"

mcp = FastMCP("agent")


# ---------- helpers ----------

def _db() -> sqlite3.Connection:
    if not DB_PATH.exists():
        raise RuntimeError(
            f"DB not found at {DB_PATH}. Run `python3 scripts/agent_db.py init` first."
        )
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def _row(r: sqlite3.Row | None) -> dict | None:
    return dict(r) if r else None


# ---------- draft lifecycle ----------

# ---------- image search tools ----------

@mcp.tool()
def search_news_images_top_n(query: str, n: int = 5, engine: str = "ddg") -> dict:
    """Search image engines, return top N candidates with metadata (NO download).
    The agent reads titles/sources/dimensions and PICKS the most relevant one,
    then calls `download_image_url` with its url. This avoids the
    'top-1-blind' relevance trap.

    `engine`: 'ddg' (no key) or 'brave' (needs BRAVE_API_KEY). 'brave' returns
    [] if key missing - caller should retry with 'ddg'."""
    try:
        results = ni.search_top_n(query, n=n, source=engine)
    except Exception as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "engine": engine, "query": query, "results": results}


@mcp.tool()
def download_image_url(url: str, filename_hint: str = "img", referer: str = "") -> dict:
    """Download a specific image URL to local disk. Use after `search_news_images_top_n`
    when you've picked the best match. `referer` defaults to engine origin if blank."""
    try:
        path = ni.download_url(url, IMAGES_DIR, filename_hint=filename_hint, referer=referer or "https://duckduckgo.com/")
    except Exception as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "path": str(path), "url": url, "image_source": "news:custom"}


@mcp.tool()
def assess_image_relevance(image_path: str, expected_subject: str) -> dict:
    """Vision-check: does the image actually show the expected subject?

    `expected_subject`: free-text description, e.g. "a person holding the
    product", "a busy city street". Uses Gemini 2.5 Flash multimodal
    (~$0.001 per call).

    Returns {ok, verdict: 'yes'|'no'|'unclear', confidence: 0-1, reason}.

    Workflow: after `download_image_url`, call this. If verdict='no', go back
    to `search_news_images_top_n` and pick a different result. If 'unclear',
    use your judgment from the title."""
    try:
        return vc.assess(image_path, expected_subject)
    except Exception as e:
        return {"ok": False, "error": str(e), "verdict": "unclear"}


@mcp.tool()
def generate_brand_image(theme_prompt: str, backend: str = "gpt_image") -> dict:
    """Last-resort fallback - generate a brand-style image from scratch.
    NO reference photo, just text-to-image. Use when:
      - search returned nothing relevant (vision check kept failing)
      - the caption is generic / abstract (no specific subject to photograph)
      - the post is about an emotional theme not a specific moment

    `backend`: 'gpt_image' (gpt-image-2, ~$0.04) or 'gemini' (gemini-3-pro-image-preview,
    ~$0.04). Outputs a 1024x1024 PNG saved to images/.

    The Agent house style preamble is auto-prepended (cinematic, muted palette,
    no text overlay - overlay happens later at stylize time)."""
    try:
        result = make_image(
            ImageBrief(prompt=theme_prompt, aspect="1:1"),
            source=backend,
            out_dir=IMAGES_DIR,
        )
    except Exception as e:
        return {"ok": False, "error": str(e)}
    return {
        "ok": True,
        "path": str(result.path),
        "backend": result.source,
        "cost_usd": result.cost_usd,
        "image_source": f"gen:{result.source}",
    }


@mcp.tool()
def search_wiki_image(query: str) -> dict:
    """Wikimedia Commons search for CC-licensed images. Captures attribution.
    Returns {ok, path, attribution, license, page_url, image_source='wikimedia'}."""
    try:
        path, top = wm.search_and_download(query, IMAGES_DIR, filename_hint="wiki")
    except Exception as e:
        return {"ok": False, "error": str(e)}
    return {
        "ok": True,
        "path": str(path),
        "attribution": top.attribution,
        "license": top.license,
        "page_url": top.page_url,
        "image_source": "wikimedia",
    }


@mcp.tool()
def search_pexels(query: str) -> dict:
    """Free Pexels stock search (good for lifestyle and location shots).
    Returns {ok, path, photographer, pexels_url, image_source='pexels'}."""
    try:
        result = make_image(
            ImageBrief(prompt=query, query=query, aspect="1:1"),
            source="pexels",
            out_dir=IMAGES_DIR,
        )
    except Exception as e:
        return {"ok": False, "error": str(e)}
    return {
        "ok": True,
        "path": str(result.path),
        "photographer": result.meta.get("photographer"),
        "pexels_url": result.meta.get("pexels_url"),
        "image_source": "pexels",
    }


# ---------- draft lifecycle ----------

@mcp.tool()
def save_draft(
    caption: str,
    image_path: str,
    image_source: str,
    image_attribution: str = "",
) -> dict:
    """Insert a post_drafts row in 'pending' status.
    Returns {ok, draft_id}."""
    attr = (image_attribution or "").strip() or None
    with _db() as conn:
        cur = conn.execute(
            """
            INSERT INTO post_drafts
              (event_id, caption, image_path, image_source, status, kind, subject_id, image_attribution)
            VALUES (0, ?, ?, ?, 'pending', 'post', 0, ?)
            """,
            (caption, image_path, image_source, attr),
        )
        draft_id = cur.lastrowid
        conn.commit()
    return {"ok": True, "draft_id": draft_id, "image_attribution": attr}


@mcp.tool()
def get_draft(draft_id: int) -> dict:
    """Read a post_drafts row."""
    with _db() as conn:
        row = conn.execute(
            "SELECT * FROM post_drafts WHERE id = ?", (int(draft_id),)
        ).fetchone()
    return {"ok": True, "draft": _row(row)} if row else {"ok": False, "error": "not found"}


@mcp.tool()
def pending_drafts() -> dict:
    """List drafts in 'pending' status (sent to the operator, awaiting yes/edit/skip)."""
    with _db() as conn:
        rows = conn.execute(
            "SELECT * FROM post_drafts WHERE status = 'pending' ORDER BY id DESC LIMIT 10"
        ).fetchall()
    return {"ok": True, "drafts": [_row(r) for r in rows]}


@mcp.tool()
def set_draft_status(draft_id: int, status: str, edit_text: str = "") -> dict:
    """Update a draft's status. Valid (agent-settable): pending, approved, edited, skipped,
    published, awaiting_post_confirm. The publish path owns posting/posted/post_unknown - the
    agent never sets those directly.
    For 'edited', pass the rewritten caption in edit_text.
    Returns {ok}."""
    valid = {"pending", "approved", "edited", "skipped", "published",
             "awaiting_post_confirm"}
    if status not in valid:
        return {"ok": False, "error": f"invalid status; want one of {sorted(valid)}"}
    with _db() as conn:
        if status == "edited" and edit_text:
            conn.execute(
                "UPDATE post_drafts SET status = ?, edit_text = ?, approved_at = datetime('now') WHERE id = ?",
                (status, edit_text, int(draft_id)),
            )
        elif status == "approved":
            conn.execute(
                "UPDATE post_drafts SET status = ?, approved_at = datetime('now') WHERE id = ?",
                (status, int(draft_id)),
            )
        else:
            conn.execute(
                "UPDATE post_drafts SET status = ? WHERE id = ?",
                (status, int(draft_id)),
            )
        conn.commit()
    return {"ok": True}


# ---------- Telegram outbound (sends approval DMs via Telegram Bot API) ----------

@mcp.tool()
def send_draft_dm(draft_id: int) -> dict:
    """Send the draft (photo + caption + 'reply yes/edit/skip' tail) to the operator.
    Persists tg_message_id on the draft row. Returns {ok, telegram_message_id}."""
    from agent.telegram import send_draft_dm as _send_draft, send_text  # local import to avoid load if unused
    _env.load()
    with _db() as conn:
        draft = conn.execute(
            "SELECT * FROM post_drafts WHERE id = ?", (int(draft_id),)
        ).fetchone()
    if not draft:
        return {"ok": False, "error": "draft not found"}
    if not draft["image_path"] or not os.path.exists(draft["image_path"]):
        return {"ok": False, "error": f"image not found at {draft['image_path']!r}"}

    body = draft["caption"]
    # Surface CC attribution in the approval DM so the operator sees what license
    # constraints the final caption will inherit. Stays out of the published caption
    # unless it's legally required (handled in stylize_async).
    attr = draft["image_attribution"] if "image_attribution" in draft.keys() else None
    if attr:
        body = f"{body}\n\n[meta] {attr}"
    body = (
        body
        + "\n\n- reply `yes` to publish · `edit: <new caption>` to rewrite · `skip` to drop"
    )

    try:
        # Use send_text + sendPhoto separately would split the message; use the existing
        # helper that does sendPhoto with caption (no inline keyboard).
        from agent.telegram import send_photo
        chat_id = int(_env.require("MJ_AGENT_CHAT_ID"))
        resp = send_photo(draft["image_path"], body, chat_id=chat_id)
    except Exception as e:
        return {"ok": False, "error": str(e)}

    msg_id = resp["result"]["message_id"]
    chat_id = resp["result"]["chat"]["id"]
    with _db() as conn:
        conn.execute(
            "UPDATE post_drafts SET tg_chat_id = ?, tg_message_id = ? WHERE id = ?",
            (str(chat_id), int(msg_id), int(draft_id)),
        )
        conn.commit()
    return {"ok": True, "telegram_message_id": msg_id, "telegram_chat_id": chat_id}


@mcp.tool()
def send_text_message(text: str) -> dict:
    """Send a plain-text message to the operator. Use sparingly - for confirmations/errors only."""
    from agent.telegram import send_text
    try:
        resp = send_text(text)
    except Exception as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "telegram_message_id": resp["result"]["message_id"]}


# ---------- stylize + publish ----------

@mcp.tool()
def stylize_image(draft_id: int, headline_color: str = "orange") -> dict:
    """Kick off the AI stylise ASYNCHRONOUSLY (Seedream v4 via fal). Returns a job_id
    in <1s; the heavy work (~30-60s) runs in a worker thread so the MCP RPC doesn't
    time out. Edits the REAL approved photo into the Agent graphic (orange bold
    headline up top, shadowed real background + glow, player in focus, 4:5).

    headline_color - MIX BY MOMENT: pass **"orange"** (default, everyday/most posts),
    **"gold"** for legacy / huge / record / GOAT moments, **"white"** for plain
    everyday takes. The brain chooses based on the story.

    Returns {ok, job_id, draft_id, status: 'queued', started: bool, poll_in_seconds}.

    Next step: call `check_stylize(job_id)` - it polls internally up to ~50s
    and returns the latest job row. Re-call until status is 'done' or 'failed'.
    On 'done' the post_drafts row is already flipped to 'published' with
    queued_path + styled_path set; call `deliver_styled_preview(draft_id)` to
    DM the operator the finished graphic.

    If a job is already in flight for this draft, returns its existing job_id
    (started=False) instead of double-spending."""
    with _db() as conn:
        draft = conn.execute(
            "SELECT id FROM post_drafts WHERE id = ?", (int(draft_id),)
        ).fetchone()
    if not draft:
        return {"ok": False, "error": "draft not found"}
    color = (headline_color or "orange").strip().lower()
    if color not in ("orange", "gold", "white"):
        color = "orange"
    return sta.submit_job(int(draft_id), headline_color=color)


@mcp.tool()
def check_stylize(job_id: str, wait_seconds: int = 50) -> dict:
    """Check (and optionally wait for) an async stylize job. Polls internally
    up to wait_seconds (default 50, capped under MCP RPC timeout) - returns
    immediately if the job already finished. Re-call if the returned status is
    still 'running' / 'queued'.

    Returns {ok, job: {job_id, draft_id, status, queue_dir, styled_path,
                       backend, cost_usd, error, started_at, finished_at}}.

    status: 'queued' | 'running' | 'done' | 'failed'
      - done   → safe to call deliver_styled_preview(draft_id)
      - failed → check `error`; usually retry once via stylize_image, else skip
      - others → call check_stylize again"""
    return sta.wait_for_terminal(job_id, max_wait_seconds=int(wait_seconds))


@mcp.tool()
def publish_raw_to_queue(draft_id: int) -> dict:
    """For drafts where the raw image IS the final (pre-designed graphics, manual stubs).
    Skips AI stylize; just copies image + caption.md to queue dir, marks published.
    Returns {ok, queue_dir, image_path}."""
    import shutil
    with _db() as conn:
        draft = conn.execute("SELECT * FROM post_drafts WHERE id = ?", (int(draft_id),)).fetchone()
    if not draft:
        return {"ok": False, "error": "draft not found"}
    raw = Path(draft["image_path"])
    if not raw.exists():
        return {"ok": False, "error": f"raw image missing: {raw}"}
    queue_dir = QUEUE_ROOT / time.strftime("%Y-%m-%d-%H%M%S")
    queue_dir.mkdir(parents=True, exist_ok=True)
    final_image = queue_dir / f"image{raw.suffix}"
    shutil.copyfile(raw, final_image)
    # Force IG-native 4:5 for photo passthroughs - but NOT a pre-designed graphic
    # graphic (a deliberate 1080x1080 layout; a 4:5 crop would clip the XI columns).
    # Gate on the validated `kind` column, not the brain-supplied image_source string.
    kind = (draft["kind"] or "").lower() if "kind" in draft.keys() else ""
    if kind != "graphic":
        try:
            final_image = normalize_to_45(final_image)
        except Exception:
            pass
    final_caption = resolve_publish_caption(dict(draft), draft["edit_text"] or draft["caption"])
    (queue_dir / "caption.md").write_text(final_caption, encoding="utf-8")
    (queue_dir / "meta.json").write_text(json.dumps({
        "draft_id": draft_id, "kind": draft["kind"] if "kind" in draft.keys() else "ft",
        "mode": "raw_passthrough", "raw_image_path": str(raw),
    }, indent=2), encoding="utf-8")
    with _db() as conn:
        conn.execute(
            "UPDATE post_drafts SET status = 'published', queued_path = ?, styled_path = ?, error = NULL WHERE id = ?",
            (str(queue_dir), str(final_image), int(draft_id)),
        )
        conn.commit()
    return {"ok": True, "queue_dir": str(queue_dir), "image_path": str(final_image)}


@mcp.tool()
def deliver_styled_preview(draft_id: int) -> dict:
    """After stylize_image succeeds, DM the styled graphic as a preview.
    Useful so the operator sees the final result before manually uploading to IG.
    Returns {ok, telegram_message_id}."""
    from agent.telegram import send_photo
    with _db() as conn:
        draft = conn.execute(
            "SELECT * FROM post_drafts WHERE id = ?", (int(draft_id),)
        ).fetchone()
    if not draft or not draft["styled_path"]:
        return {"ok": False, "error": "draft not styled yet (call stylize_image first)"}
    _env.load()
    chat_id = int(_env.require("MJ_AGENT_CHAT_ID"))
    body = (
        f"✨ Queued: {draft['queued_path']}\n"
        f"Backend: {draft['image_source']}"
    )
    try:
        resp = send_photo(draft["styled_path"], body, chat_id=chat_id)
    except Exception as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "telegram_message_id": resp["result"]["message_id"]}


@mcp.tool()
def recaption_styled_draft(draft_id: int, new_caption: str) -> dict:
    """Change ONLY the caption on an ALREADY-STYLIZED draft, reusing the approved
    image as-is. Use this - NOT stylize_image - whenever the operator has already approved the
    styled graphic and now wants different caption text.

    Re-running stylize_image would generate a brand-new image (the overlay word is
    baked in by gpt-image-2 and the gen is non-deterministic), swapping out the
    picture the operator approved. This rewrites the queued caption.md + edit_text and leaves
    the image, styled_path, queued_path and status untouched, so the next
    publish_to_instagram ships the SAME approved image with the new caption.

    Only call stylize_image again if the operator explicitly asks for a NEW image or a
    different overlay word. Returns {ok, caption, queued_path}."""
    return _recaption_impl(int(draft_id), new_caption, db_path=DB_PATH)


# ---------- Instagram publish (the FINAL step of the two-step confirm) ----------

def _set_status(draft_id: int, status: str, error: str | None = None) -> None:
    """Internal: set a draft's status (+ optional error). Used by the publish path to
    release/normalise the row on failure."""
    with _db() as conn:
        conn.execute(
            "UPDATE post_drafts SET status = ?, error = ? WHERE id = ?",
            (status, error, int(draft_id)),
        )
        conn.commit()


@mcp.tool()
def publish_to_instagram(draft_id: int) -> dict:
    """Publish a stylized draft to Instagram (the connected account). FINAL step of the two-step
    confirm: only call after deliver_styled_preview showed the operator the graphic AND they replied
    `post` / `send it`.

    Safety invariants (code-enforced, not just convention):
      - Idempotent - a draft already 'posted' (or carrying an ig_media_id) is never re-posted.
      - Gated - only a draft that reached Gate 2 ('awaiting_post_confirm', or the auto-set
        'published') can publish; a stray call on a pending/skipped draft is rejected.
      - Atomic claim - the row is flipped to 'posting' in one UPDATE before any network work,
        so a repeated `post` reply (or an agent retry) can't double-publish.
      - Uncertain outcome - if media_publish is sent but the response is lost, the draft is
        marked 'post_unknown' (NOT auto-retryable); a human reconciles so we never blind-retry
        a maybe-live post.

    Returns {ok, media_id, permalink} on success; {ok: False, error, ...} otherwise."""
    from agent import instagram as ig
    from agent import imagehost as ih

    # Idempotent atomic claim: exactly one caller may move a Gate-2 draft into 'posting'.
    with _db() as conn:
        cur = conn.execute(
            "UPDATE post_drafts SET status = 'posting' "
            "WHERE id = ? AND status IN ('awaiting_post_confirm', 'published') "
            "AND ig_media_id IS NULL",
            (int(draft_id),),
        )
        conn.commit()
        claimed = cur.rowcount == 1

    with _db() as conn:
        draft = conn.execute(
            "SELECT * FROM post_drafts WHERE id = ?", (int(draft_id),)
        ).fetchone()
    if not draft:
        return {"ok": False, "error": "draft not found"}

    if not claimed:
        status = draft["status"]
        if status == "posted" or draft["ig_media_id"]:
            return {"ok": False, "error": "already posted",
                    "media_id": draft["ig_media_id"], "permalink": draft["ig_permalink"]}
        if status == "posting":
            return {"ok": False, "error": "a publish is already in progress for this draft"}
        if status == "post_unknown":
            return {"ok": False, "error": "previous publish outcome is UNKNOWN - check "
                    "the connected account in the IG app before retrying; once reconciled, "
                    "set_draft_status back to awaiting_post_confirm (retry) or skipped (it's live)."}
        return {"ok": False, "error": f"draft not ready to post (status={status!r}); "
                "it must clear Gate 2 (reply `post` after the styled preview)."}

    styled = draft["styled_path"]
    if not styled or not os.path.exists(styled):
        _set_status(draft_id, "awaiting_post_confirm", error="not stylized (no styled_path)")
        return {"ok": False, "error": "draft not stylized yet (no styled_path) - stylize first"}

    # Defensive: guarantee 4:5 + IG-safe JPEG at publish time too. A draft stylized
    # BEFORE the normalize fix shipped still points at a square/wrong-format file; this
    # heals it on the way out. Skip pre-designed square graphics (1080x1080 by design).
    # normalize may change the extension (.png/.webp → .jpg) and delete the original,
    # so persist the new path or a failed-publish retry would hit a missing file.
    kind = (draft["kind"] or "").lower() if "kind" in draft.keys() else ""
    if kind != "graphic":
        try:
            new_styled = str(normalize_to_45(styled))
            if new_styled != styled:
                styled = new_styled
                with _db() as conn:
                    conn.execute("UPDATE post_drafts SET styled_path = ? WHERE id = ?",
                                 (styled, int(draft_id)))
                    conn.commit()
        except Exception:
            pass  # never block a publish on a resize; upload whatever we have

    # Final caption. The queued caption.md is authoritative (carries CC attribution appended
    # at stylize time). If we can't read it, re-append attribution ourselves so a CC image
    # never publishes without its legally-required credit.
    caption = None
    qd = draft["queued_path"] if "queued_path" in draft.keys() else None
    if qd:
        cap_file = Path(qd) / "caption.md"
        if cap_file.exists():
            try:
                caption = cap_file.read_text(encoding="utf-8").strip()
            except OSError:
                caption = None
    if not caption:
        caption = resolve_publish_caption(dict(draft), draft["edit_text"] or draft["caption"])
    if not caption:
        _set_status(draft_id, "awaiting_post_confirm", error="empty caption - refused blank post")
        return {"ok": False, "error": "resolved caption is empty - refusing to publish a blank post"}

    # Host the styled image at a public URL for IG to fetch.
    try:
        hosted = ih.upload_public(styled)
    except Exception as e:  # imagehost already sanitizes its message (no creds in text)
        _set_status(draft_id, "awaiting_post_confirm", error=f"image hosting failed: {e}")
        return {"ok": False, "error": f"image hosting failed: {e}"}

    # Publish (phase-aware), then ALWAYS clean up the temp upload.
    try:
        result = ig.publish_image(hosted["url"], caption)
    except ig.PublishUncertain as e:
        ih.delete(hosted.get("key", ""))
        _set_status(draft_id, "post_unknown", error=f"publish outcome UNKNOWN: {e}")
        return {"ok": False, "uncertain": True,
                "error": "publish outcome UNKNOWN (response lost). The post MAY already be "
                         "live - check the connected account before any retry."}
    except Exception as e:
        ih.delete(hosted.get("key", ""))
        _set_status(draft_id, "awaiting_post_confirm", error=f"ig publish failed: {e}")
        return {"ok": False, "error": f"ig publish failed: {e}"}
    ih.delete(hosted.get("key", ""))

    with _db() as conn:
        conn.execute(
            "UPDATE post_drafts SET status = 'posted', ig_media_id = ?, ig_permalink = ?, "
            "posted_at = datetime('now'), error = NULL WHERE id = ?",
            (result.get("media_id"), result.get("permalink"), int(draft_id)),
        )
        conn.commit()
    return {"ok": True, "media_id": result.get("media_id"), "permalink": result.get("permalink")}


@mcp.tool()
def refresh_ig_token() -> dict:
    """Refresh the long-lived Instagram token (resets its 60-day clock). Safe to run any
    time; intended for a ~50-day cron so the token never lapses. Returns {ok, expires_days}."""
    from agent import instagram as ig
    try:
        return {"ok": True, **ig.refresh_token()}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@mcp.tool()
def ig_whoami() -> dict:
    """Diagnostics: confirm the Instagram token works. Returns {ok, user_id, username}."""
    from agent import instagram as ig
    try:
        return {"ok": True, **ig.whoami()}
    except Exception as e:
        return {"ok": False, "error": str(e)}


# ---------- read-only db query ----------

@mcp.tool()
def query_db(sql: str) -> dict:
    """Run a read-only SELECT on db.sqlite. Rejects any non-SELECT.
    Useful when you need to look up specific rows the typed tools don't cover."""
    sql_l = sql.lstrip().lower()
    if not sql_l.startswith("select"):
        return {"ok": False, "error": "only SELECT allowed"}
    with _db() as conn:
        rows = conn.execute(sql).fetchall()
    return {"ok": True, "rows": [_row(r) for r in rows]}


if __name__ == "__main__":
    # Orphan any stylize jobs left in 'queued'/'running' from a prior process -
    # their worker threads died with the previous mcp instance.
    try:
        recovered = sta.recover_orphans()
        if recovered:
            print(f"[agent_mcp] orphaned {recovered} stale stylize job(s)", file=sys.stderr)
    except Exception as e:
        print(f"[agent_mcp] orphan recovery skipped: {e}", file=sys.stderr)
    # A draft left in 'posting' means a publish was interrupted by the restart - the
    # media_publish outcome is genuinely uncertain, so route it to the human-reconcile
    # path ('post_unknown') rather than leaving it invisible/un-postable.
    try:
        with _db() as conn:
            cur = conn.execute(
                "UPDATE post_drafts SET status = 'post_unknown', "
                "error = 'publish interrupted by restart - outcome unknown, check the connected account' "
                "WHERE status = 'posting'"
            )
            conn.commit()
            if cur.rowcount:
                print(f"[agent_mcp] {cur.rowcount} interrupted publish(es) -> post_unknown", file=sys.stderr)
    except Exception as e:
        print(f"[agent_mcp] posting-recovery skipped: {e}", file=sys.stderr)
    mcp.run()
