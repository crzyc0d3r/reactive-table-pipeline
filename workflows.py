"""The row-level logic that runs *as columns* on the CRM table.

All three steps are deterministic so the demo runs offline. In a real
deployment, ``enrich_company`` would call an enrichment API and
``score_lead`` / ``draft_follow_up`` would call an LLM -- e.g. via an
``OPENAI_API_KEY`` / ``ANTHROPIC_API_KEY`` environment variable. The engine
does not care: a column function is just ``cells -> outputs``.
"""

from __future__ import annotations

# stand-in for a data-enrichment provider
ENRICHMENT_DB = {
    "Acme Robotics": {
        "email_domain": "acmerobotics.example",
        "headcount": 340,
        "tech_stack": "Python, ROS, AWS",
    },
    "Northgate Foods": {
        "email_domain": "northgatefoods.example",
        "headcount": 45,
        "tech_stack": "Excel, SAP",
    },
    "Bluepeak Analytics": {
        "email_domain": "bluepeak.example",
        "headcount": 120,
        "tech_stack": "Python, dbt, Snowflake",
    },
}

TARGET_INDUSTRIES = {"robotics", "software", "analytics"}
TARGET_KEYWORDS = ("automation", "data", "ml", "pipeline", "api")


def enrich_company(cells: dict) -> dict:
    """Enrichment column: fill email domain, headcount, and tech stack."""
    data = ENRICHMENT_DB.get(cells.get("company") or "", {})
    return {
        "email_domain": data.get("email_domain", "unknown"),
        "headcount": data.get("headcount"),
        "tech_stack": data.get("tech_stack", "unknown"),
    }


def score_lead(cells: dict) -> dict:
    """Workflow column: score the row against target-customer criteria.

    Reads the whole row (industry, description, enrichment outputs) and
    writes back a reasoning summary plus a qualified yes/no.
    """
    industry = (cells.get("industry") or "").lower()
    description = (cells.get("description") or "").lower()
    headcount = cells.get("headcount") or 0

    reasons = []
    score = 0
    if industry in TARGET_INDUSTRIES:
        score += 1
        reasons.append(f"industry '{industry}' is in target list")
    else:
        reasons.append(f"industry '{industry}' is outside target list")
    hits = [k for k in TARGET_KEYWORDS if k in description]
    if hits:
        score += 1
        reasons.append(f"description mentions {', '.join(hits)}")
    if headcount >= 100:
        score += 1
        reasons.append(f"headcount {headcount} meets the 100+ bar")
    else:
        reasons.append(f"headcount {headcount} below the 100+ bar")

    return {
        "score_reasoning": "; ".join(reasons),
        "qualified": "yes" if score >= 2 else "no",
    }


def draft_follow_up(cells: dict) -> dict:
    """Workflow column: fires when 'approved' flips, drafts the next step."""
    company = cells.get("company", "there")
    stack = cells.get("tech_stack", "your stack")
    return {
        "follow_up_email": (
            f"Hi {company} team -- following up after review. "
            f"Given your work with {stack}, we'd love to walk through "
            f"a pilot plan next week."
        )
    }
