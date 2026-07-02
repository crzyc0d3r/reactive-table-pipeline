"""Collapse a CRM pipeline into one table.

Run:  python demo.py

The pipeline -- enrichment -> AI-style scoring -> human approval ->
follow-up -- normally spans an enrichment tool, a scoring service, a
webhook, and a sync job. Here every step is a column on the same table:

  enrich   : enrichment column, fires once the company name is present
  score    : workflow column, auto-run gated until industry AND description
             are filled (rows still waiting on data never trigger it)
  follow_up: workflow column that WATCHES 'approved' and fires on change
"""

from __future__ import annotations

from engine import Column, Table
from workflows import draft_follow_up, enrich_company, score_lead


def build_table() -> Table:
    return Table("leads", [
        Column("company"),
        Column("industry"),
        Column("description"),
        Column("approved"),
        Column(
            "enrich", kind="enrichment", fn=enrich_company,
            outputs=["email_domain", "headcount", "tech_stack"],
            condition=lambda c: bool(c.get("company")),
        ),
        Column(
            "score", kind="workflow", fn=score_lead,
            outputs=["score_reasoning", "qualified"],
            # auto-run condition: only fire once the inputs exist
            condition=lambda c: bool(c.get("industry")) and bool(c.get("description")),
        ),
        Column(
            "follow_up", kind="workflow", fn=draft_follow_up,
            outputs=["follow_up_email"],
            watch="approved",
            condition=lambda c: c.get("approved") is True,
        ),
    ])


def main() -> None:
    table = build_table()

    print("=== 1. rows land; enrichment fills in, scoring fires only when gated inputs exist ===")
    r1 = table.insert(company="Acme Robotics", industry="robotics",
                      description="Factory automation platform with a data API")
    r2 = table.insert(company="Northgate Foods", industry="food service")
    # r2 has no description yet -> the scoring workflow stays quiet
    table.insert(company="Bluepeak Analytics", industry="analytics",
                 description="Self-serve ML pipeline monitoring")
    print()
    table.show(["company", "headcount", "qualified", "score_reasoning"])

    print("=== 2. missing input arrives; the gated workflow now auto-runs on that row ===")
    table.set(r2, "description", "Regional catering chain exploring automation")
    print()
    table.show(["company", "headcount", "qualified", "score_reasoning"])

    print("=== 3. a reviewer flips 'approved'; the watching column fires the next step ===")
    table.set(r1, "approved", True)
    print()
    table.show(["company", "qualified", "approved", "follow_up_email"])

    print("=== 4. rejection does not trigger the follow-up (condition gate) ===")
    table.set(r2, "approved", False)
    print()
    table.show(["company", "qualified", "approved", "follow_up_email"])

    print(f"event log: {len(table.events)} events, no webhooks, no sync jobs.")


if __name__ == "__main__":
    main()
