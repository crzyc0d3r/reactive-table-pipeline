# reactive-table-pipeline

A tiny engine that gives a table an **execution model**: columns that run
enrichment and workflows against their own row, gate themselves on
auto-run conditions, and watch other columns to chain steps — collapsing a
multi-service CRM pipeline into one table. Pure Python standard library.

## Why

A table is a passive store. The moment you want to *do* something with a row
— enrich a lead, score it, send a follow-up — the logic runs elsewhere: a
service to stand up, a webhook to register, a sync job to land results back
on the right row. The logic is usually trivial; the glue is not, and it
multiplies per step.

The alternative demonstrated here: put the execution model **on the table**.

- An **enrichment column** runs a function against its row and writes the
  outputs (email domain, headcount, tech stack) back in place.
- A **workflow column** takes the full row as input, runs a multi-output
  step (scoring with a reasoning summary + qualified yes/no), and writes
  each output to a column on the same row.
- An **auto-run condition** gates execution — the scoring column only fires
  once `industry` and `description` are filled, so incomplete rows never
  waste a run.
- A column can **watch** another column: when a reviewer flips `approved`,
  the follow-up workflow fires on that row. Steps chain inside the table
  instead of through webhooks.

The demo walks a leads table through the full pipeline: enrichment fills the
row → scoring fires when its inputs exist → a human approves → the approval
triggers the next action.

## Code map

| File | Responsibility |
| --- | --- |
| `engine.py` | The reactive table: `Column` (kind, fn, outputs, watch, condition) and `Table` (insert/set, reaction loop that runs eligible columns until the row is stable, event log, pretty printer) |
| `workflows.py` | Row-level logic used as columns: `enrich_company` (mock enrichment provider), `score_lead` (target-criteria scoring with reasoning), `draft_follow_up` (fires on approval) |
| `demo.py` | Builds the CRM leads table, inserts rows, fills a missing input, approves/rejects rows — printing the table after each phase |

## Architecture

```mermaid
flowchart LR
    subgraph T["one table (per row)"]
        A[company / industry / description] -->|condition: company set| E[enrichment column]
        E -->|writes back| B[email_domain / headcount / tech_stack]
        A -->|condition: industry AND description filled| S[scoring workflow column]
        B --> S
        S -->|writes back| Q[score_reasoning / qualified]
        H[reviewer sets approved] -->|watched column changed| F[follow-up workflow column]
        F -->|writes back| M[follow_up_email]
    end
```

No arrows leave the table — that is the point.

## Run it

```bash
python demo.py        # Python 3.10+, no dependencies
```

The functions in `workflows.py` are deterministic so everything runs
offline. To make scoring or follow-ups LLM-powered, swap the function body
for an API call (key via an env var such as `OPENAI_API_KEY` or
`ANTHROPIC_API_KEY` — never hardcoded); the engine treats any
`cells -> outputs` callable the same way.

## Upstream project

This recreates, at teaching scale, the Tables + workflow-columns model in
[Sim](https://github.com/simstudioai/sim) — an Apache-2.0, self-hostable
visual workspace for agentic workflows, where tables expose query/insert/
upsert blocks, columns can run entire workflows, and column changes trigger
the next step (with a natural-language layer that wires it all up for you).
