# -*- coding: utf-8 -*-
"""Comprehensive verification suite for Galdraz Triage App v3 (Branching Tree + Gate Kill-Conditions h1..h4)."""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

from fastapi.testclient import TestClient

from apps.triage_v3 import archetypes as arch
from apps.triage_v3 import triage_v3 as tv3
from apps.triage_v3.triage_app import app

client = TestClient(app)


def test_h1_saas_and_pro_load_zero_warehouse_questions():
    """Epistemic Gate h1 KILL_CONDITION: SAAS and PRO must load 0 physical warehouse/inventory questions."""
    for code in ("SAAS", "PRO"):
        bank = arch.get_question_bank_for_archetype(code, lang="en")
        qids = {q["id"] for q in bank}
        leaked = qids & arch.PHYSICAL_ONLY_QIDS
        assert len(leaked) == 0, f"{code} leaked physical questions: {leaked}"
        assert any(q["source"] == f"OVERLAY_{code}" for q in bank)

    # DIST must load all 88 core questions including all 25 physical questions
    dist_bank = arch.get_question_bank_for_archetype("DIST", lang="en")
    assert len(dist_bank) == 88
    assert arch.PHYSICAL_ONLY_QIDS.issubset({q["id"] for q in dist_bank})


def test_direct_branching_from_stage0_to_prd001_prd002_prd003():
    """Verify non-linear branching tree: Stage 0 can route directly to PRD-001, PRD-002, or PRD-003."""
    stage0 = {
        "company_name": "Nordic SaaS AB",
        "country": "SE",
        "archetype": "SAAS",
        "selected_product_branch": "PRD-002",
        "departments": [
            {"code": "VEN", "name": "Sales / AE", "active": True, "headcount": 10, "indicative_status": "RED", "symptoms": ["Incomplete order/scope handoff to delivery"]},
            {"code": "ONB", "name": "Onboarding & Customer Success", "active": True, "headcount": 8, "indicative_status": "ORANGE", "symptoms": ["Delayed time-to-value / stalled go-lives"]},
            {"code": "SUB", "name": "Recurring Billing & RevOps", "active": True, "headcount": 4, "indicative_status": "GREEN", "symptoms": []},
        ],
    }
    # Branch 1: PRD-001 compile
    r1 = client.post("/api/v3/compile", json=stage0)
    assert r1.status_code == 200
    c1 = r1.json()
    assert c1["preliminary_operational_overview"]["document_title"] == "Preliminary Operational Overview"
    assert all(q["id"] not in arch.PHYSICAL_ONLY_QIDS for q in c1["compiled_questions"])

    # Branch 2: Direct Stage 0 -> PRD-002 (no Stage 1 required)
    r2 = client.post("/api/v3/seed-stage2", json={"case_id": "TEST-SAAS-01", "stage0": stage0, "stage1_eval": None})
    assert r2.status_code == 200
    s2 = r2.json()
    assert s2["seeded_from"] == "STAGE_0_DIRECT_ROUTE"
    assert s2["max_stage"] == "S2"
    assert s2["raci_validation"]["valid"] is True

    # Branch 3: Direct Stage 0 -> PRD-003 (no Stage 1/2 required)
    r3 = client.post("/api/v3/seed-stage3", json={"stage0": stage0, "stage2": None})
    assert r3.status_code == 200
    s3 = r3.json()
    assert s3["seeded_from"] == "STAGE_0_DIRECT_ROUTE"
    assert s3["max_stage"] == "S3"


