# Workflows

This repo is the reusable approval and media pipeline. It does not ship a
private brand voice, niche strategy, or live account data. Add those in your own
config or runtime prompts.

## End-to-end loop

```mermaid
flowchart TD
    Source["Content source or manual idea"] --> Draft["Draft caption + choose media path"]
    Draft --> Check["Relevance and safety checks"]
    Check --> Queue[("SQLite draft queue")]
    Queue --> Preview["Approval preview"]
    Preview --> Decision{"Operator decision"}
    Decision -->|approve| Media["Async media/stylize job"]
    Decision -->|edit| Draft
    Decision -->|skip| Archive["Skipped with audit trail"]
    Media --> Stage["Queue files or publish through API"]
    Stage --> Audit["caption.md + image + meta.json"]
```

## Content source to draft

The runtime can turn any safe input into a draft:

- RSS or API items.
- Operator-supplied topics.
- Scheduled prompts.
- Manually curated source links.

The tool layer stores the resulting caption, event summary, source URL, image
path, attribution, and status in SQLite.

## Image source ladder

Use the cheapest and safest available image source first:

1. Provided or licensed media.
2. Public/search result with attribution.
3. Stock or open-license image source.
4. Generated image fallback.
5. Deterministic composite if a generative edit fails.

The pipeline checks relevance before spending on an edit, then checks that the
edited output still preserves the intended subject.

## Approval gate

Approval is explicit. A draft should move through these states:

```text
pending -> approved -> stylizing -> queued -> posted
pending -> skipped
pending -> edited -> pending
```

The important rule is simple: the runtime may prepare a post, but a human
decides whether it leaves the queue.

## Async media job

Image edits can take long enough to hit runtime timeouts. This repo starts the
media job in the background, returns a `job_id`, and lets the runtime poll until
the job is `done` or `failed`.

That keeps the agent responsive and prevents duplicate spend when a user asks
for a status update.

## Queue output

Approved and prepared posts are written as simple files:

```text
queue/<timestamp>/
├── image.jpg
├── caption.md
└── meta.json
```

That queue is useful even when you do not publish through an API. It gives an
operator a clean handoff folder for manual review or upload.

## Safe customization points

- Account name, niche, and voice rules in `config.json`.
- Provider keys in `.env` or `AGENT_ENV_FILE`.
- Source polling in your scheduler or runtime.
- Publishing credentials only if you want API publishing.
- Brand-specific prompts in private runtime config, not in the public repo.
