#!/usr/bin/env python3
# scripts/smoke.py
# Pre-deploy smoke check for the agent. Verifies that provider keys are present
# (env loaded, all required vars set) before a deploy.
#
# Usage:
#   python3 scripts/smoke.py
#
# Exits 0 if everything passes, 1 if any check fails. Prints a one-line
# verdict per check.

from __future__ import annotations

import os
import sys

# Make `from agent...` work whether invoked from repo root or scripts/
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from agent import _env  # noqa: E402

REQUIRED_KEYS = [
    "FAL_KEY",              # Seedream v4 stylise engine + aura-sr upscale (required for stylise)
    "GEMINI_API_KEY",       # overlay phrase (gemini-2.5-flash) + same-subject identity QC
    "OPENAI_API_KEY",       # gpt-image-2 text-to-image for generate_brand_image (fallback)
    "AGENT_BOT_TOKEN",
    "MJ_AGENT_CHAT_ID",
]
# Optional fallbacks: warn but do not fail.
OPTIONAL_KEYS = ["BRAVE_API_KEY", "PEXELS_API_KEY"]


def _ok(label: str, detail: str = "") -> None:
    print(f"  ok    {label}" + (f"  ({detail})" if detail else ""))


def _fail(label: str, detail: str) -> None:
    print(f"  FAIL  {label}: {detail}")


def _warn(label: str, detail: str) -> None:
    print(f"  warn  {label}: {detail}")


def check_keys() -> int:
    print("[1/1] Provider keys")
    _env.load()
    failed = 0
    for k in REQUIRED_KEYS:
        if os.environ.get(k):
            _ok(k)
        else:
            _fail(k, "missing, set in .env or a server environment file")
            failed += 1
    for k in OPTIONAL_KEYS:
        if os.environ.get(k):
            _ok(k)
        else:
            _warn(k, "optional, the search ladder will skip this engine")
    return failed


def main(argv: list[str]) -> int:
    failed = check_keys()
    print()
    if failed:
        print(f"FAILED: {failed} check(s) failed")
        return 1
    print("PASSED: all checks green")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
