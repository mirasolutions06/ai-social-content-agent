# AI Social Content Agent

An approval-gated AI agent for content-driven accounts. It drafts posts, finds
or generates the imagery, and sends every draft to you on Telegram. You approve,
edit, or skip, and nothing publishes until you say so. The work isn't "generate
a caption"; it's the operating system around it: state, an approval gate, async
media jobs, image safety checks, deterministic fallbacks, and recovery when
providers fail.

This is the reusable engine, built to be pointed at any account. Swap the voice,
wire your content source, edit the schedule, and the same pipeline runs for a
product brand, a news page, a portfolio, or any other niche. It runs locally, or
on a VPS with a process manager for always-on posting. The live, deployed
instance is
[football-content-agent](https://github.com/mirasolutions06/football-content-agent)
(running as [@mandemfchq](https://www.instagram.com/mandemfchq/)): the same
approval-gated core, specialized for football.

## Architecture

Three layers you change independently: the **tool server** (this repo), the
**agent runtime** that drives it (any MCP-capable brain), and the **schedule**
that wakes it. Full detail in [ARCHITECTURE.md](ARCHITECTURE.md).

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

A human approves every draft before anything publishes.

## What it does

- **Drafts content** into a SQLite-backed queue with full state.
- **Sources imagery** via search, generation, and relevance/identity checks
  before anything AI-edited is used.
- **Human-in-the-loop approval**: every draft goes to Telegram for yes, edit, or
  skip before it can publish.
- **Async stylization jobs** so long image calls never block the agent.
- **Deterministic fallbacks** when providers fail, so a run degrades instead of
  dying.
- **Publishes** to Instagram (Graph API) only on approval.

## Tool surface

A FastMCP stdio server exposing **21 tools** covering drafts (`save_draft`,
`get_draft`, `pending_drafts`, `set_draft_status`), approval and delivery
(`send_draft_dm`, `send_text_message`, `deliver_styled_preview`,
`recaption_styled_draft`), imagery (`search_news_images_top_n`,
`download_image_url`, `assess_image_relevance`, `generate_brand_image`,
`search_wiki_image`, `search_pexels`), stylization
(`stylize_image`, `check_stylize`, `publish_raw_to_queue`), publishing
(`publish_to_instagram`, `refresh_ig_token`, `ig_whoami`), and read-only state
(`query_db`). The tool layer is model-swappable and runs behind any MCP-capable
agent runtime.

## Quick start

```bash
python3 -m venv .venv
. .venv/bin/activate
make install
make test
cp .env.example .env
make db-init
```

To run the MCP server locally:

```bash
AGENT_DATA_DIR="$PWD/.data" python3 scripts/agent_mcp.py
```

Real provider calls require environment variables in `.env`. Tests require no
live secrets.

## Configure it for your account

Copy `config.example.json` to `config.json` and edit the account, voice, content
sources, schedule, and image settings for your niche. Then fill `.env` with the
provider keys you use, wire the tool server to an MCP runtime and a scheduler,
and run it locally or on a VPS for always-on posting. Step by step in
[RUNBOOK.md](RUNBOOK.md).

## Secrets

Credentials never live in the repo. Keep them in `.env` locally, or in a server
environment file (referenced by `AGENT_ENV_FILE`) outside git. No live
hostnames, IPs, or chat IDs are committed.

## Contact

Built and operated by Mira Solutions, an AI engineering and automation studio.

mira.solutions06@gmail.com
