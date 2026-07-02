<div align="center">

# AI Social Content Agent

**Draft faster. Publish carefully.** A human-approved content engine that drafts
posts, prepares media, and stages or publishes only after an operator approves
the final result.

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![CI](https://github.com/mirasolutions06/ai-social-content-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/mirasolutions06/ai-social-content-agent/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)
![MCP tools](https://img.shields.io/badge/MCP%20tools-21-8A2BE2.svg)
![Tests](https://img.shields.io/badge/tests-57-brightgreen.svg)

[Architecture](ARCHITECTURE.md) · [Workflows](docs/workflows.md) · [Tool catalog](docs/tool-catalog.md) · [Runbook](RUNBOOK.md)

<img src="docs/images/approval-flow.png" alt="Approval flow: a drafted post sent to Telegram with yes, edit, or skip; nothing publishes until approved" width="820">

</div>

## At a glance

This repo is the reusable engine for an AI-assisted social media workflow. It
turns content ideas into drafted posts, prepares or generates imagery, sends a
preview for approval, and only stages or publishes after a human says yes.

| This repo owns | You provide |
|---|---|
| FastMCP tool server, draft queue, image sourcing, visual checks, approval messages, async media jobs, publish/stage tools, tests | Your account, content sources, brand voice, provider keys, scheduler, approval chat, publishing credentials |

## Common workflows

| Workflow | What happens |
|---|---|
| Scheduled draft | A runtime checks configured sources, writes a caption, prepares an image, and stores a draft. |
| Manual idea | An operator sends a topic; the runtime creates a draft and approval preview. |
| Image source ladder | Search first, use licensed or provided media when available, generate only when needed. |
| Approval gate | The operator can approve, edit, or skip. Nothing publishes before this step. |
| Async media job | Long image edits run in the background and can be polled without blocking the runtime. |
| Publish or stage | Approved posts can be queued as files or sent through the configured platform API. |

## Repository map

| Path | What it contains |
|---|---|
| `scripts/agent_mcp.py` | MCP tool server for drafts, approval, imagery, and publishing. |
| `scripts/agent/` | Image sourcing, captions, Telegram, Instagram, and safety helpers. |
| `config.example.json` | Safe starter config for voice, account, schedule, and media settings. |
| `ARCHITECTURE.md` | How the queue, approval gate, image jobs, and tools fit together. |
| `docs/workflows.md` | Plain-English workflow guide for operators and builders. |
| `docs/tool-catalog.md` | Public MCP tools grouped by job-to-be-done. |
| `RUNBOOK.md` | Setup and operating checklist. |
| `scripts/tests/` | No-secret tests for captions, image normalization, fallbacks, and checks. |

## Why

"Automate my socials" usually means handing a bot your account and hoping. This
does the opposite: the agent does the preparation, but a human holds the publish
button.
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
| **Sources imagery** | Search, licensed/public sources, generation, and relevance checks before anything AI-edited is used. |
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

## Built with

Python · [MCP](https://modelcontextprotocol.io) (FastMCP) · SQLite · Telegram Bot
API · Instagram Graph API · pluggable image providers.

## License

MIT, see [LICENSE](LICENSE). Use it, fork it, point it at your own account.
