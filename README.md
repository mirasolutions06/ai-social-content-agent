<div align="center">

# AI Social Content Agent

**Let AI run your social. Keep the keys.** An approval-gated agent that drafts
posts, generates the imagery, and publishes only after a human taps yes, for any
account or niche.

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![CI](https://github.com/mirasolutions06/ai-social-content-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/mirasolutions06/ai-social-content-agent/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)
![MCP tools](https://img.shields.io/badge/MCP%20tools-21-8A2BE2.svg)
![Tests](https://img.shields.io/badge/tests-57-brightgreen.svg)

[Architecture](ARCHITECTURE.md) · [Runbook](RUNBOOK.md) · [Live instance](https://github.com/mirasolutions06/football-content-agent)

<img src="docs/images/approval-flow.png" alt="Approval flow: a drafted post sent to Telegram with yes, edit, or skip; nothing publishes until approved" width="820">

</div>

## At a glance

This repo is the reusable engine for an AI-assisted social media workflow. It
drafts posts, prepares imagery, asks a human for approval, and only publishes
after approval. Use it as a starter for a niche account, brand channel, or
client-specific content workflow.

| Path | What it contains |
|---|---|
| `scripts/agent_mcp.py` | MCP tool server for drafts, approval, imagery, and publishing. |
| `scripts/agent/` | Image sourcing, captions, Telegram, Instagram, and safety helpers. |
| `config.example.json` | Safe starter config for voice, account, schedule, and media settings. |
| `ARCHITECTURE.md` | How the queue, approval gate, image jobs, and tools fit together. |
| `RUNBOOK.md` | Setup and operating checklist. |
| `scripts/tests/` | No-secret tests for captions, image normalization, fallbacks, and checks. |

## Why

"Automate my socials" usually means handing a bot your account and hoping. This
does the opposite: the agent does the work, but a human holds the publish button.
It drafts a post, sources or generates the image, runs identity and relevance
checks, and sends the draft to you on Telegram. You tap yes, edit, or skip.
Nothing reaches the account until you say so.

The interesting part was never "generate a caption." It was the operating system
around it: state, an approval gate, async media jobs that do not block the agent,
image safety checks, deterministic fallbacks when a provider fails, and recovery
when a run is interrupted.

## What it does

| Capability | What you get |
|---|---|
| **Drafts to a queue** | Every post lands in a SQLite-backed queue with full state, never straight to the account. |
| **Sources imagery** | Search, generation, and relevance/identity checks before anything AI-edited is used. |
| **Human approval** | Each draft goes to Telegram for yes, edit, or skip. This is the whole point. |
| **Async stylization** | Long image jobs run in the background so the agent never blocks. |
| **Deterministic fallbacks** | When a provider fails, a run degrades to a safe composite instead of dying. |
| **Publishes on approval** | Instagram Graph API, only once you have said yes. |

**21 MCP tools** covering drafts, approval and delivery, imagery, stylization,
publishing, and read-only state. The tool layer is model-swappable and runs behind
any MCP-capable agent runtime.

## How it works

```mermaid
flowchart TD
    Cron["Scheduler / operator"] --> Runtime["Agent runtime (any MCP brain)"]
    Runtime --> MCP["FastMCP tool server (this repo)"]
    MCP --> Sources["Image sources: search, generation, stock"]
    MCP --> DB[("SQLite state")]
    Sources --> Vision["Relevance + identity checks"]
    Vision --> Draft["Draft + Telegram preview"]
    Draft --> Approval{"Human: yes / edit / skip"}
    Approval -->|yes| Job["Async stylize job"]
    Approval -->|edit| Draft
    Approval -->|skip| DB
    Job --> Publish["Optional publish (Instagram)"]
```

Three layers you change independently: the tool server (this repo), the agent
runtime that drives it, and the schedule that wakes it. Full detail in
[ARCHITECTURE.md](ARCHITECTURE.md).

## Quick start

```bash
python3 -m venv .venv && . .venv/bin/activate
make install
make test          # 57 tests, no live secrets needed
cp .env.example .env
```

To run the MCP server locally:

```bash
AGENT_DATA_DIR="$PWD/.data" python3 scripts/agent_mcp.py
```

## Configure it for your account

Copy `config.example.json` to `config.json` and set your account, voice, content
sources, schedule, and image settings. Wire the tool server to an MCP runtime and
a scheduler, and run it locally or on a VPS. Step by step in [RUNBOOK.md](RUNBOOK.md).

## Seen in production

The live, deployed instance is
[football-content-agent](https://github.com/mirasolutions06/football-content-agent),
running as [@mandemfchq](https://www.instagram.com/mandemfchq/): the same
approval-gated core, specialized for football.

## Built with

Python · [MCP](https://modelcontextprotocol.io) (FastMCP) · SQLite · Telegram Bot
API · Instagram Graph API · pluggable image providers.

## License

MIT, see [LICENSE](LICENSE). Use it, fork it, point it at your own account.

## Contact

Built and operated by Mira Solutions, an AI engineering and automation studio.

mira.solutions06@gmail.com
