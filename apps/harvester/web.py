# -*- coding: utf-8 -*-
"""Galdraz Harvester v2 — Standalone Local FastAPI Web UI (Port 8791).

100% open-source, €0, offline-capable local SQLite WAL interface:
  - Run live harvests across SE (Platsbanken), NO (Brønnøysund), FI (PRH), FR (SIRENE), DK (CVR)
  - 1-click Passive DNS + Polite selectolax Web Enrichment
  - Review both Outreach Queue (>=20.0) and Low-Signal Review Queue (<20.0) — zero silent discards
  - 1-click GDPR Art. 17 SHA-256 Suppression & Atomic Job Rollback
  - 1-click Export: `harvester_handshake_v1.json` (for GOFE Python & Triage v3) + Multi-Sheet Excel (.xlsx)
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from . import db
from .sources import harvest_sweden_platsbanken, lookup_denmark_cvr
from .technographics import (
    SWEDEN_ARCHETYPE_PRESETS,
    build_gofe_python_dispatch_bundle,
    build_harvester_excel_bytes,
    build_harvester_handshake_v1,
    check_domain_deliverability,
    classify_apqc_archetype,
    fetch_norway_leadership,
    fingerprint_domain_dns,
    generate_corporate_email_patterns,
    harvest_finland_prh,
    harvest_france_sirene,
    harvest_norway_brreg,
    harvest_norway_nav_jobs,
    harvest_spain_gleif,
    lookup_gleif_lei,
    normalize_stack_list,
    scan_corporate_site_polite,
)

UI_HTML = Path(__file__).resolve().parent / "harvester_ui.html"

app = FastAPI(
    title="Galdraz Harvester v2 · Multi-Country EU/Nordic B2B Lead Engine (GOFE Feeder)",
    version="2.0.0",
)


class HarvestRequest(BaseModel):
    source: str  # se_platsbanken | no_brreg | no_nav_jobs | fi_prh | fr_sirene | es_gleif | dk_cvr
    query: str = ""
    city: str = ""
    archetype_preset: str = "DIST"
    nace_prefix: str = "46"
    min_employees: int = 15
    max_employees: int = 250
    limit: int = 15


class SuppressRequest(BaseModel):
    identifier: str
    reason: str = "GDPR Art. 17 opt-out / suppression"


@app.get("/")
def serve_ui() -> FileResponse:
    return FileResponse(UI_HTML)


@app.get("/api/harvester/presets")
def get_presets() -> dict[str, Any]:
    return {
        "sweden_archetype_presets": SWEDEN_ARCHETYPE_PRESETS,
        "norway_nace_presets": {
            "DIST": {"nace": "46", "label": "46 — Wholesale & Distribution"},
            "MFG": {"nace": "25", "label": "25 — Fabricated Metal / Light Mfg"},
            "LOG": {"nace": "49", "label": "49 — Land Transport & Logistics"},
            "FLD": {"nace": "43", "label": "43 — Specialized Installation / Field"},
            "SAAS": {"nace": "62", "label": "62 — Software & IT Services"},
            "PRO": {"nace": "70", "label": "70 — Management & B2B Consulting"},
        },
    }


@app.get("/api/harvester/prospects")
def list_prospects(min_score: float = 0.0, country: str = "") -> dict[str, Any]:
    conn = db.connect_db()
    try:
        sql = "SELECT * FROM prospects WHERE prequal_score >= ?"
        params: list[Any] = [min_score]
        if country:
            sql += " AND country = ?"
            params.append(country.upper())
        sql += " ORDER BY id DESC LIMIT 250"
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
        for r in rows:
            r["archetype"] = classify_apqc_archetype(
                r.get("nace_sector") or "",
                f"{r.get('company_name', '')} {r.get('detected_erp_stack', '')}",
            )
            r["friction_signals"] = json.loads(r.get("friction_signals_json") or "[]")
        jobs = [
            dict(j)
            for j in conn.execute("SELECT * FROM scrape_jobs ORDER BY started_at DESC LIMIT 15").fetchall()
        ]
        sup_cnt = conn.execute("SELECT COUNT(*) FROM suppression_list").fetchone()[0]
        alerts = [
            dict(a)
            for a in conn.execute("SELECT * FROM change_alerts ORDER BY id DESC LIMIT 50").fetchall()
        ]
        return {
            "total": len(rows),
            "suppressions_count": sup_cnt,
            "alerts_count": len(alerts),
            "prospects": rows,
            "jobs": jobs,
            "alerts": alerts,
        }
    finally:
        conn.close()


@app.post("/api/harvester/run")
def run_harvest(req: HarvestRequest) -> dict[str, Any]:
    conn = db.connect_db()
    src = req.source.lower()
    job_id = db.start_job(conn, src, req.model_dump())
    try:
        records: list[dict[str, Any]] = []
        if src == "se_platsbanken":
            q = req.query.strip() or SWEDEN_ARCHETYPE_PRESETS.get(req.archetype_preset.upper(), "orderkoordinator Fortnox")
            if req.city.strip():
                q = f"{q} {req.city.strip()}"
            records = harvest_sweden_platsbanken(query=q, limit=req.limit)
        elif src == "no_brreg":
            records = harvest_norway_brreg(
                nace_prefix=req.nace_prefix or "46",
                min_employees=req.min_employees,
                max_employees=req.max_employees,
                limit=req.limit,
            )
            if req.city.strip():
                cl = req.city.strip().lower()
                records = [r for r in records if cl in (r.get("city") or "").lower()]
        elif src == "no_nav_jobs":
            records = harvest_norway_nav_jobs(
                keyword=req.query.strip(),
                city=req.city.strip(),
                limit=req.limit,
            )
        elif src == "fi_prh":
            q = req.query.strip() or "Logistics"
            records = harvest_finland_prh(name_query=q, limit=req.limit)
        elif src == "fr_sirene":
            q = req.query.strip() or "logistique distribution"
            if req.city.strip():
                q = f"{q} {req.city.strip()}"
            records = harvest_france_sirene(query=q, limit=req.limit)
        elif src == "es_gleif":
            records = harvest_spain_gleif(query=req.query.strip(), city=req.city.strip(), limit=req.limit)
        elif src == "dk_cvr":
            if not req.query.strip():
                raise HTTPException(status_code=400, detail="Enter a Danish company name or CVR number.")
            one = lookup_denmark_cvr(req.query.strip())
            if one:
                records = [one]
        else:
            raise HTTPException(status_code=400, detail=f"Unknown source: {req.source}")

        inserted = 0
        skipped_suppressed = 0
        alerts_triggered = 0
        returned_ids: list[int] = []
        for rec in records:
            st = db.upsert_prospect(conn, rec, job_id)
            if isinstance(st, tuple):
                was_inserted, pid = st
                if was_inserted:
                    inserted += 1
                if pid:
                    returned_ids.append(pid)
                    alerts_triggered += len(db.record_snapshot_and_detect_changes(conn, pid))
            elif st == "INSERTED":
                inserted += 1
            elif st == "SKIPPED_SUPPRESSED":
                skipped_suppressed += 1

        db.finish_job(conn, job_id, status="COMPLETED", found=len(records), inserted=inserted)
        return {
            "status": "COMPLETED",
            "job_id": job_id,
            "source": src,
            "found": len(records),
            "inserted": inserted,
            "skipped_suppressed": skipped_suppressed,
            "alerts_triggered": alerts_triggered,
            "prospect_ids": returned_ids,
        }
    except HTTPException:
        raise
    except Exception as exc:
        db.finish_job(conn, job_id, status="FAILED", found=0, inserted=0, error_log=str(exc))
        raise HTTPException(status_code=502, detail=f"Harvest failed: {exc}") from exc
    finally:
        conn.close()


@app.post("/api/harvester/enrich/{prospect_id}")
def enrich_prospect(prospect_id: int) -> dict[str, Any]:
    conn = db.connect_db()
    try:
        row = conn.execute("SELECT * FROM prospects WHERE id = ?", (prospect_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Prospect not found")
        d = dict(row)
        dom = d.get("domain") or ""
        reg = d.get("reg_number") or ""
        country = (d.get("country") or "").upper()

        # 1. Leadership lookup via official free registry (Norway brreg /roller)
        contact_name = d.get("public_contact_name") or ""
        contact_title = d.get("public_contact_title") or ""
        leadership = {}
        if country == "NO" and reg:
            leadership = fetch_norway_leadership(reg)
            if leadership.get("ceo_name"):
                contact_name = leadership["ceo_name"]
                contact_title = leadership["ceo_title"]

        # 2. Passive DNS + Polite HTML scan + Deliverability grade (MX/SPF/DMARC)
        scan = scan_corporate_site_polite(dom) if dom else {"erp_stack": [], "emails": [], "phones": [], "blocked_reason": "no_domain"}
        deliv = check_domain_deliverability(dom) if dom else {"grade": "LOW"}
        email_patterns = generate_corporate_email_patterns(contact_name, dom) if (contact_name and dom) else []

        existing_erps = normalize_stack_list(d.get("detected_erp_stack"))
        merged_erps = ", ".join(sorted(set(existing_erps + scan["erp_stack"])))
        email = d.get("corporate_email") or (scan["emails"][0] if scan["emails"] else (email_patterns[0] if email_patterns else ""))
        phone = d.get("corporate_phone") or (scan["phones"][0] if scan["phones"] else "")
        conn.execute(
            """UPDATE prospects SET detected_erp_stack=?, public_contact_name=?, public_contact_title=?,
               corporate_email=?, corporate_phone=?, updated_at=? WHERE id=?""",
            (merged_erps, contact_name, contact_title, email, phone, db.utc_now_iso(), prospect_id),
        )
        conn.commit()
        alerts = db.record_snapshot_and_detect_changes(conn, prospect_id)
        return {
            "status": "ENRICHED",
            "prospect_id": prospect_id,
            "leadership": leadership,
            "deliverability": deliv,
            "email_patterns": email_patterns,
            "scan": scan,
            "merged_stack": merged_erps,
            "alerts_triggered": alerts,
        }
    finally:
        conn.close()


@app.get("/api/harvester/dns-check")
def check_dns_live(domain: str) -> dict[str, Any]:
    return {"domain": domain, "dns_stack": fingerprint_domain_dns(domain)}


@app.get("/api/harvester/gleif")
def gleif_search(q: str, country: str = "") -> dict[str, Any]:
    return {"query": q, "records": lookup_gleif_lei(q, country=country)}


@app.post("/api/harvester/suppress")
def suppress_lead(req: SuppressRequest) -> dict[str, Any]:
    conn = db.connect_db()
    try:
        res = db.add_suppression_and_erase(conn, req.identifier, reason=req.reason)
        return {"status": "SUPPRESSED_AND_ERASED", **res}
    finally:
        conn.close()


@app.post("/api/harvester/rollback/{job_id}")
def rollback_scrape_job(job_id: str) -> dict[str, Any]:
    conn = db.connect_db()
    try:
        deleted = db.rollback_job(conn, job_id)
        return {"status": "ROLLED_BACK", "job_id": job_id, "deleted_prospects": deleted}
    finally:
        conn.close()


@app.post("/api/harvester/enrich-batch-dns")
def enrich_batch_dns(limit: int = 40) -> dict[str, Any]:
    """Passively fingerprint DNS TXT/MX records for all prospects with a domain (zero scraping)."""
    conn = db.connect_db()
    try:
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT id, domain, detected_erp_stack FROM prospects WHERE domain != '' ORDER BY id DESC LIMIT ?",
                (min(max(limit, 1), 100),),
            ).fetchall()
        ]
        updated = 0
        for r in rows:
            dns_stack = fingerprint_domain_dns(r["domain"])
            if not dns_stack:
                continue
            merged = ", ".join(sorted(set(normalize_stack_list(r.get("detected_erp_stack")) + dns_stack)))
            conn.execute(
                "UPDATE prospects SET detected_erp_stack=?, updated_at=? WHERE id=?",
                (merged, db.utc_now_iso(), r["id"]),
            )
            updated += 1
        conn.commit()
        return {"status": "COMPLETED", "scanned": len(rows), "updated": updated}
    finally:
        conn.close()


@app.get("/api/harvester/export/gofe-python")
def export_gofe_python(min_score: float = 0.0, sandbox_fictional: bool = False) -> Response:
    conn = db.connect_db()
    try:
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM prospects WHERE prequal_score >= ? ORDER BY prequal_score DESC",
                (min_score,),
            ).fetchall()
        ]
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        bundle = build_gofe_python_dispatch_bundle(rows, sandbox_fictional=sandbox_fictional)
        return Response(
            content=json.dumps(bundle, indent=2, ensure_ascii=False),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="gofe_python_dispatch_bundle_{run_id}.json"'},
        )
    finally:
        conn.close()


@app.get("/api/harvester/export/handshake-v1")
def export_handshake_v1(min_score: float = 0.0) -> Response:
    conn = db.connect_db()
    try:
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM prospects WHERE prequal_score >= ? ORDER BY prequal_score DESC",
                (min_score,),
            ).fetchall()
        ]
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        payload = build_harvester_handshake_v1(rows, run_id=run_id)
        return Response(
            content=json.dumps(payload, indent=2, ensure_ascii=False),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="harvester_handshake_v1_{run_id}.json"'},
        )
    finally:
        conn.close()


@app.get("/api/harvester/export/excel")
def export_excel(min_score: float = 20.0) -> Response:
    conn = db.connect_db()
    try:
        rows = [dict(r) for r in conn.execute("SELECT * FROM prospects ORDER BY prequal_score DESC").fetchall()]
        sups = [dict(s) for s in conn.execute("SELECT * FROM suppression_list ORDER BY added_at DESC").fetchall()]
        xlsx = build_harvester_excel_bytes(rows, sups, min_score=min_score)
        return Response(
            content=xlsx,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": 'attachment; filename="Galdraz_Harvester_Pipeline.xlsx"'},
        )
    finally:
        conn.close()
