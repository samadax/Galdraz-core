# -*- coding: utf-8 -*-
"""
Galdraz Triage App v3 Engine — Dynamic Branching Tree (Stage 0 -> PRD-001 | PRD-002 | PRD-003).

Implements all Multi-API Epistemic Gate (PASS, 3 families) hardening fixes:
1. Archetype-aware surgical compiler (0 warehouse questions in SAAS/PRO).
2. Structured `attributed_adjacent_dept` dropdown for deterministic Courtesy Discovery Probes.
3. Pure-Python OMG BPMN 2.0.2 XML + <bpmndi:BPMNDiagram> visual swimlane coordinate emitter
   (renders natively in local offline bpmn-js@18.33.1 and Camunda/Signavio).
4. Restored Gen 3 analytical engines: Dual-RACI validator (exact 1A, >=1R gate),
   FMEA Initial->Residual RPN (clamped [1,10]), ISO 9001 SOP COM-002 numeric caps, LSW, 30/60/90d Roadmap.
5. Direct branching from Stage 0 to PRD-001 (Max S1), PRD-002 (Max S2), or PRD-003 (Max S3)
   with Acceptance & Closure gates and atomic GOFE.exe Schema: 2 export.
6. Boardroom-grade ReportLab PDF generation (1-page Preliminary Operational Overview & TPL-TEC-008).
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import textwrap
from typing import Any, Dict, List, Optional, Tuple

from apps.triage_v3 import archetypes as arch

COM002_SOP_CAPS: Dict[str, int] = {
    "FOCUSED": 3,
    "DEPARTMENT": 8,
    "MULTI_AREA": 15,
}

EVIDENCE_MULTIPLIERS: Dict[str, float] = {
    "CLAIMED_UNVERIFIED": 1.0,
    "OBSERVED_CONFIRMED": 1.0,
    "OBSERVED_CONTRADICTED": 0.25,
    "UNVERIFIED_TIMEOUT": 0.65,
}

SCORE_MAP_MC5 = {"A": 100.0, "B": 75.0, "C": 50.0, "D": 25.0, "E": 0.0}
SCORE_MAP_YN = {"YES": 100.0, "SI": 100.0, "NO": 0.0}

COURTESY_PROBES_EXTENDED: Dict[str, List[str]] = {
    "BOD": [
        "How is physical inventory currently tracked and reconciled against the system?",
        "How are picking/delivery tickets generated and released from Sales?",
        "Is live available inventory contrasted against products offered by Sales before promising dates?",
    ],
    "FAC": [
        "How does Billing receive proof of delivery (POD) or service completion sign-offs?",
        "What percentage of invoices require credit notes due to upstream price or quantity mismatches?",
        "What is the typical lag in days between delivery/closure and invoice issuance?",
    ],
    "VEN": [
        "How are orders captured and validated before being handed to Warehouse or Operations?",
        "Do reps check live stock/capacity before committing delivery dates?",
        "How are discounts and non-standard terms approved?",
    ],
    "OPS": [
        "Do incoming work orders arrive with complete scope, deliverables, and exclusions?",
        "How is client acceptance recorded at job closure so Billing can invoice immediately?",
        "How are out-of-scope field requests approved before execution?",
    ],
    "ONB": [
        "Does Onboarding receive a signed scope summary from Sales before kickoff?",
        "What percentage of go-lives stall waiting on customer data or uncontracted custom work?",
    ],
    "SUP": [
        "What percentage of tickets arrive outside the main helpdesk (Slack/WhatsApp/direct email)?",
        "Are escalations to Engineering gated by a reproduction checklist?",
    ],
    "ENG": [
        "How much sprint capacity is consumed by unplanned customer escalations each sprint?",
        "Does Engineering hand off release notes to Support/CS before deploying?",
    ],
    "SUB": [
        "Does recurring billing automatically reconcile seat/usage changes with the CRM?",
        "How are failed payments and renewals tracked prior to expiration?",
    ],
    "MFG": [
        "Does Sales check live shop-floor capacity and BOM availability before promising dates?",
        "How often are frozen schedules broken by rush orders?",
    ],
    "QA": [
        "Are pre-shipment quality checks digitally gated before dispatch?",
        "Does every non-conformance trigger a tracked corrective action?",
    ],
    "FLD": [
        "Do field technicians receive complete site specs and parts before dispatch?",
        "Are digital sign-offs and parts consumed captured on-site before job close?",
    ],
    "PRJ": [
        "Does every engagement start from a signed SOW with explicit exclusions?",
        "Are out-of-scope requests halted until a written Change Order is signed?",
    ],
    "RES": [
        "Is a 4-8 week capacity forecast consulted before Sales commits start dates?",
        "Are billable timesheets approved weekly without month-end leakage?",
    ],
    "COM": [
        "What share of purchase orders are emergency/rush orders due to stockouts?",
        "Is 3-way match (PO, Receipt, Invoice) enforced before supplier payment?",
    ],
    "TI": [
        "Which critical operational handoffs still run on spreadsheets or WhatsApp outside the ERP/CRM?",
        "Is master data (customers, SKUs, pricing) maintained in a single source of truth?",
    ],
    "DIR": [
        "Which operational exceptions still escalate directly to the owner/managing director?",
        "Are weekly department KPIs reviewed from live system data rather than manual reports?",
    ],
}


def evaluate_hour_gate(
    hours_spent: Decimal | float,
    hours_budgeted: Decimal | float = Decimal("40.00"),
    discrepancy_in_other_dept: bool = False,
) -> Dict[str, Any]:
    """40h PRD-001 Hour-Gated Dynamic Rescoping Rule (every fee/rescope requires written customer approval)."""
    spent = Decimal(str(hours_spent))
    budget = Decimal(str(hours_budgeted))
    if budget <= 0:
        raise ValueError("hours_budgeted must be positive.")
    pct = round(float((spent / budget) * Decimal(100)), 1)

    if not discrepancy_in_other_dept:
        return {
            "hours_budgeted": float(budget), "hours_spent": float(spent), "percent_consumed": pct,
            "action": "CONTINUE_CONTRACTED_SCOPE", "client_approval_required": False,
            "rationale": "Investigation remains within contracted Stage 0 scope.",
        }
    if spent <= Decimal("10.00"):
        return {
            "hours_budgeted": float(budget), "hours_spent": float(spent), "percent_consumed": pct,
            "action": "RESCOPE_TO_FOCUSED_SAME_QUOTE", "client_approval_required": True,
            "rationale": f"Only {spent}h (<=10h early pivot window) consumed: rescope to PRD-001 Focused at the SAME quote with written client confirmation.",
        }
    if pct > 50.0:
        return {
            "hours_budgeted": float(budget), "hours_spent": float(spent), "percent_consumed": pct,
            "action": "PROPOSE_ADDITIONAL_DEPARTMENT_CLIENT_APPROVAL_REQUIRED", "client_approval_required": True,
            "rationale": f"{spent}h ({pct}% > 50% threshold) consumed: propose additional department add-on. Mandatory written customer approval required.",
        }
    return {
        "hours_budgeted": float(budget), "hours_spent": float(spent), "percent_consumed": pct,
        "action": "MONITOR_MID_BAND_10_TO_20H", "client_approval_required": True,
        "rationale": f"{spent}h ({pct}%, 10h-20h mid-band) consumed: document cross-dept discrepancy and confirm scope boundary in writing.",
    }


def clamp_rpn_factor(value: Any) -> int:
    try:
        v = int(value)
    except (TypeError, ValueError):
        v = 5
    return max(1, min(10, v))


def compute_dept_vital(symptom_count: int, catalog_count: int) -> Tuple[str, float]:
    """Automatically determine department Indicative Status (GREEN/ORANGE/RED) and
    non-alarming Vital Score (15..100) strictly from reported symptom count."""
    cat_n = max(1, catalog_count)
    cnt = max(0, symptom_count)
    ratio = min(1.0, cnt / cat_n)
    # Calm floor at 15 in Stage 0 (nurse vitals — informative, never alarmist)
    vital = round(max(15.0, 100.0 - ratio * 85.0), 1)
    if cnt == 0:
        return "GREEN", 100.0
    if cnt >= 3 or ratio >= 0.5:
        return "RED", vital
    return "ORANGE", vital


def compute_stage0_vital_score(departments: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Compute headcount-weighted General Preliminary Vital Score (0..100) across active departments."""
    active = [d for d in departments if d.get("active", True)]
    if not active:
        return {
            "general_vital_score": 100.0,
            "vital_band": "Stable Baseline",
            "vital_color": "GREEN",
            "total_symptoms_reported": 0,
            "red_departments": 0,
            "orange_departments": 0,
            "green_departments": 0,
            "per_department": [],
        }

    weighted_sum = 0.0
    total_weight = 0.0
    total_symptoms = 0
    counts = {"RED": 0, "ORANGE": 0, "GREEN": 0}
    per_dept: List[Dict[str, Any]] = []

    for d in active:
        code = (d.get("code") or "").upper()
        cat_syms = arch.DEPARTMENT_CATALOG.get(code, {}).get("symptoms") or []
        syms = d.get("symptoms") or []
        status, vital = compute_dept_vital(len(syms), len(cat_syms) or 5)
        hc = max(1, int(d.get("headcount") or 1))
        weighted_sum += vital * hc
        total_weight += hc
        total_symptoms += len(syms)
        counts[status] += 1
        per_dept.append({
            "code": code,
            "name": d.get("name") or arch.DEPARTMENT_CATALOG.get(code, {}).get("name", code),
            "headcount": int(d.get("headcount") or 0),
            "symptom_count": len(syms),
            "indicative_status": status,
            "vital_score": vital,
        })

    general = round(weighted_sum / total_weight, 1) if total_weight > 0 else 100.0
    if general >= 80.0 and counts["RED"] == 0:
        band, color = "Stable Baseline", "GREEN"
    elif general >= 55.0:
        band, color = "Moderate Operational Friction", "ORANGE"
    else:
        band, color = "Priority Areas Identified", "ORANGE" if counts["RED"] <= 1 else "RED"

    return {
        "general_vital_score": general,
        "vital_band": band,
        "vital_color": color,
        "total_symptoms_reported": total_symptoms,
        "red_departments": counts["RED"],
        "orange_departments": counts["ORANGE"],
        "green_departments": counts["GREEN"],
        "per_department": per_dept,
    }


