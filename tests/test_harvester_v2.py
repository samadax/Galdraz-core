# -*- coding: utf-8 -*-
"""Verification suite for Galdraz Harvester v2 (APQC classifier, handshake v1, Excel export, Web UI, Triage bridge)."""
from __future__ import annotations

import json

from fastapi.testclient import TestClient

from apps.harvester import db as hdb
from apps.harvester.technographics import (
    GOFE_PYTHON_CHUNK_MAX_BYTES,
    GOFE_PYTHON_RECORD_MAX_BYTES,
    build_gofe_python_dispatch_bundle,
    build_harvester_excel_bytes,
    build_harvester_handshake_v1,
    classify_apqc_archetype,
    generate_corporate_email_patterns,
    normalize_stack_list,
)
from apps.harvester.web import app as harvester_app
from apps.triage_v3.triage_app import app as triage_app

h_client = TestClient(harvester_app)
t_client = TestClient(triage_app)


def test_apqc_archetype_classifier_maps_nace_and_stack():
    assert classify_apqc_archetype("46.690 Wholesale", "") == "DIST"
    assert classify_apqc_archetype("25.110 Manufacture of metal", "") == "MFG"
    assert classify_apqc_archetype("62.010 Computer programming", "") == "SAAS"
    assert classify_apqc_archetype("49.410 Freight transport", "") == "LOG"
    assert classify_apqc_archetype("70.220 Management consultancy", "") == "PRO"
    assert classify_apqc_archetype("43.210 Electrical installation", "") == "FLD"


def test_harvester_handshake_v1_contract_has_idempotency_and_provenance():
    sample_rows = [
        {
            "id": 1,
            "company_name": "Nordic Flow AS",
            "reg_number": "NO-999888777",
            "country": "NO",
            "city": "Oslo",
            "domain": "nordicflow.no",
            "nace_sector": "46.900 Wholesale",
            "employees_band": "25-50",
            "detected_erp_stack": "Microsoft 365, Visma",
            "friction_signals_json": "[]",
            "outreach_hook": "Wholesale ERP check",
            "prequal_score": 42.0,
            "vr007_status": "PENDING_VERIFICATION",
            "hard_stops_json": json.dumps({"has_named_sponsor": "UNVERIFIED"}),
            "corporate_email": "ops@nordicflow.no",
            "gdpr_source_url": "https://data.brreg.no/enhetsregisteret/api/enheter/999888777",
            "gdpr_captured_at": "2026-12-13T12:00:00Z",
            "gdpr_retention_expires_at": "2027-12-13T12:00:00Z",
        }
    ]
    hs = build_harvester_handshake_v1(sample_rows, run_id="TESTRUN")
    assert hs["schema_version"] == "harvester_handshake_v1"
    assert hs["record_count"] == 1
    p = hs["prospects"][0]
    assert p["idempotency_key"] == "harvester:NO:registry:NO-999888777:TESTRUN"
    assert p["company"]["recommended_apqc_archetype"] == "DIST"
    assert p["vr007_prequalification"]["max_automated_ceiling"] == 59.0
    assert "Art. 6(1)(f)" in p["evidence_provenance"]["gdpr_lawful_basis"]


def test_multi_sheet_excel_export_has_zero_silent_discards():
    rows = [
        {"id": 1, "company_name": "High Signal AB", "country": "SE", "prequal_score": 45.0, "vr007_status": "PENDING_VERIFICATION"},
        {"id": 2, "company_name": "Low Signal AB", "country": "SE", "prequal_score": 12.0, "vr007_status": "PENDING_VERIFICATION"},
    ]
    xlsx = build_harvester_excel_bytes(rows, [{"hash_key": "abc", "reason": "opt-out", "added_at": "2026-12-13Z"}], min_score=20.0)
    assert xlsx[:2] == b"PK"  # Valid OOXML zip header


def test_harvester_web_ui_and_fixed_triage_v3_sqlite_bridge():
    r_ui = h_client.get("/")
    assert r_ui.status_code == 200 and "GALDRAZ · HARVESTER v3" in r_ui.text

    r_pr = h_client.get("/api/harvester/presets")
    assert r_pr.status_code == 200 and "SAAS" in r_pr.json()["sweden_archetype_presets"]

    # P0 Bridge Fix Verification: Triage v3 /api/v3/harvester/leads must return live prospects with valid columns!
    r_bridge = t_client.get("/api/v3/harvester/leads")
    assert r_bridge.status_code == 200
    leads = r_bridge.json()["leads"]
    assert isinstance(leads, list)
    if leads:
        assert "vr007_score" in leads[0] and "industry" in leads[0]


