# -*- coding: utf-8 -*-
"""Automated test suite for Galdraz Open-Source Lead Harvester & VR-007 Pre-Qualifier."""

from __future__ import annotations

from pathlib import Path

from apps.harvester.db import (
    add_suppression_and_erase,
    connect_db,
    is_suppressed,
    purge_expired_gdpr,
    rollback_job,
    start_job,
    upsert_prospect,
)
from apps.harvester.prequalifier import (
    HARD_STOP_IDS,
    build_stage0_handoff_json,
    detect_erp_stack,
    detect_friction_signals,
    prequalify_prospect,
)
from apps.harvester.sources import filter_corporate_emails


def test_vr007_maximum_automated_score_invariant():
    """Even with maximal public signals, automated score MUST NEVER exceed 59.0 (<60 Conditional)
    and all 5 hard stops MUST remain strictly UNVERIFIED."""
    res = prequalify_prospect(
        company_name="Nordic Parts AB",
        country="SE",
        city="Gothenburg",
        employees=80,
        nace_sector="Wholesale Distribution",
        source_text="Seeking Orderkoordinator and Lagerkoordinator and Fakturering specialist with Monitor G5, Fortnox, and Excel.",
        has_active_ops_job=True,
        public_contact_title="Managing Director",
    )
    assert res["prequal_score"] == 59.0
    assert res["prequal_score"] < 60.0
    assert res["vr007_status"] == "PENDING_VERIFICATION"
    assert set(res["hard_stops"].keys()) == set(HARD_STOP_IDS)
    assert all(v == "UNVERIFIED" for v in res["hard_stops"].values())
    assert "Fortnox" in res["detected_erp_stack"]
    assert "Monitor G5" in res["detected_erp_stack"]


def test_erp_and_friction_detectors():
    text = "Vi söker en Orderkoordinator med erfarenhet av Business Central, Visma och manuell fakturering i Excel."
    erps = detect_erp_stack(text)
    sigs = detect_friction_signals(text)
    assert "Business Central" in erps
    assert "Visma" in erps
    assert "Excel/Manual" in erps
    assert "Order/Sales Coordination" in sigs
    assert "Billing/AR Friction" in sigs


def test_filter_corporate_emails_blocks_personal_and_noise():
    raw = [
        "john.doe@gmail.com",
        "owner@hotmail.com",
        "noreply@nordicparts.se",
        "error@sentry.io",
        "sales@nordicparts.se",
        "operations@nordicparts.se",
        "icon@2x.png",
    ]
    clean = filter_corporate_emails(raw, preferred_domain="nordicparts.se")
    assert "john.doe@gmail.com" not in clean
    assert "owner@hotmail.com" not in clean
    assert "noreply@nordicparts.se" not in clean
    assert clean[0] in ("operations@nordicparts.se", "sales@nordicparts.se")
    assert len(clean) == 2


def test_idempotent_upsert_preserves_verified_contacts(tmp_path: Path):
    conn = connect_db(tmp_path / "test.db")
    j1 = start_job(conn, "platsbanken_se", {"q": "test"})
    pq = prequalify_prospect("SwedLog AB", "SE", "Malmö", source_text="Orderkoordinator Fortnox", has_active_ops_job=True)

    ins1, row_id = upsert_prospect(conn, {
        "reg_number": "SE-556123-4567",
        "domain": "swedlog.se",
        "company_name": "SwedLog AB",
        "country": "SE",
        "city": "Malmö",
        "public_contact_name": "Anna Berg",
        "corporate_email": "anna@swedlog.se",
        **pq,
    }, job_id=j1)
    assert ins1 is True and row_id is not None

    # Re-scrape same company WITHOUT contact info -> existing contact MUST be preserved
    j2 = start_job(conn, "platsbanken_se", {"q": "test2"})
    ins2, row_id2 = upsert_prospect(conn, {
        "reg_number": "SE-556123-4567",
        "domain": "swedlog.se",
        "company_name": "SwedLog AB",
        "country": "SE",
        "city": "Malmö",
        "public_contact_name": "",
        "corporate_email": "",
        **pq,
    }, job_id=j2)
    assert ins2 is False and row_id2 == row_id
    row = conn.execute("SELECT * FROM prospects WHERE id = ?", (row_id,)).fetchone()
    assert row["public_contact_name"] == "Anna Berg"
    assert row["corporate_email"] == "anna@swedlog.se"