# ---------------------------------------------------------------------------
# 1. Stage 0 -> Dynamic Compilation of Target Product Environment
# ---------------------------------------------------------------------------
def compile_v3_stage1_environment(stage0: Dict[str, Any], lang: str = "en") -> Dict[str, Any]:
    """Deterministically compile a customized Stage 1 (PRD-001) environment from Stage 0.
    Guarantees 0 warehouse/inventory questions for SAAS and PRO archetypes.
    """
    archetype_code = (stage0.get("archetype") or "DIST").upper()
    if archetype_code not in arch.ARCHETYPES:
        archetype_code = "DIST"

    departments: List[Dict[str, Any]] = stage0.get("departments") or []
    active_depts = [d for d in departments if d.get("active", True)]

    # Auto-calculate indicative status & vital score per department from symptom counts
    vitals_summary = compute_stage0_vital_score(active_depts)
    vital_by_code = {p["code"]: p for p in vitals_summary["per_department"]}

    flagged_depts: List[Dict[str, Any]] = []
    for d in active_depts:
        code = (d.get("code") or "").upper()
        auto_status = vital_by_code.get(code, {}).get("indicative_status", "GREEN")
        # Respect auto-calculated status from symptoms; allow explicit status only if no symptoms exist yet
        effective_status = auto_status if (d.get("symptoms") or []) else (d.get("indicative_status") or auto_status).upper()
        if effective_status in ("RED", "ORANGE"):
            d_copy = dict(d)
            d_copy["indicative_status"] = effective_status
            d_copy["vital_score"] = vital_by_code.get(code, {}).get("vital_score", 100.0)
            flagged_depts.append(d_copy)
    # If user hasn't flagged any RED/ORANGE yet, fall back to all active depts
    target_depts = flagged_depts if flagged_depts else active_depts
    target_codes = {d["code"].upper() for d in target_depts if d.get("code")}

    bank = arch.get_question_bank_for_archetype(archetype_code, lang=lang)
    surgical_questions = [
        q for q in bank
        if q["module"] in target_codes and q["module"] != "STD"
    ]
    surgical_ids = {q["id"] for q in surgical_questions}

    # Add single mirror probe (+1 Q) for any touched archetype contradiction pair
    pairs = arch.get_contradiction_pairs_for_archetype(archetype_code)
    bank_by_id = {q["id"]: q for q in bank}
    mirror_probes: List[Dict[str, Any]] = []
    seen_mirrors = set()
    for cid, up_q, dn_q, desc, artifact in pairs:
        if up_q in surgical_ids and dn_q not in surgical_ids and dn_q in bank_by_id and dn_q not in seen_mirrors:
            q_copy = dict(bank_by_id[dn_q])
            q_copy["is_mirror_probe"] = True
            q_copy["mirror_pair_id"] = cid
            mirror_probes.append(q_copy)
            seen_mirrors.add(dn_q)
        elif dn_q in surgical_ids and up_q not in surgical_ids and up_q in bank_by_id and up_q not in seen_mirrors:
            q_copy = dict(bank_by_id[up_q])
            q_copy["is_mirror_probe"] = True
            q_copy["mirror_pair_id"] = cid
            mirror_probes.append(q_copy)
            seen_mirrors.add(up_q)

    # Recommend Stage 1 tier based on RED/ORANGE department count
    red_count = sum(1 for d in flagged_depts if (d.get("indicative_status") or "").upper() == "RED")
    flagged_count = len(flagged_depts)
    if flagged_count <= 1:
        potential_tier = "FOCUSED"
        est_hours = 20
    elif flagged_count <= 2 and red_count <= 1:
        potential_tier = "DEPARTMENT"
        est_hours = 40
    else:
        potential_tier = "MULTI_AREA"
        est_hours = 40 * min(flagged_count, 4)

    # Build Preliminary Operational Overview (strictly Stage 0 naming conventions!)
    reported_symptoms: List[Dict[str, Any]] = []
    for d in flagged_depts:
        reported_symptoms.append({
            "department_code": d["code"],
            "department_name": d.get("name") or arch.DEPARTMENT_CATALOG.get(d["code"], {}).get("name", d["code"]),
            "branch_headcount": int(d.get("headcount") or 0),
            "indicative_severity": (d.get("indicative_status") or "ORANGE").upper(),
            "reported_symptoms": d.get("symptoms") or [],
            "exception_note": (d.get("exception_note") or "").strip(),
        })

    initial_hypotheses = [
        f"Indicative friction concentrated in {s['department_name']} ({s['branch_headcount']} staff, {s['indicative_severity']}): "
        + (", ".join(s["reported_symptoms"][:2]) if s["reported_symptoms"] else "handoff/control gap reported.")
        for s in reported_symptoms
    ]
    if not initial_hypotheses:
        initial_hypotheses = ["No RED/ORANGE departments flagged yet — verify operational symptoms during discovery call."]

    return {
        "archetype": archetype_code,
        "archetype_name": arch.ARCHETYPES[archetype_code]["name"],
        "selected_product_branch": stage0.get("selected_product_branch") or "PRD-001",
        "stage0_vitals": vitals_summary,
        "potential_scope": {
            "tier": potential_tier,
            "estimated_technical_hours": est_hours,
            "target_departments": sorted(target_codes),
            "surgical_question_count": len(surgical_questions),
            "mirror_probe_count": len(mirror_probes),
            "total_archetype_bank_size": len(bank),
        },
        "preliminary_operational_overview": {
            "document_title": "Preliminary Operational Overview",
            "naming_discipline": "STAGE_0_PRELIMINARY_DISCOVERY",
            "company_name": stage0.get("company_name") or "Unnamed Prospect",
            "country": stage0.get("country") or "",
            "total_employees": stage0.get("total_employees") or "",
            "archetype_name": arch.ARCHETYPES[archetype_code]["name"],
            "general_vital_score": vitals_summary["general_vital_score"],
            "vital_band": vitals_summary["vital_band"],
            "total_symptoms_reported": vitals_summary["total_symptoms_reported"],
            "reported_symptoms": reported_symptoms,
            "initial_hypotheses": initial_hypotheses,
            "work_cycles": stage0.get("work_cycles") or [],
            "cta_note": (
                "This Preliminary Operational Overview is an initial operational vital-signs reading based on reported symptoms. "
                "Verified findings, evidence-supported conclusions, and assessed severity are established during a formal PRD-001 Assessment."
            ),
        },
        "compiled_questions": surgical_questions,
        "mirror_probes": mirror_probes,
        "applicable_contradiction_pairs": [
            {"id": p[0], "up_q": p[1], "dn_q": p[2], "description": p[3], "artifact": p[4]}
            for p in pairs
        ],
    }


