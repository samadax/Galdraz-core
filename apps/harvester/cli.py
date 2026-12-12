# -*- coding: utf-8 -*-
"""CLI for Galdraz Open-Source Lead Harvester & VR-007 Pre-Qualification Engine."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from .db import (
    DEFAULT_DB_PATH,
    add_suppression_and_erase,
    connect_db,
    finish_job,
    purge_expired_gdpr,
    rollback_job,
    start_job,
    upsert_prospect,
)
from .prequalifier import build_stage0_handoff_json
from .sources import fetch_public_footprint, harvest_sweden_platsbanken, lookup_denmark_cvr


def cmd_harvest_se(args: argparse.Namespace) -> int:
    conn = connect_db(args.db)
    job_id = start_job(conn, "platsbanken_se", {"query": args.query, "limit": args.limit}, max_cost_eur=0.0)
    try:
        records = harvest_sweden_platsbanken(query=args.query, limit=args.limit)
        inserted = 0
        for rec in records:
            was_ins, _ = upsert_prospect(conn, rec, job_id=job_id)
            if was_ins:
                inserted += 1
        finish_job(conn, job_id, "COMPLETED", len(records), inserted)
        print(f"[{job_id}] Sweden Platsbanken harvest DONE: {len(records)} found, {inserted} new prospects inserted.")
        for rec in sorted(records, key=lambda r: -r["prequal_score"])[:10]:
            print(f"  - {rec['prequal_score']:4.1f}/100 [PENDING_VERIFICATION] | {rec['company_name']} ({rec['city']}) | ERP: {rec['detected_erp_stack'] or '—'} | Signals: {', '.join(rec['friction_signals']) or '—'}")
        return 0
    except Exception as exc:
        finish_job(conn, job_id, "FAILED", 0, 0, error_log=str(exc))
        raise


def cmd_lookup_dk(args: argparse.Namespace) -> int:
    conn = connect_db(args.db)
    job_id = start_job(conn, "cvr_dk", {"search": args.search}, max_cost_eur=0.0)
    try:
        rec = lookup_denmark_cvr(args.search)
        if not rec:
            finish_job(conn, job_id, "COMPLETED", 0, 0)
            print(f"[{job_id}] No Danish CVR record found for '{args.search}'.")
            return 0
        was_ins, _ = upsert_prospect(conn, rec, job_id=job_id)
        finish_job(conn, job_id, "COMPLETED", 1, 1 if was_ins else 0)
        print(f"[{job_id}] Denmark CVR: {rec['company_name']} ({rec['reg_number']}, {rec['city']}, {rec['employees_band']} emp) -> {rec['prequal_score']}/100 [PENDING_VERIFICATION]")
        return 0
    except Exception as exc:
        finish_job(conn, job_id, "FAILED", 0, 0, error_log=str(exc))
        raise


def cmd_enrich_web(args: argparse.Namespace) -> int:
    conn = connect_db(args.db)
    rows = conn.execute(
        "SELECT id, company_name, domain, detected_erp_stack, corporate_email FROM prospects WHERE domain IS NOT NULL AND domain != '' ORDER BY prequal_score DESC LIMIT ?",
        (args.limit,),
    ).fetchall()
    updated = 0
    for r in rows:
        fp = fetch_public_footprint(r["domain"])
        if fp["pages_fetched"] == 0:
            continue
        new_email = r["corporate_email"] or (fp["corporate_emails"][0] if fp["corporate_emails"] else "")
        erps = list(dict.fromkeys([e.strip() for e in (r["detected_erp_stack"] or "").split(",") if e.strip()] + fp["detected_erps"]))
        conn.execute(
            "UPDATE prospects SET corporate_email = ?, detected_erp_stack = ? WHERE id = ?",
            (new_email, ", ".join(erps), r["id"]),
        )
        updated += 1
        print(f"  Enriched {r['company_name']} ({r['domain']}): email={new_email or '—'} | ERP={', '.join(erps) or '—'}")
    conn.commit()
    print(f"Public website footprint scan complete: {updated}/{len(rows)} updated.")
    return 0


def cmd_export_stage0(args: argparse.Namespace) -> int:
    conn = connect_db(args.db)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = conn.execute(
        "SELECT * FROM prospects WHERE prequal_score >= ? ORDER BY prequal_score DESC LIMIT ?",
        (args.min_score, args.limit),
    ).fetchall()

    csv_path = out_dir / "galdraz_harvester_outreach.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["id", "reg_number", "company_name", "country", "city", "prequal_score", "vr007_status", "detected_erp_stack", "corporate_email", "outreach_hook", "gdpr_source_url"])
        for r in rows:
            d = dict(r)
            w.writerow([d["id"], d["reg_number"], d["company_name"], d["country"], d["city"], d["prequal_score"], d["vr007_status"], d["detected_erp_stack"], d["corporate_email"], d["outreach_hook"], d["gdpr_source_url"]])
            payload = build_stage0_handoff_json(d)
            slug = "".join(ch if ch.isalnum() else "_" for ch in d["company_name"].lower()).strip("_")[:40]
            (out_dir / f"stage0_handoff_{d['id']}_{slug}.json").write_text(
                json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
            )

    print(f"Exported {len(rows)} Stage 0 VR-007 JSON handoffs + outreach CSV to {out_dir}")
    return 0


def cmd_rollback(args: argparse.Namespace) -> int:
    conn = connect_db(args.db)
    deleted = rollback_job(conn, args.job_id)
    print(f"Rolled back job {args.job_id}: {deleted} prospects removed.")
    return 0


def cmd_suppress(args: argparse.Namespace) -> int:
    conn = connect_db(args.db)
    deleted = add_suppression_and_erase(conn, args.identifier, reason=args.reason)
    print(f"GDPR Art. 17 suppression recorded (SHA-256 hash stored); {deleted} matching prospect record(s) erased.")
    return 0


def cmd_purge_gdpr(args: argparse.Namespace) -> int:
    conn = connect_db(args.db)
    deleted = purge_expired_gdpr(conn)
    print(f"GDPR TTL purge complete: {deleted} expired unengaged prospect(s) deleted.")
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    conn = connect_db(args.db)
    total = conn.execute("SELECT COUNT(*) FROM prospects").fetchone()[0]
    supp = conn.execute("SELECT COUNT(*) FROM suppression_list").fetchone()[0]
    jobs = conn.execute("SELECT job_id, source, status, records_found, records_inserted, started_at FROM scrape_jobs ORDER BY started_at DESC LIMIT 5").fetchall()
    print(f"Galdraz Harvester DB ({args.db}): {total} prospects | {supp} hashed suppressions")
    for j in jobs:
        print(f"  - {j['job_id']} | {j['source']} | {j['status']} | found={j['records_found']} inserted={j['records_inserted']} ({j['started_at']})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="galdraz-harvester", description="Galdraz Open-Source Lead Harvester & VR-007 Pre-Qualifier")
    p.add_argument("--db", default=str(DEFAULT_DB_PATH), help="SQLite WAL database path")
    sub = p.add_subparsers(dest="cmd", required=True)

    s1 = sub.add_parser("harvest-se", help="Harvest Swedish operational-friction signals from official Platsbanken JobTech API (free)")
    s1.add_argument("--query", default="orderkoordinator Fortnox Monitor", help="Search query")
    s1.add_argument("--limit", type=int, default=20, help="Max job postings to inspect")
    s1.set_defaults(func=cmd_harvest_se)

    s2 = sub.add_parser("lookup-dk", help="Lookup Danish company in free public CVR API")
    s2.add_argument("search", help="Danish company name or 8-digit CVR")
    s2.set_defaults(func=cmd_lookup_dk)

    s3 = sub.add_parser("enrich-web", help="Scan public corporate websites for ERP stack & corporate emails")
    s3.add_argument("--limit", type=int, default=15)
    s3.set_defaults(func=cmd_enrich_web)

    s4 = sub.add_parser("export-stage0", help="Export VR-007 Stage 0 JSON handoffs + outreach CSV")
    s4.add_argument("--min-score", type=float, default=20.0)
    s4.add_argument("--limit", type=int, default=25)
    s4.add_argument("--out-dir", default=str(Path(__file__).resolve().parent.parent.parent / "data" / "stage0_exports"))
    s4.set_defaults(func=cmd_export_stage0)

    s5 = sub.add_parser("rollback-job", help="Atomically rollback all prospects created by a scrape job")
    s5.add_argument("job_id")
    s5.set_defaults(func=cmd_rollback)

    s6 = sub.add_parser("suppress", help="GDPR Art. 17: store SHA-256 hash & erase matching prospect PII")
    s6.add_argument("identifier", help="Email or domain to suppress")
    s6.add_argument("--reason", default="OPT_OUT")
    s6.set_defaults(func=cmd_suppress)

    s7 = sub.add_parser("purge-gdpr", help="Delete unengaged prospects past their 12-month GDPR TTL")
    s7.set_defaults(func=cmd_purge_gdpr)

    s8 = sub.add_parser("stats", help="Show pipeline counts and recent scrape jobs")
    s8.set_defaults(func=cmd_stats)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))