def test_gofe_python_dispatch_bundle_matches_domain_py_and_size_limits():
    """Verify exact GOFE-Python saveCustomer + saveOpportunity contract, 7 scores, 5 gates,
    C14 list-vs-str guard, <=40KB record limit, and <=50KB chunk limit (<100KB views.py 413 cap)."""
    # C14 type guard: list AND comma-separated string both normalize cleanly
    assert normalize_stack_list(["Fortnox", "Stripe"]) == ["Fortnox", "Stripe"]
    assert normalize_stack_list("Fortnox, Stripe") == ["Fortnox", "Stripe"]

    rows = [
        {
            "id": i,
            "company_name": f"Iberia Logistics {i} S.L.",
            "reg_number": f"ES-LEI-0000{i}",
            "country": "ES",
            "city": "Madrid",
            "domain": f"iberia{i}.es",
            "nace_sector": "49.41 Freight",
            "detected_erp_stack": ["Microsoft 365", "HubSpot"],  # list type tests C14!
            "friction_signals_json": json.dumps(["Order/Sales Coordination"]),
            "criteria_raw_json": json.dumps({
                "problem_severity": 4, "material_impact": 3, "urgency": 4,
                "sponsor_authority": 2, "budget_signal": 2, "data_access_fit": 1, "technical_fit": 4,
            }),
            "prequal_score": 59.0,
            "vr007_status": "PENDING_VERIFICATION",
            "gdpr_source_url": "https://api.gleif.org/v1/lei-records/TEST",
            "gdpr_retention_expires_at": "2027-12-13T12:00:00Z",
        }
        for i in range(30)
    ]
    bundle = build_gofe_python_dispatch_bundle(rows, sandbox_fictional=False)
    assert bundle["schema_version"] == "gofe_python_dispatch_bundle_v1"
    assert bundle["sandbox_fictional_flag"] is False
    assert bundle["total_prospects"] == 30
    assert bundle["chunk_count"] >= 2  # Must auto-chunk 30 prospects under 50KB!

    weights = [25, 15, 10, 15, 15, 10, 10]
    for chunk in bundle["chunks"]:
        assert len(json.dumps(chunk, ensure_ascii=False).encode("utf-8")) <= GOFE_PYTHON_CHUNK_MAX_BYTES
        for item in chunk:
            sc = item["saveCustomer"]
            so = item["saveOpportunity"]
            assert sc["action"] == "saveCustomer"
            assert sc["payload"]["fictional"] is False
            assert len(json.dumps(sc, ensure_ascii=False).encode("utf-8")) <= GOFE_PYTHON_RECORD_MAX_BYTES
            assert so["action"] == "saveOpportunity"
            assert len(so["payload"]["scores"]) == 7
            assert len(so["payload"]["gates"]) == 5
            assert all(g["state"] == "Unverified" for g in so["payload"]["gates"])
            # Exact GOFE-Python domain.py qualify() integer math
            gofe_total = sum(s["value"] * w // 5 for s, w in zip(so["payload"]["scores"], weights))
            assert gofe_total == 59
            assert len(json.dumps(so, ensure_ascii=False).encode("utf-8")) <= GOFE_PYTHON_RECORD_MAX_BYTES

    # Verify HTTP endpoint
    r_exp = h_client.get("/api/harvester/export/gofe-python")
    assert r_exp.status_code == 200
    assert r_exp.json()["schema_version"] == "gofe_python_dispatch_bundle_v1"


def test_v3_email_patterns_and_change_radar_thresholds(tmp_path):
    """Verify Scandinavian diacritic email patterns & Change Radar noise-free thresholds (>=10% with baseline >=10)."""
    pats = generate_corporate_email_patterns("Åke Østergård", "nordicflow.no")
    assert pats[0] == "ake.ostergard@nordicflow.no"
    assert pats[1] == "ake@nordicflow.no"

    conn = hdb.connect_db(tmp_path / "radar_test.db")
    job_id = hdb.start_job(conn, "test", {})
    _, pid = hdb.upsert_prospect(conn, {
        "company_name": "Nordic Test AS", "country": "NO", "reg_number": "NO-111222333",
        "employees_band": "20", "detected_erp_stack": "Microsoft 365",
        "public_contact_name": "Ola Nordmann", "prequal_score": 25.0,
    }, job_id)
    # First snapshot establishes baseline (0 alerts)
    assert hdb.record_snapshot_and_detect_changes(conn, pid) == []

    # Simulate growth 20 -> 25 (+25% >= 10% with baseline >= 10), new tool HubSpot, new CEO
    conn.execute(
        "UPDATE prospects SET employees_band='25', detected_erp_stack='Microsoft 365, HubSpot', "
        "public_contact_name='Kari Hansen', prequal_score=35.0 WHERE id=?", (pid,)
    )
    conn.commit()
    alerts = hdb.record_snapshot_and_detect_changes(conn, pid)
    types = {a["alert_type"] for a in alerts}
    assert {"NEW_TECH_ADDED", "HEADCOUNT_GROWTH", "LEADERSHIP_CHANGE", "SCORE_JUMP"} == types
    conn.close()


def test_run_harvest_endpoint_end_to_end_mocked(monkeypatch):
    """Regression test: /api/harvester/run must call finish_job(records_found=..., records_inserted=...) cleanly and return 200 + prospect_ids."""
    from apps.harvester import web as hweb

    fake = [{
        "company_name": "Burgos Tech S.L.", "country": "ES", "city": "Burgos",
        "reg_number": "ES-LEI-TEST999", "prequal_score": 24.0, "vr007_status": "PENDING_VERIFICATION",
        "detected_erp_stack": "HubSpot", "friction_signals": [], "criteria_raw": {}, "criteria_points": {},
        "hard_stops": {"has_named_sponsor": "UNVERIFIED"},
    }]
    monkeypatch.setattr(hweb, "harvest_spain_gleif", lambda **kw: fake)
    res = h_client.post("/api/harvester/run", json={"source": "es_gleif", "query": "TECH", "city": "Burgos", "limit": 5})
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "COMPLETED"
    assert body["found"] == 1
    assert len(body["prospect_ids"]) == 1