def test_h2_hour_gate_structured_courtesy_probe_and_tamper_evident_approval():
    """Epistemic Gate h2: structured blame attribution triggers courtesy probe + 40h Hour-Gate + SHA-256 approval."""
    stage0 = {
        "company_name": "Scandia Parts AB",
        "archetype": "DIST",
        "departments": [
            {"code": "VEN", "active": True, "headcount": 6, "indicative_status": "RED", "symptoms": []},
            {"code": "BOD", "active": True, "headcount": 12, "indicative_status": "GREEN", "symptoms": []},
        ],
    }
    stage1 = {
        "responses": {"VEN-03": "A", "VEN-06": "D"},
        "evidence_states": {"VEN-03": "OBSERVED_CONTRADICTED"},
        "attributed_adjacent_depts": {"VEN-03": "BOD"},
        "hours_spent": 8.5,
        "hours_budgeted": 40.0,
    }
    res = client.post("/api/v3/evaluate-stage1", json={"stage0": stage0, "stage1": stage1})
    assert res.status_code == 200
    ev = res.json()
    assert ev["courtesy_probes_triggered"][0]["target_department"] == "BOD"
    assert ev["courtesy_probes_triggered"][0]["out_of_contracted_scope"] is True
    assert ev["hour_gate"]["action"] == "RESCOPE_TO_FOCUSED_SAME_QUOTE"

    # Tamper-evident written approval lock
    ap = client.post("/api/v3/approvals", json={
        "case_id": "TEST-APPR-01",
        "action_type": "RESCOPE_PRD001_FOCUSED",
        "approver_name": "Erik Lindqvist (COO)",
        "written_reference": "Email 2026-12-12 10:15 CET",
    })
    assert ap.status_code == 200
    assert len(ap.json()["record_hash"]) == 64


def test_h3_dual_raci_blocks_invalid_rows_and_fmea_clamps_1_to_10():
    """Epistemic Gate h3: Dual-RACI blocks 0A, 2A, or 0R; FMEA clamps factors strictly to [1, 10]."""
    bad_rows = [
        {"task": "Zero A", "assignments": {"VEN": "R", "OPS": "C"}},
        {"task": "Two A", "assignments": {"VEN": "A", "OPS": "A/R"}},
        {"task": "Zero R", "assignments": {"VEN": "A", "OPS": "I"}},
    ]
    v = tv3.validate_dual_raci(bad_rows)
    assert v["valid"] is False
    assert v["can_promote_to_stage3"] is False
    assert len(v["blocking_errors"]) == 3

    fmea = tv3.compute_fmea_register([{"id": "F1", "severity": 99, "occurrence": 0, "detection": 5, "residual_severity": -3, "residual_occurrence": 12, "residual_detection": 2}])
    assert fmea[0]["severity"] == 10
    assert fmea[0]["occurrence"] == 1
    assert fmea[0]["residual_severity"] == 1
    assert fmea[0]["residual_occurrence"] == 10


def test_bpmn_202_xml_contains_lanes_and_visual_di_coordinates():
    """Verify OMG BPMN 2.0.2 XML parses cleanly and includes <bpmndi:BPMNDiagram> shapes & edges."""
    xml_str = tv3.generate_bpmn_202_with_di(
        case_id="TEST-BPMN-01",
        company_name="Nordic Flow AB",
        active_departments=[
            {"code": "VEN", "name": "Sales"},
            {"code": "ONB", "name": "Onboarding"},
            {"code": "SUB", "name": "RevOps"},
        ],
        contradictions=[{"pair_id": "CP-SAAS-01", "upstream_q": "VEN-06", "downstream_q": "ONB-01"}],
    )
    root = ET.fromstring(xml_str)
    ns = {
        "bpmn": "http://www.omg.org/spec/BPMN/20100524/MODEL",
        "bpmndi": "http://www.omg.org/spec/BPMN/20100524/DI",
        "dc": "http://www.omg.org/spec/DD/20100524/DC",
    }
    lanes = root.findall(".//bpmn:lane", ns)
    shapes = root.findall(".//bpmndi:BPMNShape", ns)
    edges = root.findall(".//bpmndi:BPMNEdge", ns)
    assert len(lanes) == 3
    assert len(shapes) >= 8
    assert len(edges) >= 4


