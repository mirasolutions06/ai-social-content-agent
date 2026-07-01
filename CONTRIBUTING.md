# Contributing

Thanks for taking a look at AI Social Content Agent. The repo should stay useful
as a reusable, approval-gated content engine rather than a one-off account bot.

## Local checks

```bash
python3 -m venv .venv
. .venv/bin/activate
make install
make check
```

`make check` runs the lightweight lint gate and the no-secret test suite.

## What makes a good change

- Keep publishing human-approved by default.
- Keep provider failures recoverable with deterministic fallbacks where possible.
- Update `README.md`, `ARCHITECTURE.md`, or `RUNBOOK.md` when setup, commands, or
  behavior changes.
- Add tests for caption rules, image normalization, provider fallback behavior,
  and safety gates.
- Keep examples sanitized: no real account tokens, chat IDs, private URLs, or
  customer/client data.

## Before opening a PR

1. Run `make check`.
2. Confirm `.env`, generated queues, local media, and credentials are not staged.
3. Explain the workflow changed and how it was verified.