def test_gdpr_art17_suppression_erases_pii_and_blocks_reingest(tmp_path: Path):
    conn = connect_db(tmp_path / "gdpr.db")
    j1 = start_job(conn, "platsbanken_se", {})
    pq = prequalify_prospect("OptOut AB", "SE", "Stockholm", source_text="Fortnox", has_active_ops_job=True)

    upsert_prospect(conn, {
        "reg_number": "SE-559999-0001",
        "domain": "optout.se",
        "company_name": "OptOut AB",
        "country": "SE",
        "corporate_email": "info@optout.se",
        **pq,
    }, job_id=j1)

    deleted = add_suppression_and_erase(conn, "info@optout.se", reason="OPT_OUT")
    assert deleted == 1
    assert is_suppressed(conn, email="info@optout.se") is True
    # Confirm raw email is NOT stored in suppression_list (SHA-256 hash only)
    hashes = [r["hash_key"] for r in conn.execute("SELECT hash_key FROM suppression_list").fetchall()]
    assert all("optout.se" not in h and len(h) == 64 for h in hashes)

    # Attempt re-ingest -> strictly blocked
    ins, rid = upsert_prospect(conn, {
        "reg_number": "SE-559999-0001",
        "domain": "optout.se",
        "company_name": "OptOut AB",
        "country": "SE",
        "corporate_email": "info@optout.se",
        **pq,
    }, job_id=j1)
    assert ins is False and rid is None


def test_atomic_rollback_and_gdpr_ttl_purge(tmp_path: Path):
    conn = connect_db(tmp_path / "ops.db")
    j_good = start_job(conn, "platsbanken_se", {"q": "good"})
    j_bad = start_job(conn, "platsbanken_se", {"q": "bad"})
    pq = prequalify_prospect("Good AB", "SE", "Lund", source_text="Fortnox", has_active_ops_job=True)

    upsert_prospect(conn, {"reg_number": "SE-1", "company_name": "Good AB", "country": "SE", **pq}, job_id=j_good, ttl_days=0)
    upsert_prospect(conn, {"reg_number": "SE-2", "company_name": "Bad AB", "country": "SE", **pq}, job_id=j_bad, ttl_days=365)

    removed = rollback_job(conn, j_bad)
    assert removed == 1
    assert conn.execute("SELECT COUNT(*) FROM prospects").fetchone()[0] == 1

    # Purge expired TTL (ttl_days=0 -> already expired)
    purged = purge_expired_gdpr(conn, now_iso="2099-01-01T00:00:00Z")
    assert purged == 1
    assert conn.execute("SELECT COUNT(*) FROM prospects").fetchone()[0] == 0


def test_stage0_handoff_json_vr007_contract(tmp_path: Path):
    conn = connect_db(tmp_path / "handoff.db")
    j1 = start_job(conn, "platsbanken_se", {})
    pq = prequalify_prospect("Kattegat Supply AB", "SE", "Gothenburg", source_text="Orderkoordinator Monitor G5", has_active_ops_job=True)
    _, rid = upsert_prospect(conn, {
        "reg_number": "SE-556000-1111",
        "domain": "kattegatsupply.se",
        "company_name": "Kattegat Supply AB",
        "country": "SE",
        "city": "Gothenburg",
        "corporate_email": "ops@kattegatsupply.se",
        **pq,
    }, job_id=j1)
    row = dict(conn.execute("SELECT * FROM prospects WHERE id = ?", (rid,)).fetchone())
    payload = build_stage0_handoff_json(row)

    assert payload["schemaVersion"] == "1.0"
    assert payload["vr007_contract"] == "TPL-COM-001 v2.1"
    assert payload["stage"] == "STAGE_0_CRM_QUALIFICATION"
    assert payload["qualification"]["decision"] == "PENDING_VERIFICATION"
    assert payload["qualification"]["initial_score"] <= 59.0
    assert len(payload["qualification"]["unverified_hard_stops"]) == 5