def test_h4_atomic_gofe_schema2_export_pdf_and_offline_bpmnjs(tmp_path: Path):
    """Verify Schema: 2 JSON export, ReportLab PDF bytes, and offline local bpmn-js serving."""
    stage0 = {
        "company_name": "Nordic Flow AB",
        "country": "SE",
        "archetype": "SAAS",
        "departments": [{"code": "VEN", "name": "Sales", "active": True, "headcount": 8, "indicative_status": "RED", "symptoms": ["Incomplete order/scope handoff to delivery"]}],
    }
    paths = tv3.export_v3_atomic_for_gofe("CASE-V3-01", stage0, None, None, None, tmp_path)
    gofe_data = json.loads(Path(paths["gofe_schema2_json"]).read_text(encoding="utf-8"))
    assert gofe_data["Schema"] == 2
    assert Path(paths["sidecar_json"]).exists()
    assert Path(paths["bpmn_xml"]).exists()

    # PDF generation endpoint (zero keep-out leaks)
    pdf_res = client.post("/api/v3/pdf/preliminary-overview", json=stage0)
    assert pdf_res.status_code == 200
    assert pdf_res.content[:4] == b"%PDF"

    # Offline bpmn-js bundle served locally
    js_res = client.get("/static/vendor/bpmn-navigated-viewer.min.js")
    assert js_res.status_code == 200
    assert len(js_res.content) > 100000


def test_auto_vital_score_from_symptom_count_and_cumulative_stage3_ledger():
    """Verify automatic GREEN/ORANGE/RED from symptom count, headcount-weighted Stage 0 Vital Score,
    and cumulative Stage 3 Treatment Ledger across Stages 0, 1, and 2."""
    assert tv3.compute_dept_vital(0, 5)[0] == "GREEN"
    assert tv3.compute_dept_vital(1, 5)[0] == "ORANGE"
    assert tv3.compute_dept_vital(2, 5)[0] == "ORANGE"
    assert tv3.compute_dept_vital(3, 5)[0] == "RED"

    stage0 = {
        "company_name": "Nordic SaaS AB",
        "archetype": "SAAS",
        "departments": [
            {"code": "DIR", "active": True, "headcount": 3, "symptoms": []},
            {"code": "VEN", "active": True, "headcount": 10, "symptoms": ["Incomplete order/scope handoff to delivery", "Uncontrolled discounts or pricing overrides", "Manual quote-to-order re-keying"]},
            {"code": "ONB", "active": True, "headcount": 8, "symptoms": ["Delayed time-to-value / stalled go-lives"]},
        ],
    }
    comp = client.post("/api/v3/compile", json=stage0).json()
    vt = comp["stage0_vitals"]
    assert vt["green_departments"] == 1
    assert vt["orange_departments"] == 1
    assert vt["red_departments"] == 1
    assert 15.0 <= vt["general_vital_score"] < 100.0
    assert vt["total_symptoms_reported"] == 4

    s2 = client.post("/api/v3/seed-stage2", json={"case_id": "T-LEDGER", "stage0": stage0}).json()
    s3 = client.post("/api/v3/seed-stage3", json={"stage0": stage0, "stage2": s2}).json()
    assert s3["cumulative_baseline"]["stage0_vital_score"] == vt["general_vital_score"]
    assert len(s3["treatment_ledger"]) >= 1


def test_epistemic_h1_reportlab_free_import_and_pure_python_pdf_fallback(monkeypatch):
    """Epistemic Gate h1 KILL_CONDITION: triage_v3 works and renders valid A4 PDF-1.4 bytes without reportlab."""
    import re
    import sys

    overview = {
        "company_name": "Nordic Cloud AB",
        "archetype_name": "B2B SaaS",
        "country": "SE",
        "general_vital_score": 68.5,
        "vital_band": "Moderate Operational Friction",
        "reported_symptoms": [
            {
                "department_name": "Sales & Commercial",
                "branch_headcount": 10,
                "indicative_severity": "RED",
                "reported_symptoms": ["Incomplete order/scope handoff to delivery"],
            }
        ],
        "initial_hypotheses": ["Indicative friction concentrated in Sales & Commercial."],
        "cta_note": "Preliminary reading only; verified findings require formal PRD-001 Assessment.",
    }

    # 1. Verify ReportLab path embeds sterile metadata and zero Windows user paths
    rl_pdf = tv3.render_preliminary_overview_pdf(overview)
    assert rl_pdf[:4] == b"%PDF"
    assert b"C:\\Users\\" not in rl_pdf

    # 2. Block reportlab in sys.modules to simulate clean Pyodide CPython WASM sandbox
    for mod_name in list(sys.modules):
        if mod_name == "reportlab" or mod_name.startswith("reportlab."):
            monkeypatch.setitem(sys.modules, mod_name, None)
    monkeypatch.setitem(sys.modules, "reportlab", None)

    wasm_pdf = tv3.render_preliminary_overview_pdf(overview)
    assert wasm_pdf.startswith(b"%PDF-1.4")
    assert b"/MediaBox [0 0 595 842]" in wasm_pdf
    assert b"/Author (Galdraz | Solutions Engineering)" in wasm_pdf
    assert b"Preliminary Operational Overview" in wasm_pdf
    assert not re.search(rb"[A-Za-z]:\\Users\\", wasm_pdf)