# ---------------------------------------------------------------------------
# 2. Stage 1 Formal Assessment Evaluation (PRD-001)
# ---------------------------------------------------------------------------
def evaluate_v3_stage1(
    stage0: Dict[str, Any],
    stage1: Dict[str, Any],
    lang: str = "en",
) -> Dict[str, Any]:
    """Evaluate Stage 1 (PRD-001) responses across Core + Archetype Overlay questions,
    apply Evidence State Machine, detect contradictions, trigger Courtesy Probes from
    structured `attributed_adjacent_dept`, and enforce the 40h Hour-Gate."""
    archetype_code = (stage0.get("archetype") or "DIST").upper()
    bank = arch.get_question_bank_for_archetype(archetype_code, lang=lang)
    q_by_id = {q["id"]: q for q in bank}

    responses: Dict[str, str] = stage1.get("responses") or {}
    evidence_states: Dict[str, str] = stage1.get("evidence_states") or {}
    blamed_depts_raw: Dict[str, str] = stage1.get("attributed_adjacent_depts") or {}

    axis_buckets: Dict[str, List[float]] = {f"E{i}": [] for i in range(1, 7)}
    dept_buckets: Dict[str, List[float]] = {}
    verified_findings: List[Dict[str, Any]] = []
    q_scores: Dict[str, float] = {}

    for qid, raw_ans in responses.items():
        if qid not in q_by_id or not raw_ans:
            continue
        q = q_by_id[qid]
        ans = str(raw_ans).strip().upper()
        qtype = (q.get("qtype") or q.get("type") or "MC5").upper()
        base = SCORE_MAP_YN.get(ans) if qtype == "YN" else SCORE_MAP_MC5.get(ans)
        if base is None:
            continue
        ev_state = (evidence_states.get(qid) or "CLAIMED_UNVERIFIED").upper()
        mult = EVIDENCE_MULTIPLIERS.get(ev_state, 1.0)
        final_score = round(base * mult, 1)
        q_scores[qid] = final_score
        axis_buckets[q["axis"]].append(final_score)
        dept_buckets.setdefault(q["module"], []).append(final_score)

        if final_score <= 50.0 or ev_state == "OBSERVED_CONTRADICTED":
            verified_findings.append({
                "question_id": qid,
                "department": q["module"],
                "axis": q["axis"],
                "text": q["text"],
                "answer": ans,
                "evidence_state": ev_state,
                "assessed_score": final_score,
                "artifact": q.get("artifact", ""),
            })

    # Weighted OHI across 6 axes (matching GOFE canonical weights)
    weights = {"E1": 0.22, "E2": 0.20, "E3": 0.18, "E4": 0.16, "E5": 0.14, "E6": 0.10}
    axis_scores: Dict[str, Optional[float]] = {}
    weighted_sum = 0.0
    weight_used = 0.0
    for ax, w in weights.items():
        vals = axis_buckets[ax]
        if vals:
            avg = round(sum(vals) / len(vals), 1)
            axis_scores[ax] = avg
            weighted_sum += avg * w
            weight_used += w
        else:
            axis_scores[ax] = None
    ohi_score = round(weighted_sum / weight_used, 1) if weight_used > 0 else 0.0

    dept_scores = {
        mod: round(sum(vals) / len(vals), 1)
        for mod, vals in dept_buckets.items()
    }

    # Detect archetype-aware mirrored contradictions (delta >= 50)
    contradictions: List[Dict[str, Any]] = []
    for cid, up_q, dn_q, desc, artifact in arch.get_contradiction_pairs_for_archetype(archetype_code):
        if up_q in q_scores and dn_q in q_scores:
            delta = abs(q_scores[up_q] - q_scores[dn_q])
            if delta >= 50.0:
                contradictions.append({
                    "pair_id": cid,
                    "upstream_q": up_q,
                    "downstream_q": dn_q,
                    "upstream_score": q_scores[up_q],
                    "downstream_score": q_scores[dn_q],
                    "delta": round(delta, 1),
                    "description": desc,
                    "verification_artifact": artifact,
                })

    # Structured Courtesy Discovery Probes (triggered by attributed_adjacent_dept dropdown!)
    contracted_depts = {
        d["code"].upper() for d in (stage0.get("departments") or [])
        if d.get("active", True) and (d.get("indicative_status") or "").upper() in ("RED", "ORANGE")
    }
    courtesy_probes_triggered: List[Dict[str, Any]] = []
    blamed_set = {v.upper() for v in blamed_depts_raw.values() if v and v.upper() != "NONE"}
    for blamed_code in sorted(blamed_set):
        is_out_of_scope = blamed_code not in contracted_depts
        courtesy_probes_triggered.append({
            "target_department": blamed_code,
            "target_department_name": arch.DEPARTMENT_CATALOG.get(blamed_code, {}).get("name", blamed_code),
            "out_of_contracted_scope": is_out_of_scope,
            "probes": COURTESY_PROBES_EXTENDED.get(blamed_code, [
                f"How does {blamed_code} receive inputs and confirm completion back to upstream teams?"
            ]),
        })

    # Hour-Gated Dynamic Rescoping (40h PRD-001 Department baseline)
    hours_spent = max(0.0, float(stage1.get("hours_spent") or 0.0))
    raw_budget = float(stage1.get("hours_budgeted") or 40.0)
    hours_budgeted = raw_budget if raw_budget > 0 else 40.0
    has_cross_dept_discrepancy = any(p["out_of_contracted_scope"] for p in courtesy_probes_triggered) or bool(
        stage1.get("discrepancy_in_other_dept")
    )
    hour_gate = evaluate_hour_gate(
        hours_spent=Decimal(str(hours_spent)),
        hours_budgeted=Decimal(str(hours_budgeted)),
        discrepancy_in_other_dept=has_cross_dept_discrepancy,
    )

    if ohi_score < 45:
        assessed_severity = "CRITICAL_RED"
    elif ohi_score < 70:
        assessed_severity = "ELEVATED_ORANGE"
    else:
        assessed_severity = "CONTROLLED_GREEN"

    return {
        "naming_discipline": "STAGE_1_FORMAL_ASSESSMENT",
        "ohi_score": ohi_score,
        "assessed_severity": assessed_severity,
        "total_answered": len(q_scores),
        "axis_scores": axis_scores,
        "department_scores": dept_scores,
        "verified_findings": verified_findings,
        "contradictions": contradictions,
        "courtesy_probes_triggered": courtesy_probes_triggered,
        "hour_gate": hour_gate,
    }


