"""
Galdraz · Solutions Engineering — Lead Qualification Engine (TPL-COM-001 v2.1 / VEG-001 VR-007)
Deterministic scoring (25/15/10/15/15/10/10), 5 independent ternary hard stops (UNVERIFIED | YES | NO),
fixed 60 / 75 thresholds, and Europe-first regional pricing bands.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

WEIGHTS: dict[str, int] = {
    "problem_severity": 25,
    "material_impact": 15,
    "urgency": 10,
    "sponsor_authority": 15,
    "budget_signal": 15,
    "data_access_fit": 10,
    "technical_fit": 10,
}

HARD_STOPS = (
    "has_concrete_problem",
    "has_named_sponsor",
    "allows_safe_data_access",
    "within_validated_capability",
    "contracting_feasible",
)

EU_CORE_COUNTRIES = {"SE", "DK", "ES", "NO", "FI", "DE", "NL", "BE", "FR", "IE", "AT", "PT", "IT", "PL", "CH", "UK"}
LATAM_TIER = {"PA", "CO", "MX", "CL", "CR", "PE"}


def _normalize_gate(val: Any) -> str:
    if val is True or str(val).strip().upper() in ("YES", "SI", "SÍ", "TRUE", "1"):
        return "YES"
    if val is False or str(val).strip().upper() in ("NO", "FALSE", "0"):
        return "NO"
    return "UNVERIFIED"


def region_pricing_band(country_code: str) -> str:
    cc = (country_code or "").strip().upper()
    if cc in EU_CORE_COUNTRIES:
        return "EU/Nordics (Proposed competitive diagnostic band: €2,500–€3,500 — pending founder approval)"
    if cc in LATAM_TIER:
        return "LATAM (Provisional wedge band: €750–€1,250 — pending founder approval)"
    return "International Remote (Provisional €1,500–€3,000 — verify local willingness-to-pay)"


def qualify_lead(lead: dict[str, Any], threshold: int = 75) -> dict[str, Any]:
    """Deterministically score a prospect (0-100) under TPL-COM-001 v2.1 / VEG-001 VR-007.
    Fixed thresholds: 75+ QUALIFIED | 60-<75 CONDITIONAL | <60 UNQUALIFIED.
    All 5 hard stops default to UNVERIFIED; failed OR unverified gates prevent progression.
    """
    scores: dict[str, int] = lead.get("scores") or {}
    stops_raw: dict[str, Any] = lead.get("hard_stops") or {}

    norm_stops = {k: _normalize_gate(stops_raw.get(k)) for k in HARD_STOPS}
    failed_stops = [k for k, v in norm_stops.items() if v == "NO"]
    unverified_stops = [k for k, v in norm_stops.items() if v == "UNVERIFIED"]

    total = 0.0
    breakdown: dict[str, float] = {}
    for k, w in WEIGHTS.items():
        val = int(scores.get(k, 0))
        if val < 0 or val > 5:
            raise ValueError(f"Score '{k}' must be between 0 and 5 (got {val}).")
        pts = round((val / 5.0) * w, 1)
        breakdown[k] = pts
        total += pts
    total = round(total, 1)

    if failed_stops:
        decision = "BLOCKED_HARD_STOP"
    elif unverified_stops:
        decision = "PENDING_VERIFICATION"
    elif total >= 75:
        decision = "QUALIFIED"
    elif total >= 60:
        decision = "CONDITIONAL"
    else:
        decision = "UNQUALIFIED"

    return {
        "vr007_contract": "TPL-COM-001 v2.1",
        "lead_id": lead.get("lead_id", "LEAD-001"),
        "company": lead.get("company", "Unnamed"),
        "country": (lead.get("country") or "SE").upper(),
        "sector": lead.get("sector", "Distribution / Technical Services"),
        "employees": lead.get("employees"),
        "thresholds_fixed": {"conditional": 60, "qualified": 75},
        "score": total,
        "breakdown": breakdown,
        "hard_stops": norm_stops,
        "failed_hard_stops": failed_stops,
        "unverified_hard_stops": unverified_stops,
        "decision": decision,
        "recommended_pricing_band": region_pricing_band(lead.get("country", "")),
        "next_action": lead.get("next_action", "Verify unverified gates or schedule Stage 0 Discovery"),
    }


def qualify_batch(leads: list[dict[str, Any]], threshold: int = 75) -> list[dict[str, Any]]:
    results = [qualify_lead(x, threshold=threshold) for x in leads]
    return sorted(results, key=lambda r: (len(r["failed_hard_stops"]) > 0, len(r["unverified_hard_stops"]) > 0, -r["score"]))


def export_csv(results: list[dict[str, Any]], out_path: Path) -> None:
    cols = ["lead_id", "company", "country", "sector", "employees", "score", "decision", "failed_hard_stops", "unverified_hard_stops", "recommended_pricing_band", "next_action"]
    with out_path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in results:
            row = {k: r.get(k, "") for k in cols}
            row["failed_hard_stops"] = "; ".join(r["failed_hard_stops"])
            row["unverified_hard_stops"] = "; ".join(r["unverified_hard_stops"])
            w.writerow(row)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Galdraz Lead Qualification Engine (TPL-COM-001 v2.1 / VR-007)")
    p.add_argument("input_json", help="Path to JSON file containing a lead object or list of leads")
    p.add_argument("--csv-out", default=None, help="Optional CSV output path")
    args = p.parse_args(argv)

    raw = json.loads(Path(args.input_json).read_text(encoding="utf-8"))
    leads = raw if isinstance(raw, list) else [raw]
    res = qualify_batch(leads)
    if args.csv_out:
        export_csv(res, Path(args.csv_out))
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