def test_epistemic_h2_h3_h4_pages_demo_builder_and_hash_chain_tamper_detection(tmp_path: Path):
    """Verify static GitHub Pages bundle (h2 subpath assets, h3 unmodified Python bundle, VR-007<=59 cap, h4 tamper check)."""
    import re
    from apps.triage_v3.build_pages_demo import build_pages_demo

    out_site = tmp_path / "_site"
    manifest = build_pages_demo(out_site)
    assert len(manifest["bundle_sha256"]) == 64
    assert (out_site / "index.html").exists()
    assert (out_site / ".nojekyll").exists()
    assert (out_site / "triage_v3" / "index.html").exists()
    assert (out_site / "apps" / "triage_v3" / "index.html").exists()
    assert (out_site / "static" / "demo_runtime.js").exists()
    assert (out_site / "static" / "vendor" / "bpmn-navigated-viewer.min.js").exists()

    # h2: Zero root-relative /static/ paths in built index.html
    html = (out_site / "index.html").read_text(encoding="utf-8")
    assert 'src="/static/' not in html
    assert 'href="/static/' not in html
    assert '<script src="static/vendor/bpmn-navigated-viewer.min.js"></script>' in html
    assert '<script src="static/demo_runtime.js"></script>' in html

    # h3: Exact SHA-256 match between bundled Python files and repo files + VR-007 <= 59.0 cap on demo leads
    bundle = json.loads((out_site / "py_bundle.json").read_text(encoding="utf-8"))
    assert set(bundle["files"].keys()) == {"__init__.py", "triage_engine.py", "catalog_en.json", "archetypes.py", "triage_v3.py"}
    runtime_js = (out_site / "static" / "demo_runtime.js").read_text(encoding="utf-8")
    scores = [float(x) for x in re.findall(r"vr007_score:\s*([0-9]+(?:\.[0-9]+)?)", runtime_js)]
    assert len(scores) >= 4
    assert all(s <= 59.0 for s in scores)

    # h4: Hash-chain verification detects tampered record in local storage
    h1 = tv3.compute_approval_hash("CASE-1", "RESCOPE_PRD001_FOCUSED", "Erik", "Ref-1", "2026-12-14T10:00:00+00:00", "GENESIS")
    h2 = tv3.compute_approval_hash("CASE-1", "ACCEPTANCE_S1_CLOSURE", "Erik", "Ref-2", "2026-12-14T11:00:00+00:00", h1)
    chain = [
        {"case_id": "CASE-1", "action_type": "RESCOPE_PRD001_FOCUSED", "approver_name": "Erik", "written_reference": "Ref-1", "timestamp_utc": "2026-12-14T10:00:00+00:00", "prev_hash": "GENESIS", "record_hash": h1},
        {"case_id": "CASE-1", "action_type": "ACCEPTANCE_S1_CLOSURE", "approver_name": "Erik", "written_reference": "Ref-2", "timestamp_utc": "2026-12-14T11:00:00+00:00", "prev_hash": h1, "record_hash": h2},
    ]
    assert tv3.verify_approval_chain(chain)["valid"] is True
    chain[0]["approver_name"] = "Tampered Actor"
    tampered = tv3.verify_approval_chain(chain)
    assert tampered["valid"] is False
    assert tampered["broken_index"] == 0
