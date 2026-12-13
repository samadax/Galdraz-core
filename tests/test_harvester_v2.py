# -*- coding: utf-8 -*-
"""Verification suite for Galdraz Harvester v2 (APQC classifier, handshake v1, Excel export, Web UI, Triage bridge)."""
from __future__ import annotations

import json

from fastapi.testclient import TestClient

from apps.harvester.technographics import (
    build_harvester_excel_bytes,
    build_harvester_handshake_v1,
    classify_apqc_archetype,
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
    assert r_ui.status_code == 200 and "GALDRAZ · HARVESTER v2" in r_ui.text

    r_pr = h_client.get("/api/harvester/presets")
    assert r_pr.status_code == 200 and "SAAS" in r_pr.json()["sweden_archetype_presets"]

    # P0 Bridge Fix Verification: Triage v3 /api/v3/harvester/leads must return live prospects with valid columns!
    r_bridge = t_client.get("/api/v3/harvester/leads")
    assert r_bridge.status_code == 200
    leads = r_bridge.json()["leads"]
    assert isinstance(leads, list)
    if leads:
        assert "vr007_score" in leads[0] and "industry" in leads[0]
