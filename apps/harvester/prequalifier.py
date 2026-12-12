# -*- coding: utf-8 -*-
"""Deterministic VEG-001 VR-007 / TPL-COM-001 v2.1 Pre-Qualification Engine & ERP Fingerprinter.

Mathematical Invariant (Enforced by Decision 02B):
  - Weights: problem_severity=25, material_impact=15, urgency=10, sponsor_authority=15,
             budget_signal=15, data_access_fit=10, technical_fit=10 (sum=100).
  - Public-data ceilings: (4, 3, 4, 2, 2, 1, 4) -> EXACT MAX AUTOMATED SCORE = 59.0 / 100.
  - All 5 hard stops strictly initialized to 'UNVERIFIED' -> vr007_status = 'PENDING_VERIFICATION'.
  - An automated scrape can NEVER declare a prospect Qualified (>=75) or Conditional (>=60).
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

VR007_WEIGHTS: dict[str, int] = {
    "problem_severity": 25,
    "material_impact": 15,
    "urgency": 10,
    "sponsor_authority": 15,
    "budget_signal": 15,
    "data_access_fit": 10,
    "technical_fit": 10,
}

# Strict ceilings for public-only automated signals -> max possible = 59.0 / 100
PUBLIC_SIGNAL_CAPS: dict[str, int] = {
    "problem_severity": 4,   # 20.0 pts max
    "material_impact": 3,    #  9.0 pts max
    "urgency": 4,            #  8.0 pts max
    "sponsor_authority": 2,  #  6.0 pts max (unverified access)
    "budget_signal": 2,      #  6.0 pts max (proxy only)
    "data_access_fit": 1,    #  2.0 pts max (ERP detected only)
    "technical_fit": 4,      #  8.0 pts max
}

HARD_STOP_IDS: tuple[str, ...] = (
    "has_concrete_problem",
    "has_named_sponsor",
    "allows_safe_data_access",
    "within_validated_capability",
    "contracting_feasible",
)

ERP_PATTERNS: dict[str, re.Pattern[str]] = {
    "Fortnox": re.compile(r"\bfortnox\b", re.I),
    "Monitor G5": re.compile(r"\bmonitor\s*g[45]?\b|\bmonitor\s*erp\b", re.I),
    "Visma": re.compile(r"\bvisma\b|\be-conomic\b|\bvisma\.net\b", re.I),
    "Business Central": re.compile(r"\bbusiness\s*central\b|\bnavision\b|\bdynamics\s*365\b|\bdynamics\s*nav\b", re.I),
    "Odoo": re.compile(r"\bodoo\b", re.I),
    "NetSuite": re.compile(r"\bnetsuite\b", re.I),
    "SAP Business One": re.compile(r"\bsap\s*(b1|business\s*one|erp)\b", re.I),
    "Jeeves": re.compile(r"\bjeeves\s*erp\b|\bjeeves\b", re.I),
    "Pyramid": re.compile(r"\bpyramid\s*(business|erp)\b", re.I),
    "Zendesk": re.compile(r"\bzendesk\b", re.I),
    "Freshdesk": re.compile(r"\bfreshdesk\b", re.I),
    "Jira Service Management": re.compile(r"\bjira\s*service\b", re.I),
    "Excel/Manual": re.compile(r"\bexcel\b|\bkalkylblad\b|\bmanuell(a|t)?\s*(order|faktur|rapporter)", re.I),
}

FRICTION_ROLE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Order/Sales Coordination", re.compile(r"\border(koordinator|mottagare|handläggare|coordinator|administrator)\b|\bsales\s*ops\b", re.I)),
    ("Warehouse/Inventory Control", re.compile(r"\blager(koordinator|chef|ansvarig|logistiker)\b|\bwarehouse\s*(manager|coordinator|lead)\b|\binventory\s*control\b", re.I)),
    ("Billing/AR Friction", re.compile(r"\bfaktur(ering|ahandläggare|akoordinator)\b|\bkundreskontra\b|\bbilling\s*(specialist|coordinator)\b|\baccounts\s*receivable\b", re.I)),
    ("ERP/Process Operations", re.compile(r"\baffärssystem\b|\berp\s*(koordinator|specialist|ansvarig|coordinator)\b|\boperations\s*(manager|coordinator)\b|\bdriftsledare\b", re.I)),
    ("Service Desk/Dispatch", re.compile(r"\bservice\s*(desk|koordinator|coordinator)\b|\bdispatch\b|\bärendehantering\b", re.I)),
]

EU_NORDIC_COUNTRIES = {"SE", "DK", "NO", "FI", "ES", "DE", "NL", "BE", "FR", "UK", "IE", "AT", "CH"}


def detect_erp_stack(text: str) -> list[str]:
    if not text:
        return []
    return [name for name, pat in ERP_PATTERNS.items() if pat.search(text)]


def detect_friction_signals(text: str) -> list[str]:
    if not text:
        return []
    return [label for label, pat in FRICTION_ROLE_PATTERNS if pat.search(text)]


def prequalify_prospect(
    company_name: str,
    country: str,
    city: str = "",
    employees: int | None = None,
    nace_sector: str = "",
    source_text: str = "",
    has_active_ops_job: bool = False,
    public_contact_title: str = "",
    detected_erps: list[str] | None = None,
    friction_signals: list[str] | None = None,
) -> dict[str, Any]:
    """Compute strictly bounded VR-007 pre-qualification score (max 59.0) & UNVERIFIED hard stops."""
    erps = detected_erps if detected_erps is not None else detect_erp_stack(source_text)
    signals = friction_signals if friction_signals is not None else detect_friction_signals(source_text)
    cc = (country or "SE").strip().upper()

    # 1. Problem severity (0..4 max)
    prob = 0
    if signals:
        prob += min(2, len(signals))
    if any(e != "Excel/Manual" for e in erps) and ("Excel/Manual" in erps or has_active_ops_job):
        prob += 2
    elif erps:
        prob += 1

    # 2. Material impact (0..3 max)
    impact = 0
    if employees is not None:
        if 15 <= employees <= 250:
            impact = 3
        elif 8 <= employees < 15 or employees > 250:
            impact = 2
        elif employees >= 3:
            impact = 1
    elif len(signals) >= 2:
        impact = 2
    elif signals:
        impact = 1

    # 3. Urgency (0..4 max)
    urgency = 3 if has_active_ops_job and signals else (2 if has_active_ops_job else 0)
    if has_active_ops_job and len(signals) >= 2:
        urgency = 4

    # 4. Sponsor authority (0..2 max — unverified from public data)
    sponsor = 2 if re.search(r"\b(vd|ceo|md|managing\s*director|coo|operations\s*director|driftschef|head\s*of\s*ops)\b", public_contact_title or "", re.I) else (1 if public_contact_title else 0)

    # 5. Budget signal (0..2 max — size proxy only)
    budget = 2 if (employees is not None and employees >= 20) else (1 if cc in EU_NORDIC_COUNTRIES else 0)

    # 6. Data access fit (0..1 max — ERP presence only)
    data_fit = 1 if erps else 0

    # 7. Technical fit (0..4 max)
    tech_fit = 0
    if cc in EU_NORDIC_COUNTRIES:
        tech_fit += 2
    if erps:
        tech_fit += 1
    if signals or re.search(r"\b(wholesale|distribut|logist|manufactur|handel|parti|service|teknik|industri)\b", f"{nace_sector} {source_text}", re.I):
        tech_fit += 1

    raw = {
        "problem_severity": min(prob, PUBLIC_SIGNAL_CAPS["problem_severity"]),
        "material_impact": min(impact, PUBLIC_SIGNAL_CAPS["material_impact"]),
        "urgency": min(urgency, PUBLIC_SIGNAL_CAPS["urgency"]),
        "sponsor_authority": min(sponsor, PUBLIC_SIGNAL_CAPS["sponsor_authority"]),
        "budget_signal": min(budget, PUBLIC_SIGNAL_CAPS["budget_signal"]),
        "data_access_fit": min(data_fit, PUBLIC_SIGNAL_CAPS["data_access_fit"]),
        "technical_fit": min(tech_fit, PUBLIC_SIGNAL_CAPS["technical_fit"]),
    }

    points: dict[str, float] = {}
    total = 0.0
    for k, w in VR007_WEIGHTS.items():
        pts = round((raw[k] / 5.0) * w, 1)
        points[k] = pts
        total += pts
    total = round(total, 1)

    # Hard mathematical invariant: automated scraping NEVER reaches Conditional (>=60) or Qualified (>=75)
    assert total <= 59.0, f"VR-007 invariant breached: automated score {total} > 59.0"

    hard_stops = {k: "UNVERIFIED" for k in HARD_STOP_IDS}

    # Build factual, zero-hype outreach hook
    loc = f" in {city}" if city else ""
    if signals and erps:
        hook = f"Noticed {company_name} is hiring for {signals[0]}{loc} around {', '.join(erps[:2])} — we help teams eliminate manual order-to-billing handoff rework before adding headcount."
    elif signals:
        hook = f"Noticed {company_name} is recruiting for {signals[0]}{loc} — we run bounded Operational Health Checks to remove cross-team bottlenecks before scaling."
    elif erps:
        hook = f"Saw {company_name} operates on {', '.join(erps[:2])}{loc} — we help mid-market ops teams eliminate spreadsheet workarounds across Sales, Warehouse, and Billing."
    else:
        hook = f"{company_name} ({cc}{loc}) — candidate for problem-first operational discovery."

    return {
        "detected_erp_stack": ", ".join(erps),
        "friction_signals": signals,
        "criteria_raw": raw,
        "criteria_points": points,
        "prequal_score": total,
        "hard_stops": hard_stops,
        "vr007_status": "PENDING_VERIFICATION",
        "outreach_hook": hook,
    }


def build_stage0_handoff_json(row: dict[str, Any]) -> dict[str, Any]:
    """Emit schemaVersion 1.0 JSON directly importable into stage0_crm_qualification.html & Vegvisir V0.1."""
    import json as _json

    raw = _json.loads(row["criteria_raw_json"]) if isinstance(row.get("criteria_raw_json"), str) else (row.get("criteria_raw") or {})
    pts = _json.loads(row["criteria_points_json"]) if isinstance(row.get("criteria_points_json"), str) else (row.get("criteria_points") or {})
    stops = _json.loads(row["hard_stops_json"]) if isinstance(row.get("hard_stops_json"), str) else (row.get("hard_stops") or {k: "UNVERIFIED" for k in HARD_STOP_IDS})
    signals = _json.loads(row["friction_signals_json"]) if isinstance(row.get("friction_signals_json"), str) else (row.get("friction_signals") or [])

    return {
        "schemaVersion": "1.0",
        "vr007_contract": "TPL-COM-001 v2.1",
        "stage": "STAGE_0_CRM_QUALIFICATION",
        "exported_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_engine": "galdraz_harvester v0.1.0",
        "crm": {
            "opp_id": f"HARV-{row.get('id', '000')}",
            "company": row.get("company_name", ""),
            "website": f"https://{row['domain']}" if row.get("domain") else "",
            "sector": row.get("nace_sector", "") or "Distribution & Wholesale",
            "employees": row.get("employees_band", ""),
            "est_revenue": row.get("est_revenue_eur", ""),
            "country": row.get("country", "SE"),
            "city": row.get("city", ""),
            "lead_source": "Galdraz Open-Source Harvester (Signal Outbound)",
            "contact_name": row.get("public_contact_name", ""),
            "contact_title": row.get("public_contact_title", ""),
            "contact_email": row.get("corporate_email", ""),
            "contact_phone": row.get("corporate_phone", ""),
            "exec_sponsor": "",
            "commercial_owner": "Samuel",
            "target_decision_date": "",
            "budget_signal": "Unverified (public registry proxy only)",
            "current_systems_erp": row.get("detected_erp_stack", ""),
            "trigger_event": "; ".join(signals) if signals else row.get("outreach_hook", ""),
            "last_incident": f"Public signal source: {row.get('gdpr_source_url', '')}",
            "onsite_data_constraints": "GDPR public-registry sourced; verify lawful basis & client constraints in discovery.",
        },
        "qualification": {
            "thresholds_fixed": {"conditional": 60, "qualified": 75},
            "cutoff_used": 75,
            "initial_score": float(row.get("prequal_score", 0.0)),
            "decision": "PENDING_VERIFICATION",
            "hard_stops": stops,
            "failed_hard_stops": [],
            "unverified_hard_stops": [k for k, v in stops.items() if v == "UNVERIFIED"],
            "weighted_criteria_raw": raw,
            "weighted_criteria_points": pts,
            "data_readiness_48h": {
                "dr_orders": False, "dr_inventory": False, "dr_billing": False, "dr_ar": False, "dr_org": False
            },
            "data_readiness_count": 0,
            "regional_pricing_band": "EU / Nordics: €2,500–€3,500 (proposed competitive entry)",
        },
    }
