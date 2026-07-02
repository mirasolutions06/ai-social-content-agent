# Runbook

How to run this agent and adapt it for your own account. This repo ships the
**tool server and pipeline** (real, tested code); you drive it with an
MCP-capable runtime and a scheduler, which the steps below set up.

## 1. Install and test

```bash
python3 -m venv .venv
. .venv/bin/activate
make install
make test          # runs the public test suite
make db-init       # create the SQLite schema
```

## 2. Configure the account

Copy the template and edit it for your account:

```bash
cp config.example.json config.json
```

- **account** - your handle, platform, and niche.
- **voice** - the tone and rules for captions and overlay words.
- **content_sources** - where post ideas come from: an RSS feed, an API, or
  operator-supplied topics.
- **schedule** - how often to poll and draft (standard cron expressions).
- **image** - which image sources to use and the output aspect ratio.

Nothing in the config is niche-specific by design; the same shape works for a
product brand, a news page, or any other account.

## 3. Set credentials

Fill `.env` (or a server env file referenced by `AGENT_ENV_FILE`) with the
provider keys you actually use:

```bash
cp .env.example .env
```

- **Telegram bot token + `AGENT_CHAT_ID`** - approvals.
- **FAL** - the stylization engine.
- **Gemini** - overlay word + vision/identity checks.
- **OpenAI** - text-to-image fallback (`generate_brand_image`).
- **Pexels / Brave** - optional image search engines.
- **Instagram Graph API** - only if you publish from the tool.

Run `make smoke` to confirm the required keys are present before going live.

## 4. Wire a runtime and a schedule

This repo is the tool server. Drive it from any MCP-capable agent runtime plus a
scheduler:

- **Local / manual** - spawn the server and call tools from your runtime on
  demand. Good for testing and operator-in-the-loop posting.
- **Always-on (VPS)** - run the runtime under a process manager
  (systemd / pm2 / supervisor), and fire the poll and draft tasks from cron or
  timers using the cadence in your config. Keep credentials in a server env file
  outside git.

To run the tool server directly:

```bash
AGENT_DATA_DIR="$PWD/.data" python3 scripts/agent_mcp.py
```

## 5. The loop

```
poll content sources -> draft (caption + image + safety checks)
     -> Telegram approval (yes / edit / skip) -> stylize -> optional publish
```

Every draft waits for a human yes. Nothing publishes on its own.

## Useful commands

```bash
make test        # run the test suite
make smoke       # check required provider keys are set
make db-init     # create the SQLite schema
python3 scripts/agent_db.py query "SELECT id, status FROM post_drafts ORDER BY id DESC LIMIT 5"
python3 scripts/agent_db.py cleanup --dry-run   # count old rows without deleting
```
