# -*- coding: utf-8 -*-
"""Galdraz Triage v3 Application — Dynamic Branching Tree (Stage 0 -> PRD-001 | PRD-002 | PRD-003).

Pure v3 server (zero v2 legacy routes):
  - Pulls warm prospects read-only from `data/galdraz_harvester.db`
  - Persists cases + tamper-evident SHA-256 commercial approvals in `data/galdraz_triage.db`
  - Serves offline `bpmn-js@18.33.1` from `/static/vendor/`
  - Exports atomic GOFE.exe Schema: 2 JSON + Sidecar + OMG BPMN 2.0.2 XML (with DI)
  - Generates ReportLab 1-page Preliminary Operational Overview PDFs
"""
from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import archetypes as arch
from . import triage_v3 as tv3

ROOT = Path(__file__).resolve().parent.parent.parent
UI_HTML = Path(__file__).resolve().parent / "triage_ui.html"
STATIC_DIR = Path(__file__).resolve().parent / "static"
EXPORT_DIR = ROOT / "data" / "gofe_export"
TRIAGE_DB = ROOT / "data" / "galdraz_triage.db"
HARVESTER_DB = ROOT / "data" / "galdraz_harvester.db"

app = FastAPI(
    title="Galdraz Triage v3 · Dynamic Branching Tree (Stage 0 -> PRD-001|002|003) · BPMN 2.0.2 · GOFE.exe Feeder",
    version="3.0.0",
)
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _triage_conn() -> sqlite3.Connection:
    TRIAGE_DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(TRIAGE_DB))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS cases (
            case_id TEXT PRIMARY KEY,
            company_name TEXT NOT NULL,
            current_stage INTEGER NOT NULL DEFAULT 0,
            payload_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS commercial_approvals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_id TEXT NOT NULL,
            action_type TEXT NOT NULL,
            approver_name TEXT NOT NULL,
            written_reference TEXT NOT NULL,
            timestamp_utc TEXT NOT NULL,
            prev_hash TEXT NOT NULL,
            record_hash TEXT NOT NULL
        )"""
    )
    return conn


class CaseSaveRequest(BaseModel):
    case_id: str
    company_name: str
    current_stage: int = 0
    payload: dict[str, Any]


class V3ApprovalRequest(BaseModel):
    case_id: str
    action_type: str
    approver_name: str
    written_reference: str


@app.get("/")
def serve_ui() -> FileResponse:
    return FileResponse(UI_HTML)


@app.get("/api/v3/archetypes")
def v3_get_archetypes() -> dict[str, Any]:
    return arch.export_archetype_tree_payload()


@app.get("/api/v3/harvester/leads")
def v3_list_harvester_leads() -> dict[str, Any]:
    if not HARVESTER_DB.exists():
        return {"leads": []}
    conn = sqlite3.connect(f"file:{HARVESTER_DB}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT id, company_name, country, city, nace_sector AS industry, "
            "prequal_score AS vr007_score, vr007_status AS status, "
            "detected_erp_stack, corporate_email, domain "
            "FROM prospects ORDER BY prequal_score DESC LIMIT 50"
        ).fetchall()
        return {"leads": [dict(r) for r in rows]}
    except sqlite3.Error:
        return {"leads": []}
    finally:
        conn.close()


@app.get("/api/v3/cases")
def v3_list_cases() -> dict[str, Any]:
    with _triage_conn() as conn:
        rows = conn.execute(
            "SELECT case_id, company_name, current_stage, updated_at FROM cases ORDER BY updated_at DESC LIMIT 50"
        ).fetchall()
    return {"cases": [dict(r) for r in rows]}


@app.post("/api/v3/cases/save")
def v3_save_case(req: CaseSaveRequest) -> dict[str, Any]:
    now_iso = datetime.now(UTC).isoformat()
    with _triage_conn() as conn:
        conn.execute(
            """INSERT INTO cases (case_id, company_name, current_stage, payload_json, updated_at)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(case_id) DO UPDATE SET
                 company_name=excluded.company_name,
                 current_stage=excluded.current_stage,
                 payload_json=excluded.payload_json,
                 updated_at=excluded.updated_at""",
            (req.case_id, req.company_name, req.current_stage, json.dumps(req.payload), now_iso),
        )
        conn.commit()
    return {"status": "SAVED", "case_id": req.case_id, "updated_at": now_iso}


@app.get("/api/v3/cases/{case_id}")
def v3_get_case(case_id: str) -> dict[str, Any]:
    with _triage_conn() as conn:
        row = conn.execute(
            "SELECT case_id, company_name, current_stage, payload_json, updated_at FROM cases WHERE case_id = ?",
            (case_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Case not found")
    return {
        "case_id": row["case_id"],
        "company_name": row["company_name"],
        "current_stage": row["current_stage"],
        "updated_at": row["updated_at"],
        "payload": json.loads(row["payload_json"]),
    }


@app.post("/api/v3/compile")
def v3_compile_stage0(payload: dict[str, Any]) -> dict[str, Any]:
    return tv3.compile_v3_stage1_environment(payload, lang=payload.get("lang", "en"))


@app.post("/api/v3/evaluate-stage1")
def v3_evaluate_stage1(payload: dict[str, Any]) -> dict[str, Any]:
    return tv3.evaluate_v3_stage1(
        stage0=payload.get("stage0") or {},
        stage1=payload.get("stage1") or {},
        lang=payload.get("lang", "en"),
    )


@app.post("/api/v3/seed-stage2")
def v3_seed_stage2(payload: dict[str, Any]) -> dict[str, Any]:
    return tv3.seed_stage2_environment(
        case_id=payload.get("case_id") or "CASE-001",
        stage0=payload.get("stage0") or {},
        stage1_eval=payload.get("stage1_eval"),
    )


@app.post("/api/v3/validate-stage2")
def v3_validate_stage2(payload: dict[str, Any]) -> dict[str, Any]:
    raci_val = tv3.validate_dual_raci(payload.get("raci_rows") or [])
    fmea_calc = tv3.compute_fmea_register(payload.get("fmea_register") or [])
    sop_cap = tv3.validate_sop_com002_caps(payload.get("sops") or [], tier=payload.get("tier", "DEPARTMENT"))
    return {"raci_validation": raci_val, "fmea_register": fmea_calc, "sop_cap_status": sop_cap}


@app.post("/api/v3/seed-stage3")
def v3_seed_stage3(payload: dict[str, Any]) -> dict[str, Any]:
    return tv3.seed_stage3_environment(
        stage0=payload.get("stage0") or {},
        stage2=payload.get("stage2"),
        stage1_eval=payload.get("stage1_eval"),
    )


@app.post("/api/v3/approvals")
def v3_record_approval(req: V3ApprovalRequest) -> dict[str, Any]:
    if not req.approver_name.strip() or not req.written_reference.strip():
        raise HTTPException(status_code=400, detail="Approver name and written reference are mandatory.")
    now_iso = datetime.now(UTC).isoformat()
    with _triage_conn() as conn:
        row = conn.execute(
            "SELECT record_hash FROM commercial_approvals WHERE case_id = ? ORDER BY id DESC LIMIT 1",
            (req.case_id,),
        ).fetchone()
        prev_hash = row["record_hash"] if row else "GENESIS"
        rec_hash = tv3.compute_approval_hash(
            req.case_id, req.action_type, req.approver_name.strip(), req.written_reference.strip(), now_iso, prev_hash
        )
        conn.execute(
            """INSERT INTO commercial_approvals
               (case_id, action_type, approver_name, written_reference, timestamp_utc, prev_hash, record_hash)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (req.case_id, req.action_type, req.approver_name.strip(), req.written_reference.strip(), now_iso, prev_hash, rec_hash),
        )
        conn.commit()
    return {
        "status": "APPROVED_LOCKED",
        "case_id": req.case_id,
        "action_type": req.action_type,
        "approver_name": req.approver_name.strip(),
        "written_reference": req.written_reference.strip(),
        "timestamp_utc": now_iso,
        "record_hash": rec_hash,
    }


