# -*- coding: utf-8 -*-
"""SQLite WAL persistence, GDPR Art. 17 hashed suppression, TTL purge, and atomic job rollback."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "galdraz_harvester.db"

SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS scrape_jobs (
    job_id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    query_params TEXT NOT NULL,
    max_cost_eur REAL NOT NULL DEFAULT 0.0,
    status TEXT NOT NULL,
    records_found INTEGER NOT NULL DEFAULT 0,
    records_inserted INTEGER NOT NULL DEFAULT 0,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    error_log TEXT
);

CREATE TABLE IF NOT EXISTS suppression_list (
    hash_key TEXT PRIMARY KEY,
    reason TEXT NOT NULL,
    added_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS prospects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reg_number TEXT UNIQUE,
    domain TEXT UNIQUE,
    company_name TEXT NOT NULL,
    country TEXT NOT NULL,
    city TEXT DEFAULT '',
    nace_sector TEXT DEFAULT '',
    employees_band TEXT DEFAULT '',
    est_revenue_eur TEXT DEFAULT '',
    detected_erp_stack TEXT DEFAULT '',
    friction_signals_json TEXT NOT NULL DEFAULT '[]',
    public_contact_name TEXT DEFAULT '',
    public_contact_title TEXT DEFAULT '',
    corporate_email TEXT DEFAULT '',
    corporate_phone TEXT DEFAULT '',
    outreach_hook TEXT DEFAULT '',
    prequal_score REAL NOT NULL DEFAULT 0.0,
    criteria_raw_json TEXT NOT NULL DEFAULT '{}',
    criteria_points_json TEXT NOT NULL DEFAULT '{}',
    hard_stops_json TEXT NOT NULL,
    vr007_status TEXT NOT NULL DEFAULT 'PENDING_VERIFICATION',
    last_job_id TEXT,
    created_job_id TEXT,
    gdpr_source_url TEXT DEFAULT '',
    gdpr_captured_at TEXT NOT NULL,
    gdpr_retention_expires_at TEXT NOT NULL,
    crm_stage TEXT NOT NULL DEFAULT 'NEW',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS prospect_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prospect_id INTEGER NOT NULL,
    employees_count INTEGER,
    detected_erp_stack TEXT DEFAULT '',
    public_contact_name TEXT DEFAULT '',
    prequal_score REAL NOT NULL DEFAULT 0.0,
    captured_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS change_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prospect_id INTEGER NOT NULL,
    company_name TEXT NOT NULL,
    alert_type TEXT NOT NULL,
    details TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def hash_identifier(value: str) -> str:
    cleaned = (value or "").strip().lower()
    return hashlib.sha256(cleaned.encode("utf-8")).hexdigest()


def connect_db(db_path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)
    return conn


def start_job(
    conn: sqlite3.Connection,
    source: str,
    query_params: dict[str, Any],
    max_cost_eur: float = 0.0,
) -> str:
    job_id = f"job_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    conn.execute(
        """INSERT INTO scrape_jobs (job_id, source, query_params, max_cost_eur, status, started_at)
           VALUES (?, ?, ?, ?, 'RUNNING', ?)""",
        (job_id, source, json.dumps(query_params, ensure_ascii=False), max_cost_eur, utc_now_iso()),
    )
    conn.commit()
    return job_id


def finish_job(
    conn: sqlite3.Connection,
    job_id: str,
    status: str,
    records_found: int,
    records_inserted: int,
    error_log: str | None = None,
) -> None:
    conn.execute(
        """UPDATE scrape_jobs
           SET status = ?, records_found = ?, records_inserted = ?, finished_at = ?, error_log = ?
           WHERE job_id = ?""",
        (status, records_found, records_inserted, utc_now_iso(), error_log, job_id),
    )
    conn.commit()


def is_suppressed(conn: sqlite3.Connection, email: str = "", domain: str = "") -> bool:
    candidates = [c.strip().lower() for c in (email, domain) if c and c.strip()]
    if not candidates:
        return False
    hashes = [hash_identifier(c) for c in candidates]
    placeholders = ",".join("?" for _ in hashes)
    row = conn.execute(
        f"SELECT 1 FROM suppression_list WHERE hash_key IN ({placeholders}) LIMIT 1",
        hashes,
    ).fetchone()
    return row is not None


def add_suppression_and_erase(
    conn: sqlite3.Connection,
    identifier: str,
    reason: str = "OPT_OUT",
) -> int:
    """GDPR Art. 17 erasure: store ONLY SHA-256 hash in suppression_list and delete matching prospect PII."""
    cleaned = (identifier or "").strip().lower()
    if not cleaned:
        raise ValueError("Identifier (email or domain) cannot be empty.")
    h = hash_identifier(cleaned)
    conn.execute(
        """INSERT OR REPLACE INTO suppression_list (hash_key, reason, added_at)
           VALUES (?, ?, ?)""",
        (h, reason.upper(), utc_now_iso()),
    )
    cur = conn.execute(
        """DELETE FROM prospects
           WHERE LOWER(corporate_email) = ? OR LOWER(domain) = ?""",
        (cleaned, cleaned),
    )
    conn.commit()
    return cur.rowcount


def upsert_prospect(
    conn: sqlite3.Connection,
    record: dict[str, Any],
    job_id: str,
    ttl_days: int = 365,
) -> tuple[bool, int | None]:
    """Idempotent upsert: skips suppressed records; preserves existing contact fields on update.
    Returns (was_inserted, row_id).
    """
    email = (record.get("corporate_email") or "").strip().lower()
    domain = (record.get("domain") or "").strip().lower() or None
    reg_number = (record.get("reg_number") or "").strip() or None

    if is_suppressed(conn, email=email, domain=domain or ""):
        return False, None

    now_dt = datetime.now(timezone.utc)
    now_iso = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    expires_iso = (now_dt + timedelta(days=ttl_days)).strftime("%Y-%m-%dT%H:%M:%SZ")

    existing = None
    if reg_number:
        existing = conn.execute("SELECT * FROM prospects WHERE reg_number = ?", (reg_number,)).fetchone()
    if existing is None and domain:
        existing = conn.execute("SELECT * FROM prospects WHERE domain = ?", (domain,)).fetchone()

    signals_json = json.dumps(record.get("friction_signals", []), ensure_ascii=False)
    raw_json = json.dumps(record.get("criteria_raw", {}), ensure_ascii=False)
    pts_json = json.dumps(record.get("criteria_points", {}), ensure_ascii=False)
    stops_json = json.dumps(record.get("hard_stops", {}), ensure_ascii=False)

    if existing is None:
        cur = conn.execute(
            """INSERT INTO prospects (
                reg_number, domain, company_name, country, city, nace_sector,
                employees_band, est_revenue_eur, detected_erp_stack, friction_signals_json,
                public_contact_name, public_contact_title, corporate_email, corporate_phone,
                outreach_hook, prequal_score, criteria_raw_json, criteria_points_json,
                hard_stops_json, vr007_status, last_job_id, created_job_id,
                gdpr_source_url, gdpr_captured_at, gdpr_retention_expires_at, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                reg_number, domain, record["company_name"], record["country"],
                record.get("city", ""), record.get("nace_sector", ""),
                record.get("employees_band", ""), record.get("est_revenue_eur", ""),
                record.get("detected_erp_stack", ""), signals_json,
                record.get("public_contact_name", ""), record.get("public_contact_title", ""),
                email, record.get("corporate_phone", ""),
                record.get("outreach_hook", ""), float(record.get("prequal_score", 0.0)),
                raw_json, pts_json, stops_json,
                record.get("vr007_status", "PENDING_VERIFICATION"),
                job_id, job_id,
                record.get("gdpr_source_url", ""), now_iso, expires_iso, now_iso,
            ),
        )
        conn.commit()
        return True, cur.lastrowid

    # Idempotent update: preserve existing verified contact fields if already populated
    merged_signals = list(dict.fromkeys(json.loads(existing["friction_signals_json"]) + record.get("friction_signals", [])))
    keep_contact_name = existing["public_contact_name"] or record.get("public_contact_name", "")
    keep_contact_title = existing["public_contact_title"] or record.get("public_contact_title", "")
    keep_email = existing["corporate_email"] or email
    keep_phone = existing["corporate_phone"] or record.get("corporate_phone", "")
    keep_erp = existing["detected_erp_stack"] or record.get("detected_erp_stack", "")
    if record.get("detected_erp_stack") and record["detected_erp_stack"] not in keep_erp:
        keep_erp = ", ".join(filter(None, [keep_erp, record["detected_erp_stack"]]))

    conn.execute(
        """UPDATE prospects SET
            city = COALESCE(NULLIF(?, ''), city),
            nace_sector = COALESCE(NULLIF(?, ''), nace_sector),
            employees_band = COALESCE(NULLIF(?, ''), employees_band),
            detected_erp_stack = ?,
            friction_signals_json = ?,
            public_contact_name = ?,
            public_contact_title = ?,
            corporate_email = ?,
            corporate_phone = ?,
            outreach_hook = COALESCE(NULLIF(?, ''), outreach_hook),
            prequal_score = MAX(prequal_score, ?),
            criteria_raw_json = ?,
            criteria_points_json = ?,
            last_job_id = ?,
            updated_at = ?
           WHERE id = ?""",
        (
            record.get("city", ""), record.get("nace_sector", ""), record.get("employees_band", ""),
            keep_erp, json.dumps(merged_signals, ensure_ascii=False),
            keep_contact_name, keep_contact_title, keep_email, keep_phone,
            record.get("outreach_hook", ""), float(record.get("prequal_score", 0.0)),
            raw_json, pts_json, job_id, now_iso, existing["id"],
        ),
    )
    conn.commit()
    return False, existing["id"]


