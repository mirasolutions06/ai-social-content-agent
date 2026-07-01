# Architecture

AI Social Content Agent is a **tool server plus an operating loop** around it. It
separates three concerns so you can change any one without touching the others:

1. **Tools (this repo)** - a FastMCP server exposing 21 typed tools for drafting,
   image sourcing, stylization, approval, and publishing. Deterministic,
   testable, model-agnostic.
2. **Runtime (the brain)** - a model-swappable, MCP-capable agent runtime that
   decides *what* to post and calls the tools. Any MCP runtime works; the
   reference deployment runs on a custom runtime (Hermes).
3. **Schedule (the crons)** - the triggers that wake the runtime: poll a content
   source, draft on a cadence, sweep for approvals. You edit these per account.

Nothing here is tied to one brand or niche. Point it at a different content
source, swap the voice, and the same pipeline runs for a product brand, a news
page, a portfolio, or any other account.

## Flow

```mermaid
flowchart TD
    Cron["Scheduler (cron / timers)"] --> Runtime["Agent runtime (any MCP brain)"]
    Runtime --> MCP["FastMCP tool server (this repo)"]
    MCP --> Sources["Image sources: search, generation, stock"]
    MCP --> DB[("SQLite state")]
    Sources --> Vision["Relevance + identity checks"]
    Vision --> Draft["Draft row + Telegram preview"]
    Draft --> Approval{"Human: yes / edit / skip"}
    Approval -->|yes| Job["Async stylize job"]
    Approval -->|edit| Draft
    Approval -->|skip| DB
    Job --> Queue["Queue dir: image, caption, meta"]
    Queue --> Publish["Optional publish (Instagram Graph API)"]
```

## Components

- `scripts/agent_mcp.py` - the FastMCP server: 21 tools for image
  search/download, relevance checks, brand-image generation, the draft
  lifecycle, approval DMs, stylization jobs, publishing, and read-only SQL.
- `scripts/agent_db.py` - the SQLite schema and helpers: `post_drafts`,
  `telegram_state`, `stylize_jobs`. Idempotent `init`, a `query` helper, and a
  `cleanup` for old rows.
- `scripts/agent/` - the working modules behind the tools: image backends
  (`image.py`, `falimg.py`, `news_image.py`, `wikimedia.py`), the stylization
  pipeline (`stylize.py`, `stylize_async.py`), vision and identity checks
  (`vision_check.py`), caption resolution (`captions.py`), Telegram
  (`telegram.py`), Instagram (`instagram.py`), image hosting (`imagehost.py`),
  and env loading (`_env.py`).

## The scheduled loop (crons)

The runtime is driven by a handful of scheduled tasks. This is the part you tune
per account; the shapes below are defaults, editable in
[`config.example.json`](config.example.json):

- **Poll** - check your content sources (an RSS feed, an API, an operator inbox)
  for something worth posting.
- **Draft** - on a cadence, or when polling finds something, the runtime writes a
  caption, sources an image, runs the safety checks, and saves a draft.
- **Approve** - every draft is sent to Telegram; nothing publishes until a human
  taps yes.
- **Publish sweep** - approved drafts are stylized (async) and, optionally,
  published.

This repo does not ship a scheduler of its own: you wire these tasks to cron,
systemd timers, or your runtime's scheduler. That keeps the tool layer small and
lets you run whatever cadence suits your account.

## State and files

Writable state lives under `AGENT_DATA_DIR` (defaults to
`~/.local/share/ai-social-content-agent`):

```text
<AGENT_DATA_DIR>/
├── db.sqlite        # drafts, telegram state, stylize jobs
├── images/          # sourced and generated images
└── queue/
    └── <timestamp>/
        ├── image.jpg
        ├── caption.md
        └── meta.json
```

Secrets load from the process environment, then an optional `AGENT_ENV_FILE`,
then a local `.env`.

## Deployment

- **Local** - run the tool server on demand and drive it from your runtime. Good
  for testing and manual, operator-in-the-loop posting.
- **VPS (always-on)** - run the runtime and its scheduler under a process manager
  (systemd, pm2, supervisor) so the poll, draft, and approval loop runs around
  the clock. Keep credentials in a server env file outside git.

## Design choices

- **Narrow, stateful tools.** The runtime decides; the tools persist enough state
  to recover from restarts and avoid duplicate posts.
- **Approval is explicit.** Drafts move through pending, approved, stylizing,
  queued, posted, or skipped. A human is always in the loop before publishing.
- **Image output is never trusted blindly.** An identity or relevance failure, or
  a provider error, falls back to a deterministic composite rather than posting
  something wrong.
- **Model-swappable.** The tool layer is independent of the brain; change the
  runtime or the model without touching the tools.
- **Tested.** The risky edges (image normalization, fallbacks, caption rewrite,
  required-key checks) have a public test suite: `make test`.
