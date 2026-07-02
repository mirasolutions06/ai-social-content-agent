# Tool Catalog

The public MCP surface is grouped by job-to-be-done. The tools are designed for
an MCP-capable runtime, but they can also be useful as a checklist for another
implementation.

## Image discovery and checks

| Tool | Purpose |
|---|---|
| `search_news_images_top_n` | Find candidate images for a topic. |
| `download_image_url` | Save a selected image into the data directory. |
| `search_wiki_image` | Search Wikimedia-style public media. |
| `search_pexels` | Search a stock image provider when configured. |
| `assess_image_relevance` | Check that an image matches the intended subject. |
| `generate_brand_image` | Generate fallback brand-safe imagery. |

## Draft lifecycle

| Tool | Purpose |
|---|---|
| `save_draft` | Save caption, source, image path, attribution, and status. |
| `get_draft` | Read one draft by id. |
| `pending_drafts` | List drafts waiting for an operator decision. |
| `set_draft_status` | Approve, skip, or otherwise update a draft. |

## Approval messaging

| Tool | Purpose |
|---|---|
| `send_draft_dm` | Send a preview to the configured approval chat. |
| `send_text_message` | Send a short operator message or error. |
| `deliver_styled_preview` | Send the finished media preview after a successful job. |

## Media jobs and queueing

| Tool | Purpose |
|---|---|
| `stylize_image` | Start an async image edit job and return a job id. |
| `check_stylize` | Poll the async job until complete or failed. |
| `publish_raw_to_queue` | Queue a raw approved image without an AI edit. |
| `recaption_styled_draft` | Update caption text without regenerating approved media. |

## Publishing and account checks

| Tool | Purpose |
|---|---|
| `publish_to_instagram` | Publish an approved queued image through Instagram Graph API. |
| `refresh_ig_token` | Refresh a long-lived Instagram token. |
| `ig_whoami` | Confirm the configured publishing account. |

## Data inspection

| Tool | Purpose |
|---|---|
| `query_db` | Read-only SQL inspection for trusted operators. |

## Safety boundaries

- Drafts persist before publish, so restarts do not lose work.
- Approval is explicit; no tool should publish a pending draft.
- Media jobs are async to avoid runtime timeouts and duplicate spend.
- Generated or edited images can fall back to deterministic composites.
- Secrets live in `.env`, `AGENT_ENV_FILE`, or the process environment.