@app.get("/api/v3/approvals/{case_id}")
def v3_list_approvals(case_id: str) -> dict[str, Any]:
    with _triage_conn() as conn:
        rows = conn.execute(
            "SELECT id, case_id, action_type, approver_name, written_reference, timestamp_utc, prev_hash, record_hash "
            "FROM commercial_approvals WHERE case_id = ? ORDER BY id ASC",
            (case_id,),
        ).fetchall()
    approvals = [dict(r) for r in rows]
    return {
        "case_id": case_id,
        "approvals": approvals,
        "chain_verification": tv3.verify_approval_chain(approvals),
    }


@app.post("/api/v3/export-gofe")
def v3_export_gofe(payload: dict[str, Any]) -> dict[str, Any]:
    paths = tv3.export_v3_atomic_for_gofe(
        case_id=payload.get("case_id") or "CASE-001",
        stage0=payload.get("stage0") or {},
        stage1_eval=payload.get("stage1_eval"),
        stage2=payload.get("stage2"),
        stage3=payload.get("stage3"),
        export_root=EXPORT_DIR,
    )
    return {"status": "EXPORTED_ATOMICALLY", "gofe_schema": 2, "files": paths}


@app.post("/api/v3/pdf/preliminary-overview")
def v3_pdf_preliminary_overview(payload: dict[str, Any]) -> Response:
    compiled = tv3.compile_v3_stage1_environment(payload, lang=payload.get("lang", "en"))
    pdf_bytes = tv3.render_preliminary_overview_pdf(compiled["preliminary_operational_overview"])
    fname = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in (payload.get("company_name") or "prospect"))
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="Galdraz_Preliminary_Overview_{fname}.pdf"'},
    )