def rollback_job(conn: sqlite3.Connection, job_id: str) -> int:
    """Atomically remove all prospects created by a specific bad scrape job."""
    cur = conn.execute("DELETE FROM prospects WHERE created_job_id = ?", (job_id,))
    conn.execute("UPDATE scrape_jobs SET status = 'ROLLED_BACK' WHERE job_id = ?", (job_id,))
    conn.commit()
    return cur.rowcount


def purge_expired_gdpr(conn: sqlite3.Connection, now_iso: str | None = None) -> int:
    """GDPR storage-limitation enforcement: delete unengaged prospects past retention TTL."""
    cutoff = now_iso or utc_now_iso()
    cur = conn.execute(
        "DELETE FROM prospects WHERE crm_stage = 'NEW' AND gdpr_retention_expires_at <= ?",
        (cutoff,),
    )
    conn.commit()
    return cur.rowcount


def _parse_int_employees(band: str | int | None) -> int | None:
    if band is None:
        return None
    if isinstance(band, int):
        return band
    import re as _re
    m = _re.search(r"\d+", str(band))
    return int(m.group(0)) if m else None


def record_snapshot_and_detect_changes(conn: sqlite3.Connection, prospect_id: int) -> list[dict[str, Any]]:
    """SQLite Change Radar: snapshot current prospect state and emit noise-free trigger alerts
    (NEW_TECH_ADDED, HEADCOUNT_GROWTH >=10% with baseline >=10, LEADERSHIP_CHANGE, SCORE_JUMP >=5)."""
    row = conn.execute("SELECT * FROM prospects WHERE id = ?", (prospect_id,)).fetchone()
    if not row:
        return []
    cur_emp = _parse_int_employees(row["employees_band"])
    cur_stack = {x.strip() for x in (row["detected_erp_stack"] or "").split(",") if x.strip()}
    cur_lead = (row["public_contact_name"] or "").strip()
    cur_score = float(row["prequal_score"] or 0.0)
    now_iso = utc_now_iso()

    prev = conn.execute(
        "SELECT * FROM prospect_snapshots WHERE prospect_id = ? ORDER BY id DESC LIMIT 1",
        (prospect_id,),
    ).fetchone()

    alerts: list[dict[str, Any]] = []
    if prev:
        prev_stack = {x.strip() for x in (prev["detected_erp_stack"] or "").split(",") if x.strip()}
        added_tech = sorted(cur_stack - prev_stack)
        if added_tech:
            alerts.append({"alert_type": "NEW_TECH_ADDED", "details": f"New stack detected: {', '.join(added_tech)}"})

        prev_emp = prev["employees_count"]
        if prev_emp is not None and cur_emp is not None and prev_emp >= 10:
            pct = ((cur_emp - prev_emp) / prev_emp) * 100.0
            if pct >= 10.0:
                alerts.append({"alert_type": "HEADCOUNT_GROWTH", "details": f"Headcount grew {prev_emp} -> {cur_emp} (+{pct:.1f}%)"})

        prev_lead = (prev["public_contact_name"] or "").strip()
        if cur_lead and prev_lead and cur_lead.lower() != prev_lead.lower():
            alerts.append({"alert_type": "LEADERSHIP_CHANGE", "details": f"Leadership changed: {prev_lead} -> {cur_lead}"})

        prev_score = float(prev["prequal_score"] or 0.0)
        if (cur_score - prev_score) >= 5.0:
            alerts.append({"alert_type": "SCORE_JUMP", "details": f"VR-007 score jumped {prev_score:.1f} -> {cur_score:.1f}"})

    conn.execute(
        """INSERT INTO prospect_snapshots
           (prospect_id, employees_count, detected_erp_stack, public_contact_name, prequal_score, captured_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (prospect_id, cur_emp, ", ".join(sorted(cur_stack)), cur_lead, cur_score, now_iso),
    )
    for al in alerts:
        conn.execute(
            """INSERT INTO change_alerts (prospect_id, company_name, alert_type, details, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (prospect_id, row["company_name"], al["alert_type"], al["details"], now_iso),
        )
    conn.commit()
    return alerts
