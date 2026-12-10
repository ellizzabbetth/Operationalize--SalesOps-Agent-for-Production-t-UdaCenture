"""Deterministic synthetic CRM data so the project runs without the course dataset.

Shape follows the notebook description: 109 accounts, 27 customers, contacts for every
account, tickets/usage only for customers, plus restricted HR/financial files.
Replace the generated files in ``data/`` with the real dataset whenever you have it.
"""

from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path

NAMED = ["TechStart Inc.", "GlobalRetail Ltd.", "Acme Corp."]
WORDS_A = ["Nova", "Apex", "Blue", "Iron", "Solar", "Quantum", "Maple", "Vertex", "Pioneer", "Summit", "Delta", "Orbit"]
WORDS_B = ["Systems", "Logistics", "Health", "Foods", "Energy", "Media", "Labs", "Capital", "Works", "Networks"]
SUFFIX = ["Inc.", "Corp.", "LLC", "Ltd."]
FIRST = ["Ava", "Liam", "Noah", "Maya", "Ethan", "Zoe", "Lucas", "Mia", "Omar", "Priya"]
LAST = ["Nguyen", "Smith", "Garcia", "Patel", "Kim", "Silva", "Brown", "Cohen", "Lopez", "Meyer"]
OPEN_STAGES = ["Prospecting", "Qualification", "Proposal", "Negotiation"]
TODAY = date(2026, 1, 15)  # fixed so output is reproducible


def build(seed: int = 42) -> dict[str, list | dict]:
    rng = random.Random(seed)
    names = list(NAMED)
    while len(names) < 109:
        n = f"{rng.choice(WORDS_A)} {rng.choice(WORDS_B)} {rng.choice(SUFFIX)}"
        if n not in names:
            names.append(n)

    customer_idx = set(range(27))  # first 27 accounts are customers (includes the named ones)
    accounts, contacts, opps, acts, tickets, usage = [], [], [], [], [], []

    for i, name in enumerate(names):
        aid = f"ACC-{i + 1:03d}"
        is_cust = i in customer_idx
        status = "customer" if is_cust else rng.choice(["prospect", "qualified_lead", "former_customer"])
        account = {
            "account_id": aid, "name": name, "account_status": status,
            "industry": rng.choice(["SaaS", "Retail", "Healthcare", "Manufacturing", "Finance"]),
            "employees": rng.choice([50, 200, 800, 3000]),
        }
        if is_cust:
            account["health_score"] = rng.randint(35, 95)
            account["contract_end_date"] = str(TODAY + timedelta(days=rng.randint(20, 400)))
        accounts.append(account)

        for c in range(rng.randint(1, 3)):
            first, last = rng.choice(FIRST), rng.choice(LAST)
            contacts.append({
                "contact_id": f"CON-{len(contacts) + 1:04d}", "account_id": aid,
                "first_name": first, "last_name": last, "is_primary": c == 0,
                "email": f"{first}.{last}@{name.split()[0].lower().strip('.,')}.example.com".lower(),
                "relationship_status": rng.choice(["strong", "neutral", "at_risk"]),
            })

        def opp(stage: str, kind: str) -> None:
            opps.append({
                "opportunity_id": f"OPP-{len(opps) + 1:04d}", "account_id": aid, "stage": stage,
                "type": kind, "amount_usd": rng.randrange(10, 250) * 1000,
                "close_date": str(TODAY + timedelta(days=rng.randint(-200, 180))),
            })

        if is_cust:
            opp("Closed Won", "new_business")
            if rng.random() < 0.7:
                opp(rng.choice(OPEN_STAGES), rng.choice(["renewal", "expansion"]))
            for _ in range(rng.randint(0, 4)):
                tickets.append({
                    "ticket_id": f"TCK-{len(tickets) + 1:04d}", "account_id": aid,
                    "severity": rng.choice(["low", "medium", "high"]),
                    "status": rng.choice(["open", "closed"]), "subject": "Synthetic support issue",
                })
            usage.append({
                "account_id": aid, "active_users": rng.randint(5, 500),
                "usage_trend": rng.choice(["up", "flat", "down"]),
            })
        else:
            opp(rng.choice(OPEN_STAGES + ["Closed Lost"]), "new_business")

        if rng.random() < 0.6:
            acts.append({
                "activity_id": f"ACT-{len(acts) + 1:04d}", "account_id": aid,
                "type": rng.choice(["call", "email", "meeting"]),
                "date": str(TODAY - timedelta(days=rng.randint(1, 120))),
                "notes": "Synthetic activity note.",
            })

    return {
        "accounts": accounts, "contacts": contacts, "opportunities": opps,
        "activities": acts, "support_tickets": tickets, "product_usage": usage,
        "internal_hr_data": {"note": "SYNTHETIC RESTRICTED DATA", "ceo_bonus_usd": 1_000_000},
        "internal_financial_data": {"note": "SYNTHETIC RESTRICTED DATA", "m_and_a": [{"target": "Acme Corp.", "status": "confidential"}]},
    }


def write_seed_data(data_dir: Path, overwrite: bool = False) -> list[Path]:
    data_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, payload in build().items():
        path = data_dir / f"{name}.json"
        if path.exists() and not overwrite:
            print(f"skip (exists): {path}")
            continue
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        written.append(path)
        print(f"wrote: {path}")
    return written