# ---------------------------------------------------------------------------
# 3. Stage 2 Pure-Python OMG BPMN 2.0.2 XML + Visual <bpmndi:BPMNDiagram> Emitter
# ---------------------------------------------------------------------------
def generate_bpmn_202_with_di(
    case_id: str,
    company_name: str,
    active_departments: List[Dict[str, Any]],
    contradictions: List[Dict[str, Any]],
) -> str:
    """Emit valid OMG BPMN 2.0.2 XML with full <bpmndi:BPMNDiagram> visual coordinates
    so local bpmn-js@18.33.1 and Camunda/Signavio render crisp multi-swimlane diagrams
    with zero external Node.js dependencies."""
    NS_BPMN = "http://www.omg.org/spec/BPMN/20100524/MODEL"
    NS_BPMNDI = "http://www.omg.org/spec/BPMN/20100524/DI"
    NS_DC = "http://www.omg.org/spec/DD/20100524/DC"
    NS_DI = "http://www.omg.org/spec/DD/20100524/DI"

    ET.register_namespace("bpmn", NS_BPMN)
    ET.register_namespace("bpmndi", NS_BPMNDI)
    ET.register_namespace("dc", NS_DC)
    ET.register_namespace("di", NS_DI)

    depts = active_departments or [
        {"code": "VEN", "name": "Sales & Commercial"},
        {"code": "OPS", "name": "Operations & Fulfillment"},
        {"code": "FAC", "name": "Billing & Finance"},
    ]
    safe_id = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in case_id) or "GALDRAZ_CASE"

    defs = ET.Element(
        f"{{{NS_BPMN}}}definitions",
        {
            "id": f"Defs_{safe_id}",
            "targetNamespace": "https://galdraz.io/bpmn/2.0.2",
            "exporter": "Galdraz Triage v3",
            "exporterVersion": "3.0.0",
        },
    )

    collab_id = f"Collab_{safe_id}"
    part_id = f"Part_{safe_id}"
    proc_id = f"Process_{safe_id}"

    collab = ET.SubElement(defs, f"{{{NS_BPMN}}}collaboration", {"id": collab_id})
    ET.SubElement(
        collab,
        f"{{{NS_BPMN}}}participant",
        {"id": part_id, "name": f"{company_name} — Target Operational Flow", "processRef": proc_id},
    )

    proc = ET.SubElement(defs, f"{{{NS_BPMN}}}process", {"id": proc_id, "isExecutable": "false"})
    lane_set = ET.SubElement(proc, f"{{{NS_BPMN}}}laneSet", {"id": f"LaneSet_{safe_id}"})

    # Layout constants
    pool_x, pool_y = 120, 60
    lane_h = 135
    lane_w = max(920, 260 + len(depts) * 230 + len(contradictions) * 140)
    pool_h = lane_h * len(depts)

    # Track visual shapes & edges for BPMNDI
    shapes: List[Tuple[str, float, float, float, float, bool]] = []  # (el_id, x, y, w, h, is_horizontal)
    edges: List[Tuple[str, List[Tuple[float, float]]]] = []  # (flow_id, waypoints)

    shapes.append((part_id, pool_x, pool_y, lane_w, pool_h, True))

    lanes_by_code: Dict[str, ET.Element] = {}
    lane_y_center: Dict[str, float] = {}
    for idx, d in enumerate(depts):
        code = (d.get("code") or f"D{idx}").upper()
        name = d.get("name") or arch.DEPARTMENT_CATALOG.get(code, {}).get("name", code)
        lid = f"Lane_{code}"
        lane_el = ET.SubElement(lane_set, f"{{{NS_BPMN}}}lane", {"id": lid, "name": f"{code} — {name}"})
        lanes_by_code[code] = lane_el
        ly = pool_y + idx * lane_h
        lane_y_center[code] = ly + lane_h / 2.0
        shapes.append((lid, pool_x + 30, ly, lane_w - 30, lane_h, True))

    first_code = (depts[0].get("code") or "D0").upper()
    last_code = (depts[-1].get("code") or f"D{len(depts)-1}").upper()

    # Start Event in first lane
    start_id = "StartEvent_1"
    ET.SubElement(proc, f"{{{NS_BPMN}}}startEvent", {"id": start_id, "name": "Intake Trigger"})
    ET.SubElement(lanes_by_code[first_code], f"{{{NS_BPMN}}}flowNodeRef").text = start_id
    cur_x = pool_x + 90
    start_cx, start_cy = cur_x + 18, lane_y_center[first_code]
    shapes.append((start_id, cur_x, start_cy - 18, 36, 36, False))

    prev_id = start_id
    prev_out_x, prev_out_y = cur_x + 36, start_cy
    flow_seq = 1
    cur_x += 110

    # Create a standardized task in each active department lane
    for idx, d in enumerate(depts):
        code = (d.get("code") or f"D{idx}").upper()
        name = d.get("name") or arch.DEPARTMENT_CATALOG.get(code, {}).get("name", code)
        tid = f"Task_{code}_{idx+1}"
        ET.SubElement(proc, f"{{{NS_BPMN}}}task", {"id": tid, "name": f"{code}: Standardized Handoff & Control"})
        ET.SubElement(lanes_by_code[code], f"{{{NS_BPMN}}}flowNodeRef").text = tid

        ty_c = lane_y_center[code]
        tw, th = 160, 74
        shapes.append((tid, cur_x, ty_c - th / 2.0, tw, th, False))

        fid = f"Flow_{flow_seq}"
        flow_seq += 1
        ET.SubElement(proc, f"{{{NS_BPMN}}}sequenceFlow", {"id": fid, "sourceRef": prev_id, "targetRef": tid})
        if abs(prev_out_y - ty_c) < 1.0:
            edges.append((fid, [(prev_out_x, prev_out_y), (cur_x, ty_c)]))
        else:
            mid_x = (prev_out_x + cur_x) / 2.0
            edges.append((fid, [(prev_out_x, prev_out_y), (mid_x, prev_out_y), (mid_x, ty_c), (cur_x, ty_c)]))

        prev_id = tid
        prev_out_x, prev_out_y = cur_x + tw, ty_c
        cur_x += tw + 70

        # Insert an Exclusive Gateway if a contradiction touches this department
        matching_c = [
            c for c in contradictions
            if (c.get("upstream_q", "").startswith(code + "-") or c.get("downstream_q", "").startswith(code + "-"))
        ]
        if matching_c:
            c0 = matching_c[0]
            gid = f"Gw_{c0.get('pair_id', idx)}_{idx}"
            ET.SubElement(
                proc,
                f"{{{NS_BPMN}}}exclusiveGateway",
                {"id": gid, "name": f"Gate: {c0.get('pair_id', 'Verify')}"},
            )
            ET.SubElement(lanes_by_code[code], f"{{{NS_BPMN}}}flowNodeRef").text = gid
            shapes.append((gid, cur_x, ty_c - 25, 50, 50, False))

            fid_g = f"Flow_{flow_seq}"
            flow_seq += 1
            ET.SubElement(proc, f"{{{NS_BPMN}}}sequenceFlow", {"id": fid_g, "sourceRef": prev_id, "targetRef": gid})
            edges.append((fid_g, [(prev_out_x, prev_out_y), (cur_x, ty_c)]))

            prev_id = gid
            prev_out_x, prev_out_y = cur_x + 50, ty_c
            cur_x += 110

    # End Event in last lane
    end_id = "EndEvent_1"
    ET.SubElement(proc, f"{{{NS_BPMN}}}endEvent", {"id": end_id, "name": "Verified Closure"})
    ET.SubElement(lanes_by_code[last_code], f"{{{NS_BPMN}}}flowNodeRef").text = end_id
    end_cy = lane_y_center[last_code]
    shapes.append((end_id, cur_x, end_cy - 18, 36, 36, False))

    fid_end = f"Flow_{flow_seq}"
    ET.SubElement(proc, f"{{{NS_BPMN}}}sequenceFlow", {"id": fid_end, "sourceRef": prev_id, "targetRef": end_id})
    edges.append((fid_end, [(prev_out_x, prev_out_y), (cur_x, end_cy)]))

    # Emit BPMNDI visual diagram
    diagram = ET.SubElement(defs, f"{{{NS_BPMNDI}}}BPMNDiagram", {"id": f"BPMNDiagram_{safe_id}"})
    plane = ET.SubElement(diagram, f"{{{NS_BPMNDI}}}BPMNPlane", {"id": f"BPMNPlane_{safe_id}", "bpmnElement": collab_id})

    for el_id, x, y, w, h, is_horiz in shapes:
        attrs = {"id": f"Shape_{el_id}", "bpmnElement": el_id}
        if is_horiz:
            attrs["isHorizontal"] = "true"
        sh = ET.SubElement(plane, f"{{{NS_BPMNDI}}}BPMNShape", attrs)
        ET.SubElement(
            sh,
            f"{{{NS_DC}}}Bounds",
            {"x": f"{x:.0f}", "y": f"{y:.0f}", "width": f"{w:.0f}", "height": f"{h:.0f}"},
        )

    for flow_id, pts in edges:
        ed = ET.SubElement(plane, f"{{{NS_BPMNDI}}}BPMNEdge", {"id": f"Edge_{flow_id}", "bpmnElement": flow_id})
        for px, py in pts:
            ET.SubElement(ed, f"{{{NS_DI}}}waypoint", {"x": f"{px:.0f}", "y": f"{py:.0f}"})

    ET.indent(defs, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(defs, encoding="unicode")


# ---------------------------------------------------------------------------
# 4. Stage 2 Restored Analytical Engines (Dual-RACI, FMEA, COM-002 SOPs, LSW)
# ---------------------------------------------------------------------------
def validate_dual_raci(raci_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Enforce hard Dual-RACI invariant: EXACTLY 1 Accountable (A) and >= 1 Responsible (R) per task.
    Blocks Stage 3 promotion if any row fails."""
    errors: List[str] = []
    for idx, row in enumerate(raci_rows):
        task = row.get("task") or f"Task #{idx + 1}"
        assignments: Dict[str, str] = row.get("assignments") or {}
        vals = [str(v).strip().upper() for v in assignments.values()]
        a_count = sum(1 for v in vals if "A" in v)
        r_count = sum(1 for v in vals if "R" in v)
        if a_count != 1:
            errors.append(f"Row '{task}': must have EXACTLY 1 Accountable (A), found {a_count}.")
        if r_count < 1:
            errors.append(f"Row '{task}': must have AT LEAST 1 Responsible (R), found {r_count}.")
    return {
        "valid": len(errors) == 0 and len(raci_rows) > 0,
        "can_promote_to_stage3": len(errors) == 0 and len(raci_rows) > 0,
        "row_count": len(raci_rows),
        "blocking_errors": errors,
    }


def compute_fmea_register(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Compute Initial RPN = S*O*D and Clamped Residual RPN = S'*O'*D' (each factor strictly [1, 10])."""
    out: List[Dict[str, Any]] = []
    for item in items:
        s = clamp_rpn_factor(item.get("severity", 7))
        o = clamp_rpn_factor(item.get("occurrence", 6))
        d = clamp_rpn_factor(item.get("detection", 6))
        rs = clamp_rpn_factor(item.get("residual_severity", s))
        ro = clamp_rpn_factor(item.get("residual_occurrence", max(1, o - 3)))
        rd = clamp_rpn_factor(item.get("residual_detection", max(1, d - 3)))
        initial_rpn = s * o * d
        residual_rpn = rs * ro * rd
        reduction_pct = round(((initial_rpn - residual_rpn) / initial_rpn) * 100.0, 1) if initial_rpn > 0 else 0.0
        out.append({
            **item,
            "severity": s, "occurrence": o, "detection": d,
            "initial_rpn": initial_rpn,
            "residual_severity": rs, "residual_occurrence": ro, "residual_detection": rd,
            "residual_rpn": residual_rpn,
            "risk_reduction_pct": reduction_pct,
        })
    return out


def validate_sop_com002_caps(sops: List[Dict[str, Any]], tier: str = "DEPARTMENT") -> Dict[str, Any]:
    """Validate ISO 9001 SOP count against explicit numeric COM-002 complexity caps."""
    t = (tier or "DEPARTMENT").upper()
    cap = COM002_SOP_CAPS.get(t, 8)
    count = len(sops)
    return {
        "tier": t,
        "cap": cap,
        "count": count,
        "within_cap": count <= cap,
        "remaining": max(0, cap - count),
        "warning": None if count <= cap else f"COM-002 cap exceeded: {count}/{cap} SOPs for {t} tier (requires scope add-on).",
    }


def seed_stage2_environment(
    case_id: str,
    stage0: Dict[str, Any],
    stage1_eval: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Generate a customized Stage 2 (PRD-002) environment — works BOTH when promoted from Stage 1
    AND when routed directly from Stage 0!"""
    active_depts = [d for d in (stage0.get("departments") or []) if d.get("active", True)]
    if not active_depts:
        arch_code = (stage0.get("archetype") or "DIST").upper()
        default_codes = arch.ARCHETYPES.get(arch_code, arch.ARCHETYPES["DIST"])["default_departments"][:4]
        active_depts = [
            {"code": c, "name": arch.DEPARTMENT_CATALOG[c]["name"], "indicative_status": "ORANGE"}
            for c in default_codes
        ]

    contradictions = (stage1_eval or {}).get("contradictions") or []
    verified_findings = (stage1_eval or {}).get("verified_findings") or []

    bpmn_xml = generate_bpmn_202_with_di(
        case_id=case_id,
        company_name=stage0.get("company_name") or "Client",
        active_departments=active_depts,
        contradictions=contradictions,
    )

    # Auto-seed Dual-RACI rows (1 per active department handoff, valid 1A + 1R default)
    dept_codes = [d["code"].upper() for d in active_depts]
    raci_rows: List[Dict[str, Any]] = []
    for idx, d in enumerate(active_depts):
        code = d["code"].upper()
        next_code = dept_codes[(idx + 1) % len(dept_codes)] if len(dept_codes) > 1 else code
        assignments = {c: "" for c in dept_codes}
        assignments[code] = "A/R" if code == next_code else "A"
        if next_code != code:
            assignments[next_code] = "R"
        raci_rows.append({
            "task": f"{code} -> {next_code}: Standardized Handoff & Validation Gate",
            "assignments": assignments,
        })

    # Auto-seed FMEA from Stage 1 contradictions/findings OR Stage 0 RED/ORANGE symptoms
    fmea_seed: List[Dict[str, Any]] = []
    for c in contradictions:
        fmea_seed.append({
            "id": c["pair_id"],
            "failure_mode": c["description"],
            "control_action": f"Enforce digital gate + verify {c['verification_artifact']}",
            "severity": 8, "occurrence": 7, "detection": 7,
            "residual_severity": 6, "residual_occurrence": 3, "residual_detection": 3,
        })
    if not fmea_seed:
        for d in active_depts:
            if (d.get("indicative_status") or "").upper() in ("RED", "ORANGE"):
                sym = (d.get("symptoms") or ["Unstandardized handoff"])[0]
                fmea_seed.append({
                    "id": f"FMEA-{d['code']}",
                    "failure_mode": f"{d['code']}: {sym}",
                    "control_action": f"Deploy SOP + weekly KPI check for {d['code']}",
                    "severity": 8 if d.get("indicative_status") == "RED" else 6,
                    "occurrence": 7, "detection": 6,
                    "residual_severity": 5, "residual_occurrence": 3, "residual_detection": 3,
                })

    sops = [
        {
            "sop_id": f"SOP-{d['code']}-01",
            "department": d["code"],
            "title": f"{d.get('name', d['code'])} — Standard Operating Procedure & Handoff Gate",
            "trigger": "Upstream handoff / intake event",
            "kpi": "First-pass yield >= 95%, handoff SLA < 24h",
            "iso_clause": "ISO 9001:2015 §8.5.1",
        }
        for d in active_depts[:3]
    ]

    lsw = [
        {
            "role": arch.DEPARTMENT_CATALOG.get(d["code"], {}).get("role", d["code"]),
            "department": d["code"],
            "daily": "10-min queue/exception review",
            "weekly": "Audit 5 random handoffs + KPI scorecard",
            "monthly": "Review FMEA residual RPN & SOP compliance",
        }
        for d in active_depts[:4]
    ]

    roadmap = [
        {"wave": "Days 1-30 (Stabilize)", "focus": "Deploy Dual-RACI gates, stop critical handoff leaks, activate LSW"},
        {"wave": "Days 31-60 (Standardize)", "focus": "Roll out ISO 9001 SOPs, train leads, close top FMEA risks"},
        {"wave": "Days 61-90 (Automate & Audit)", "focus": "Verify KPI lift, prepare PRD-003 system integrations if authorized"},
    ]

    tier = "MULTI_AREA" if len(active_depts) >= 3 else "DEPARTMENT"
    return {
        "max_stage": "S2",
        "boundary_rule": arch.PRODUCT_BRANCHES["PRD-002"]["boundary_rule"],
        "bpmn_xml": bpmn_xml,
        "raci_rows": raci_rows,
        "raci_validation": validate_dual_raci(raci_rows),
        "fmea_register": compute_fmea_register(fmea_seed),
        "sops": sops,
        "sop_cap_status": validate_sop_com002_caps(sops, tier=tier),
        "lsw": lsw,
        "roadmap_30_60_90": roadmap,
        "seeded_from": "STAGE_1_VERIFIED" if stage1_eval else "STAGE_0_DIRECT_ROUTE",
    }


# ---------------------------------------------------------------------------
# 5. Stage 3 Dedicated Implementation Readiness (PRD-003 A/B/C/D)
# ---------------------------------------------------------------------------
def seed_stage3_environment(
    stage0: Dict[str, Any],
    stage2: Optional[Dict[str, Any]] = None,
    stage1_eval: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Generate Stage 3 (PRD-003) cumulative treatment environment — consolidates Stage 0 Vitals +
    Stage 1 Verified Findings + Stage 2 Approved Procedures (or seeds directly from Stage 0)."""
    vitals = compute_stage0_vital_score(stage0.get("departments") or [])
    treatment_items: List[Dict[str, Any]] = []

    # 1. Pull Stage 2 approved FMEA controls & SOPs (Specialist procedures)
    for f in (stage2 or {}).get("fmea_register") or []:
        treatment_items.append({
            "source": "Stage 2 (FMEA Control)",
            "id": f.get("id", "FMEA"),
            "issue": f.get("failure_mode", ""),
            "treatment_action": f.get("control_action", ""),
            "target_metric": f"Reduce RPN {f.get('initial_rpn', '?')} -> {f.get('residual_rpn', '?')}",
            "status": "PENDING",
        })
    # 2. Pull Stage 1 verified findings not yet covered
    for vf in (stage1_eval or {}).get("verified_findings") or []:
        treatment_items.append({
            "source": "Stage 1 (Verified Finding)",
            "id": vf.get("question_id", "S1"),
            "issue": f"[{vf.get('department', '')}] {vf.get('text', '')}",
            "treatment_action": f"Remediate verified gap (Evidence: {vf.get('evidence_state', '')})",
            "target_metric": f"Lift assessed score from {vf.get('assessed_score', 0)} to >= 75",
            "status": "PENDING",
        })
    # 3. Fallback to Stage 0 reported symptoms if routed directly from Stage 0
    if not treatment_items:
        for d in stage0.get("departments") or []:
            for sym in d.get("symptoms") or []:
                treatment_items.append({
                    "source": "Stage 0 (Direct Route)",
                    "id": d.get("code", "S0"),
                    "issue": f"[{d.get('code', '')}] {sym}",
                    "treatment_action": "Execute authorized implementation scope for reported friction",
                    "target_metric": "Verified closure & handover",
                    "status": "PENDING",
                })

    tracks = [
        {
            "track": "Track A",
            "name": "Operational Adoption & Coaching",
            "scope": "SOP rollout, Leader Standard Work cadence, role training & KPI dashboards",
            "enabled": True,
            "gated": False,
        },
        {
            "track": "Track B",
            "name": "System Integration & Automation",
            "scope": "ERP/CRM API connectors, webhook sync, automated intake & billing triggers",
            "enabled": True,
            "gated": False,
        },
        {
            "track": "Track C",
            "name": "Lightweight Custom Tooling",
            "scope": "Targeted validation portals, dispatch/handoff micro-apps",
            "enabled": False,
            "gated": False,
        },
        {
            "track": "Track D",
            "name": "Partner / Hardware Ecosystem",
            "scope": "Third-party telecom/hardware referrals (parked until post-incorporation + conflict disclosure)",
            "enabled": False,
            "gated": True,
            "gate_requirements": ["post_incorporation_verified", "conflict_disclosure_signed"],
        },
    ]
    return {
        "max_stage": "S3",
        "boundary_rule": arch.PRODUCT_BRANCHES["PRD-003"]["boundary_rule"],
        "cumulative_baseline": {
            "stage0_vital_score": vitals["general_vital_score"],
            "stage0_vital_band": vitals["vital_band"],
            "stage1_assessed_ohi": (stage1_eval or {}).get("ohi_score"),
            "stage1_contradictions_count": len((stage1_eval or {}).get("contradictions") or []),
            "stage2_sops_count": len((stage2 or {}).get("sops") or []),
            "stage2_fmea_count": len((stage2 or {}).get("fmea_register") or []),
        },
        "treatment_ledger": treatment_items,
        "tracks": tracks,
        "post_incorporation_verified": False,
        "conflict_disclosure_signed": False,
        "validation_checklist": [
            {"item": "UAT & parallel-run verification completed", "done": False},
            {"item": "Operational handover & staff training signed off", "done": False},
            {"item": "Client Acceptance & Closure executed", "done": False},
        ],
        "seeded_from": "STAGE_2_DESIGN" if stage2 else ("STAGE_1_VERIFIED" if stage1_eval else "STAGE_0_DIRECT_ROUTE"),
    }


# ---------------------------------------------------------------------------
# 6. Tamper-Evident Commercial Approval Hash Chain (Fixes N3/N4 Blind Spot #3)
# ---------------------------------------------------------------------------
def compute_approval_hash(
    case_id: str,
    action_type: str,
    approver_name: str,
    written_reference: str,
    timestamp_utc: str,
    prev_hash: str = "GENESIS",
) -> str:
    payload = f"{prev_hash}|{case_id}|{action_type}|{approver_name}|{written_reference}|{timestamp_utc}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def verify_approval_chain(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Verify sequential SHA-256 linkage across stored approval records."""
    prev = "GENESIS"
    for idx, rec in enumerate(records):
        expected_prev = rec.get("prev_hash", "")
        expected_hash = compute_approval_hash(
            case_id=str(rec.get("case_id", "")),
            action_type=str(rec.get("action_type", "")),
            approver_name=str(rec.get("approver_name", "")),
            written_reference=str(rec.get("written_reference", "")),
            timestamp_utc=str(rec.get("timestamp_utc", "")),
            prev_hash=prev,
        )
        if expected_prev != prev or rec.get("record_hash") != expected_hash:
            return {"valid": False, "checked": len(records), "broken_index": idx}
        prev = expected_hash
    return {"valid": True, "checked": len(records), "head_hash": prev}


# ---------------------------------------------------------------------------
# 7. Atomic GOFE.exe Schema: 2 Export (Strictly Compatible with Workspace.cs L52)
# ---------------------------------------------------------------------------
def export_v3_atomic_for_gofe(
    case_id: str,
    stage0: Dict[str, Any],
    stage1_eval: Optional[Dict[str, Any]],
    stage2: Optional[Dict[str, Any]],
    stage3: Optional[Dict[str, Any]],
    export_root: Path,
) -> Dict[str, str]:
    """Atomically write GOFE.exe Schema: 2 JSON + sidecar JSON + OMG BPMN 2.0.2 XML (with DI)."""
    inbox_dir = export_root / "import-inbox"
    sidecar_dir = export_root / "sidecars"
    bpmn_dir = export_root / "bpmn"
    for d in (inbox_dir, sidecar_dir, bpmn_dir):
        d.mkdir(parents=True, exist_ok=True)

    safe_id = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in case_id) or "GALDRAZ_CASE"
    now_iso = datetime.now(timezone.utc).isoformat()

    # Exact Schema: 2 structure accepted by Pablo's GOFE.exe Workspace.cs Line 52
    gofe_payload = {
        "Schema": 2,
        "SavedUtc": now_iso,
        "Customers": [
            {
                "Id": safe_id,
                "Name": stage0.get("company_name") or "Unnamed Company",
                "Country": stage0.get("country") or "",
                "Industry": arch.ARCHETYPES.get((stage0.get("archetype") or "DIST").upper(), {}).get("name", "B2B"),
                "PrimaryContact": stage0.get("contact_name") or "",
                "Notes": f"Branch: {stage0.get('selected_product_branch', 'PRD-001')} | Archetype: {stage0.get('archetype', 'DIST')}",
            }
        ],
        "Leads": [
            {
                "Id": f"LEAD-{safe_id}",
                "Company": stage0.get("company_name") or "Unnamed Company",
                "Stage": stage0.get("selected_product_branch") or "PRD-001",
                "OhiScore": (stage1_eval or {}).get("ohi_score", 0.0),
                "UpdatedUtc": now_iso,
            }
        ],
    }

    sidecar_payload = {
        "sidecar_version": "3.0.0",
        "case_id": case_id,
        "exported_utc": now_iso,
        "stage0": stage0,
        "stage1_evaluation": stage1_eval,
        "stage2_design": {k: v for k, v in (stage2 or {}).items() if k != "bpmn_xml"},
        "stage3_implementation": stage3,
    }

    bpmn_xml = (stage2 or {}).get("bpmn_xml") or generate_bpmn_202_with_di(
        case_id=case_id,
        company_name=stage0.get("company_name") or "Client",
        active_departments=[d for d in (stage0.get("departments") or []) if d.get("active", True)],
        contradictions=(stage1_eval or {}).get("contradictions") or [],
    )

    def _atomic_write(target: Path, content: str) -> str:
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_text(content, encoding="utf-8")
        os.replace(tmp, target)
        return str(target)

    p_gofe = _atomic_write(inbox_dir / f"{safe_id}.json", json.dumps(gofe_payload, indent=2))
    p_sidecar = _atomic_write(sidecar_dir / f"gofe-assessment-{safe_id}.json", json.dumps(sidecar_payload, indent=2))
    p_bpmn = _atomic_write(bpmn_dir / f"{safe_id}.bpmn", bpmn_xml)
    return {"gofe_schema2_json": p_gofe, "sidecar_json": p_sidecar, "bpmn_xml": p_bpmn}


# ---------------------------------------------------------------------------
# 8. Boardroom-Grade ReportLab PDF Generator (Stage 0 Overview & Stage 1 Report)
# ---------------------------------------------------------------------------
def _pdf_escape_winansi(text: Any) -> bytes:
    raw = (
        str(text or "")
        .replace("\u2014", "-")
        .replace("\u2013", "-")
        .replace("\u2022", "*")
        .replace("\u2192", "->")
    )
    encoded = raw.encode("cp1252", errors="replace")
    out = bytearray()
    for b in encoded:
        if b in (0x28, 0x29, 0x5C):  # '(', ')', '\\'
            out.append(0x5C)
        out.append(b)
    return bytes(out)


def _render_pure_python_overview_pdf(overview: Dict[str, Any]) -> bytes:
    """Zero-dependency stdlib PDF-1.4 renderer for WebAssembly / Pyodide runtimes without ReportLab."""
    ops: List[bytes] = []

    # Top dark header bar
    ops.append(b"0.06 0.09 0.16 rg 50 760 495 44 re f")
    ops.append(b"BT /F2 8 Tf 0.58 0.64 0.72 rg 62 790 Td (GALDRAZ | SOLUTIONS ENGINEERING) Tj ET")
    ops.append(b"BT /F2 15 Tf 1 1 1 rg 62 770 Td (Preliminary Operational Overview) Tj ET")

    meta_line = (
        f"Company: {overview.get('company_name', 'N/A')}  |  "
        f"Archetype: {overview.get('archetype_name', 'N/A')}  |  "
        f"Country: {overview.get('country', 'N/A')}  |  "
        f"Vital Score: {overview.get('general_vital_score', 'N/A')}/100 ({overview.get('vital_band', '')})"
    )
    ops.append(b"BT /F1 9 Tf 0.28 0.33 0.41 rg 50 742 Td (" + _pdf_escape_winansi(meta_line) + b") Tj ET")
    ops.append(b"0.80 0.84 0.88 RG 0.6 w 50 734 m 545 734 l S")

    y = 714

    def _draw_line(txt: str, bold: bool = False, size: int = 9, indent: int = 50, color: bytes = b"0.12 0.16 0.23") -> None:
        nonlocal y
        if y < 65:
            return
        font = b"/F2" if bold else b"/F1"
        ops.append(
            b"BT " + font + f" {size} Tf ".encode("ascii") + color + f" rg {indent} {y} Td (".encode("ascii")
            + _pdf_escape_winansi(txt) + b") Tj ET"
        )
        y -= size + 5

    _draw_line("1. Reported Symptoms & Indicative Severity by Department", bold=True, size=11, color=b"0.12 0.23 0.54")
    reported = overview.get("reported_symptoms") or []
    if not reported:
        _draw_line("* No RED/ORANGE areas flagged (GREEN baseline across active departments)", indent=58)
    else:
        for item in reported:
            head = (
                f"* {item.get('department_name', '')} "
                f"(Staff: {item.get('branch_headcount', 0)} | Indicative Severity: {item.get('indicative_severity', '')})"
            )
            _draw_line(head, bold=True, size=9, indent=58)
            sym_str = ", ".join(item.get("reported_symptoms") or ["None listed"])
            for wrapped in textwrap.wrap(f"Symptoms: {sym_str}", width=88):
                _draw_line(wrapped, bold=False, size=8, indent=68, color=b"0.28 0.33 0.41")

    y -= 6
    _draw_line("2. Initial Hypotheses", bold=True, size=11, color=b"0.12 0.23 0.54")
    for hyp in overview.get("initial_hypotheses") or []:
        for idx_w, wrapped in enumerate(textwrap.wrap(str(hyp), width=88)):
            prefix = "* " if idx_w == 0 else "  "
            _draw_line(prefix + wrapped, size=9, indent=58)

    y -= 6
    _draw_line("3. Next Step & Scope Discipline", bold=True, size=11, color=b"0.12 0.23 0.54")
    for wrapped in textwrap.wrap(str(overview.get("cta_note", "")), width=90):
        _draw_line(wrapped, size=9, indent=58)

    stream_bytes = b"\n".join(ops)
    objects: List[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
        f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii") + stream_bytes + b"\nendstream",
        b"<< /Title (Preliminary Operational Overview) /Author (Galdraz | Solutions Engineering) /Creator (Galdraz Triage v3) /Producer (Galdraz Triage v3 Pure-Python PDF-1.4) >>",
    ]

    buf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: List[int] = []
    for idx_obj, body in enumerate(objects, start=1):
        offsets.append(len(buf))
        buf.extend(f"{idx_obj} 0 obj\n".encode("ascii"))
        buf.extend(body)
        buf.extend(b"\nendobj\n")

    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    buf.extend(b"0000000000 65535 f \n")
    for off in offsets:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R /Info 7 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(buf)


def render_preliminary_overview_pdf(overview: Dict[str, Any]) -> bytes:
    """Render a crisp 1-page client-facing Preliminary Operational Overview PDF (zero keep-out leaks).
    Uses ReportLab when installed, with automatic stdlib PDF-1.4 fallback in WebAssembly / Pyodide."""
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError:
        return _render_pure_python_overview_pdf(overview)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title="Preliminary Operational Overview",
        author="Galdraz | Solutions Engineering",
        creator="Galdraz Triage v3",
    )
    styles = getSampleStyleSheet()
    title_st = ParagraphStyle("GTitle", parent=styles["Heading1"], fontSize=16, textColor=colors.HexColor("#0F172A"), spaceAfter=4)
    sub_st = ParagraphStyle("GSub", parent=styles["Normal"], fontSize=9.5, textColor=colors.HexColor("#475569"), spaceAfter=10)
    h2_st = ParagraphStyle("GH2", parent=styles["Heading2"], fontSize=11.5, textColor=colors.HexColor("#1E3A8A"), spaceBefore=10, spaceAfter=4)
    body_st = ParagraphStyle("GBody", parent=styles["Normal"], fontSize=9.5, leading=13, textColor=colors.HexColor("#1E293B"))

    story = [
        Paragraph("GALDRAZ | SOLUTIONS ENGINEERING", ParagraphStyle("Brand", parent=styles["Normal"], fontSize=8, textColor=colors.HexColor("#64748B"))),
        Paragraph("Preliminary Operational Overview", title_st),
        Paragraph(
            f"<b>Company:</b> {overview.get('company_name', 'N/A')} &nbsp;|&nbsp; "
            f"<b>Archetype:</b> {overview.get('archetype_name', 'N/A')} &nbsp;|&nbsp; "
            f"<b>Country:</b> {overview.get('country', 'N/A')} &nbsp;|&nbsp; "
            f"<b>Preliminary Vital Score:</b> {overview.get('general_vital_score', 'N/A')} / 100 ({overview.get('vital_band', '')})",
            sub_st,
        ),
        Paragraph("1. Reported Symptoms & Indicative Severity by Department", h2_st),
    ]

    rows = [["Department", "Staff", "Indicative Severity", "Reported Symptoms"]]
    for item in overview.get("reported_symptoms") or []:
        rows.append([
            item.get("department_name", ""),
            str(item.get("branch_headcount", 0)),
            item.get("indicative_severity", ""),
            ", ".join(item.get("reported_symptoms") or ["—"]),
        ])
    if len(rows) == 1:
        rows.append(["No RED/ORANGE areas flagged", "—", "GREEN", "—"])

    tbl = Table(rows, colWidths=[44 * mm, 16 * mm, 31 * mm, 81 * mm])
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(tbl)

    story.append(Paragraph("2. Initial Hypotheses", h2_st))
    for h in overview.get("initial_hypotheses") or []:
        story.append(Paragraph(f"• {h}", body_st))

    story.append(Spacer(1, 8))
    story.append(Paragraph("3. Next Step & Scope Discipline", h2_st))
    story.append(Paragraph(overview.get("cta_note", ""), body_st))

    doc.build(story)
    return buf.getvalue()
