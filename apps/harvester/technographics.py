# -*- coding: utf-8 -*-
"""
Galdraz Harvester v2 — Open-Source SOTA Signal & Waterfall Enrichment Engine (€0/mo).

Replicates Clay / BuiltWith / ZoomInfo core technographic & registry intelligence using:
  1. Passive DNS TXT/MX fingerprinting (`dnspython`) — 0 scraping, 0 CAPTCHAs, ground-truth stack.
  2. Polite `selectolax` HTML parser with `robots.txt` enforcement, 429/503 backoff & CAPTCHA hard stop.
  3. Free, keyless official European public registries:
     - Norway: Brønnøysundregistrene (`data.brreg.no/enhetsregisteret/api/enheter`)
     - Finland: PRH Open Data (`avoindata.prh.fi/opendata-ytj-api/v3/companies`)
     - France: INSEE/DINUM SIRENE (`recherche-entreprises.api.gouv.fr/search`)
     - Global/EU: GLEIF LEI (`api.gleif.org/v1/lei-records`)
  4. Auto-APQC Archetype Classifier (`DIST`, `MFG`, `FLD`, `SAAS`, `LOG`, `PRO`).
  5. Versioned `harvester_handshake_v1` JSON contract for seamless GOFE Python & Triage v3 ingest.
  6. Multi-sheet `openpyxl` Excel export (Qualified Queue + <20.0 Review Queue + Suppressed Log).
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import dns.resolver
import httpx
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from selectolax.lexbor import LexborHTMLParser as HTMLParser

from .prequalifier import detect_erp_stack, prequalify_prospect
from .sources import EMAIL_RE, PHONE_RE, USER_AGENT, extract_domain, filter_corporate_emails

# ---------------------------------------------------------------------------
# 1. Passive DNS TXT / MX Technographic Signatures (100% Ground Truth, €0)
# ---------------------------------------------------------------------------
DNS_SIGNATURES: list[tuple[str, re.Pattern[str]]] = [
    ("Microsoft 365", re.compile(r"protection\.outlook\.com|spf\.protection\.outlook\.com|MS=ms\d+", re.I)),
    ("Google Workspace", re.compile(r"aspmx\.l\.google\.com|google\.com|_spf\.google\.com|google-site-verification", re.I)),
    ("HubSpot", re.compile(r"hubspot|hs-domain-verification|spf\.hubspotemail", re.I)),
    ("Salesforce", re.compile(r"salesforce\.com|_spf\.salesforce|pardot", re.I)),
    ("Zendesk", re.compile(r"zendesk\.com|mail\.zendesk", re.I)),
    ("Freshdesk", re.compile(r"freshdesk\.com|freshworks", re.I)),
    ("Intercom", re.compile(r"intercom\.io|intercom-mail", re.I)),
    ("Stripe", re.compile(r"stripe-verification|stripe\.com", re.I)),
    ("Shopify", re.compile(r"shopify\.com|shops\.myshopify", re.I)),
    ("Atlassian/Jira", re.compile(r"atlassian-domain-verification|atlassian\.net", re.I)),
    ("Pipedrive", re.compile(r"pipedrive", re.I)),
    ("Mailchimp", re.compile(r"mcsv\.net|mandrillapp|mailchimp", re.I)),
    ("SendGrid", re.compile(r"sendgrid\.net", re.I)),
    ("Klaviyo", re.compile(r"klaviyo", re.I)),
    ("AWS SES", re.compile(r"amazonses\.com", re.I)),
    ("Fortnox", re.compile(r"fortnox\.se", re.I)),
    ("Visma", re.compile(r"visma\.(com|net|se|no)", re.I)),
]

CAPTCHA_PATTERNS = re.compile(
    r"cf-turnstile|g-recaptcha|h-captcha|verify you are human|challenge-platform|bot detection",
    re.I,
)

# ---------------------------------------------------------------------------
# 2. Archetype-Targeted Sweden Platsbanken Presets
# ---------------------------------------------------------------------------
SWEDEN_ARCHETYPE_PRESETS: dict[str, str] = {
    "DIST": "orderkoordinator lager Fortnox Monitor",
    "MFG": "produktionsplanerare Monitor G5 affärssystem",
    "FLD": "servicekoordinator tekniker fältservice",
    "SAAS": "customer success onboarding HubSpot RevOps",
    "LOG": "transportledare speditör logistikkoordinator",
    "PRO": "projektkoordinator konsultchef resursplanering",
}


def fingerprint_domain_dns(domain: str, timeout: float = 3.0) -> list[str]:
    """Passively query DNS MX & TXT records to fingerprint real SaaS/ERP/mail infrastructure."""
    dom = extract_domain(domain)
    if not dom:
        return []
    resolver = dns.resolver.Resolver()
    resolver.lifetime = timeout
    resolver.timeout = timeout
    raw_records: list[str] = []
    for rtype in ("MX", "TXT"):
        try:
            answers = resolver.resolve(dom, rtype)
            for rdata in answers:
                raw_records.append(str(rdata))
        except Exception:
            continue
    blob = "\n".join(raw_records)
    if not blob:
        return []
    found = [name for name, pat in DNS_SIGNATURES if pat.search(blob)]
    return sorted(set(found))


def classify_apqc_archetype(
    nace_sector: str = "",
    text_blob: str = "",
    erp_stack: list[str] | None = None,
) -> str:
    """Deterministically classify a prospect into one of Galdraz's 6 APQC archetypes
    (DIST, MFG, FLD, SAAS, LOG, PRO) for seamless Triage v3 / GOFE routing."""
    nace = (nace_sector or "").strip()
    low = f"{nace} {text_blob or ''} {' '.join(erp_stack or [])}".lower()

    # Check NACE 2-digit prefixes first (standard EU NACE Rev. 2)
    m = re.match(r"^(\d{2})", nace)
    if m:
        code2 = int(m.group(1))
        if 10 <= code2 <= 33:
            return "MFG"
        if code2 == 46:
            return "DIST"
        if 49 <= code2 <= 53:
            return "LOG"
        if code2 in (43, 33, 81):
            return "FLD"
        if code2 in (62, 63):
            return "SAAS"
        if 69 <= code2 <= 74:
            return "PRO"

    # Keyword / stack fallback
    if any(k in low for k in ("saas", "software", "mjukvara", "cloud", "hubspot", "stripe", "intercom", "jira")):
        return "SAAS"
    if any(k in low for k in ("transport", "freight", "spedit", "3pl", "logistics", "logistik", "åkeri")):
        return "LOG"
    if any(k in low for k in ("manufacturing", "tillverkning", "produktion", "factory", "assembly", "monitor g5")):
        return "MFG"
    if any(k in low for k in ("installation", "fältservice", "field service", "technician", "elinstallation", "vvs")):
        return "FLD"
    if any(k in low for k in ("agency", "consult", "konsult", "byrå", "advisory", "professional services")):
        return "PRO"
    return "DIST"


def _robots_allows(base_url: str, user_agent: str = USER_AGENT) -> bool:
    try:
        rp = RobotFileParser()
        rp.set_url(base_url.rstrip("/") + "/robots.txt")
        rp.read()
        return rp.can_fetch(user_agent, base_url)
    except Exception:
        return True  # If robots.txt unreachable/404, proceed politely


def scan_corporate_site_polite(domain: str, timeout: float = 10.0) -> dict[str, Any]:
    """Polite waterfall enricher: DNS TXT/MX first -> robots.txt check -> selectolax HTML scan.
    Never bypasses CAPTCHAs; backs off on 429/503."""
    dom = extract_domain(domain)
    if not dom:
        return {"domain": "", "dns_stack": [], "erp_stack": [], "emails": [], "phones": [], "blocked_reason": "empty_domain"}

    dns_stack = fingerprint_domain_dns(dom)
    base = f"https://{dom}"
    if not _robots_allows(base):
        return {
            "domain": dom,
            "dns_stack": dns_stack,
            "erp_stack": dns_stack,
            "emails": [],
            "phones": [],
            "blocked_reason": "robots_txt_disallow",
        }

    emails_raw: list[str] = []
    phones_raw: list[str] = []
    text_chunks: list[str] = []
    blocked_reason = ""

    with httpx.Client(timeout=timeout, headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
        for path in ("", "/contact", "/kontakt", "/about", "/om-oss"):
            url = base + path
            resp = None
            for attempt in range(2):
                try:
                    resp = client.get(url)
                    if resp.status_code in (429, 503):
                        time.sleep(1.5 * (attempt + 1))
                        continue
                    break
                except httpx.HTTPError:
                    break
            if not resp or resp.status_code != 200:
                continue
            html = resp.text[:250_000]
            if CAPTCHA_PATTERNS.search(html):
                blocked_reason = "captcha_circuit_breaker"
                break
            tree = HTMLParser(html)
            for tag in tree.css("script, style, noscript"):
                tag.decompose()
            clean_text = tree.body.text(separator=" ", strip=True) if tree.body else ""
            text_chunks.append(clean_text[:50_000])
            emails_raw.extend(EMAIL_RE.findall(html))
            phones_raw.extend(PHONE_RE.findall(clean_text))

    combined = "\n".join(text_chunks)
    html_erps = detect_erp_stack(combined)
    merged_stack = sorted(set(dns_stack + html_erps))
    emails = filter_corporate_emails(emails_raw, preferred_domain=dom)
    phones = list(dict.fromkeys(p.strip() for p in phones_raw if 7 <= len(re.sub(r"\D", "", p)) <= 15))[:5]
    return {
        "domain": dom,
        "dns_stack": dns_stack,
        "erp_stack": merged_stack,
        "emails": emails,
        "phones": phones,
        "blocked_reason": blocked_reason,
    }


# ---------------------------------------------------------------------------
# 3. Free, Keyless Official European Public Registry Adapters (€0/mo)
# ---------------------------------------------------------------------------
def _make_provenance(source_url: str, status_code: int, raw_body: bytes, adapter: str) -> dict[str, Any]:
    return {
        "adapter": adapter,
        "source_url": source_url,
        "http_status": status_code,
        "captured_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "response_sha256": hashlib.sha256(raw_body).hexdigest(),
        "gdpr_lawful_basis": "Art. 6(1)(f) Legitimate Interest — Public Official B2B Registry",
    }


def harvest_norway_brreg(
    nace_prefix: str = "46",
    min_employees: int = 15,
    max_employees: int = 250,
    limit: int = 20,
    timeout: float = 15.0,
) -> list[dict[str, Any]]:
    """Query Norway's official free Brønnøysundregistrene API (zero API key required).
    Returns pre-qualified VR-007 prospects with exact Norwegian org_nr, employee count, NACE & website."""
    url = "https://data.brreg.no/enhetsregisteret/api/enheter"
    params = {
        "naeringskode": nace_prefix,
        "fraAntallAnsatte": min_employees,
        "tilAntallAnsatte": max_employees,
        "size": min(max(limit, 1), 50),
    }
    with httpx.Client(timeout=timeout, headers={"User-Agent": USER_AGENT}) as client:
        r = client.get(url, params=params)
        r.raise_for_status()
        prov = _make_provenance(str(r.url), r.status_code, r.content, "brreg_no_v1")
        data = r.json()

    enheter = (data.get("_embedded") or {}).get("enheter") or []
    results: list[dict[str, Any]] = []
    for e in enheter:
        if e.get("konkurs") or e.get("underAvvikling"):
            continue
        org_nr = str(e.get("organisasjonsnummer") or "").strip()
        name = (e.get("navn") or "").strip()
        if not name:
            continue
        emp = e.get("antallAnsatte")
        nk = e.get("naeringskode1") or {}
        nace_str = f"{nk.get('kode', '')} {nk.get('beskrivelse', '')}".strip()
        addr = e.get("forretningsadresse") or {}
        city = (addr.get("poststed") or "").title()
        domain = extract_domain(e.get("hjemmeside") or "")
        archetype = classify_apqc_archetype(nace_str, name)

        scored = prequalify_prospect(
            company_name=name,
            country="NO",
            city=city,
            employees=int(emp) if emp is not None else None,
            nace_sector=nace_str,
            source_text=f"{name} {nace_str}",
        )
        scored.update({
            "company_name": name,
            "country": "NO",
            "city": city,
            "nace_sector": nace_str,
            "employees_band": f"{emp}" if emp is not None else "",
            "reg_number": f"NO-{org_nr}" if org_nr else "",
            "domain": domain,
            "gdpr_source_url": f"https://data.brreg.no/enhetsregisteret/api/enheter/{org_nr}",
            "archetype": archetype,
            "evidence_provenance": prov,
            "idempotency_key": f"harvester:NO:brreg:{org_nr or hashlib.md5(name.encode()).hexdigest()[:8]}",
        })
        results.append(scored)
    return results


def harvest_finland_prh(
    name_query: str = "Logistics",
    limit: int = 15,
    timeout: float = 15.0,
) -> list[dict[str, Any]]:
    """Query Finland's official free PRH Open Data YTJ API (zero API key required)."""
    url = "https://avoindata.prh.fi/opendata-ytj-api/v3/companies"
    params = {"name": name_query, "page": 1}
    with httpx.Client(timeout=timeout, headers={"User-Agent": USER_AGENT}) as client:
        r = client.get(url, params=params)
        r.raise_for_status()
        prov = _make_provenance(str(r.url), r.status_code, r.content, "prh_fi_v3")
        data = r.json()

    companies = (data.get("companies") or [])[:limit]
    results: list[dict[str, Any]] = []
    for c in companies:
        bid = ((c.get("businessId") or {}).get("value") or "").strip()
        names = c.get("names") or []
        name = (names[0].get("name") if names else "") or ""
        if not name:
            continue
        ml = c.get("mainBusinessLine") or {}
        nace_code = ml.get("type") or ""
        descs = ml.get("descriptions") or []
        nace_desc = next((d.get("description") for d in descs if d.get("languageCode") == "3"), "") or (
            descs[0].get("description") if descs else ""
        )
        nace_str = f"{nace_code} {nace_desc}".strip()
        web = ((c.get("website") or {}).get("url") or "").strip()
        domain = extract_domain(web)
        archetype = classify_apqc_archetype(nace_str, name)

        scored = prequalify_prospect(
            company_name=name,
            country="FI",
            nace_sector=nace_str,
            source_text=f"{name} {nace_str}",
        )
        scored.update({
            "company_name": name,
            "country": "FI",
            "city": "",
            "nace_sector": nace_str,
            "reg_number": f"FI-{bid}" if bid else "",
            "domain": domain,
            "gdpr_source_url": f"https://avoindata.prh.fi/opendata-ytj-api/v3/companies?businessId={bid}",
            "archetype": archetype,
            "evidence_provenance": prov,
            "idempotency_key": f"harvester:FI:prh:{bid or hashlib.md5(name.encode()).hexdigest()[:8]}",
        })
        results.append(scored)
    return results


def harvest_france_sirene(
    query: str = "logistique distribution",
    limit: int = 15,
    timeout: float = 15.0,
) -> list[dict[str, Any]]:
    """Query France's official free DINUM / INSEE SIRENE API (zero API key, ~7 req/s)."""
    url = "https://recherche-entreprises.api.gouv.fr/search"
    params = {"q": query, "per_page": min(max(limit, 1), 25), "etat_administratif": "A"}
    with httpx.Client(timeout=timeout, headers={"User-Agent": USER_AGENT}) as client:
        r = client.get(url, params=params)
        r.raise_for_status()
        prov = _make_provenance(str(r.url), r.status_code, r.content, "sirene_fr_v1")
        data = r.json()

    results: list[dict[str, Any]] = []
    for item in data.get("results") or []:
        siren = str(item.get("siren") or "").strip()
        name = (item.get("nom_complet") or item.get("nom_raison_sociale") or "").strip()
        if not name:
            continue
        naf = (item.get("activite_principale") or "").strip()
        siege = item.get("siege") or {}
        city = (siege.get("libelle_commune") or "").title()
        archetype = classify_apqc_archetype(naf, f"{name} {query}")

        scored = prequalify_prospect(
            company_name=name,
            country="FR",
            city=city,
            nace_sector=naf,
            source_text=f"{name} {naf} {query}",
        )
        scored.update({
            "company_name": name,
            "country": "FR",
            "city": city,
            "nace_sector": naf,
            "reg_number": f"FR-{siren}" if siren else "",
            "gdpr_source_url": f"https://recherche-entreprises.api.gouv.fr/search?q={siren}",
            "archetype": archetype,
            "evidence_provenance": prov,
            "idempotency_key": f"harvester:FR:sirene:{siren or hashlib.md5(name.encode()).hexdigest()[:8]}",
        })
        results.append(scored)
    return results


def lookup_gleif_lei(company_name: str, country: str = "", timeout: float = 12.0) -> list[dict[str, Any]]:
    """Query free global GLEIF LEI API for verified legal entity & headquarters data."""
    url = "https://api.gleif.org/v1/lei-records"
    params: dict[str, Any] = {"filter[entity.legalName]": company_name, "page[size]": 5}
    if country:
        params["filter[entity.legalAddress.country]"] = country.upper()
    with httpx.Client(timeout=timeout, headers={"User-Agent": USER_AGENT}) as client:
        r = client.get(url, params=params)
        r.raise_for_status()
        data = r.json()
    out: list[dict[str, Any]] = []
    for rec in data.get("data") or []:
        attr = rec.get("attributes") or {}
        ent = attr.get("entity") or {}
        addr = ent.get("legalAddress") or {}
        out.append({
            "lei": rec.get("id", ""),
            "legal_name": (ent.get("legalName") or {}).get("name", ""),
            "country": addr.get("country", ""),
            "city": addr.get("city", ""),
            "status": ent.get("status", ""),
        })
    return out


# ---------------------------------------------------------------------------
# 4. Versioned GOFE / Triage Feeder Contract (`harvester_handshake_v1`)
# ---------------------------------------------------------------------------
def build_harvester_handshake_v1(prospect_rows: list[dict[str, Any]], run_id: str = "manual") -> dict[str, Any]:
    """Build versioned, idempotent feeder JSON for seamless ingestion into Pablo's GOFE Python v0.1.33
    and Samuel's Triage v3 — zero duplicates, full evidence provenance, strict VR-007 compliance."""
    items: list[dict[str, Any]] = []
    for row in prospect_rows:
        country = (row.get("country") or "EU").upper()
        reg = (row.get("reg_number") or "").strip()
        dom = (row.get("domain") or "").strip()
        key_part = reg or dom or str(row.get("id", "0"))
        idem_key = f"harvester:{country}:registry:{key_part}:{run_id}"
        nace = row.get("nace_sector") or ""
        erp = row.get("detected_erp_stack") or ""
        archetype = row.get("archetype") or classify_apqc_archetype(nace, f"{row.get('company_name', '')} {erp}")
        items.append({
            "idempotency_key": idem_key,
            "source_prospect_id": row.get("id"),
            "company": {
                "legal_name": row.get("company_name", ""),
                "reg_number": reg,
                "country": country,
                "city": row.get("city", ""),
                "domain": dom,
                "nace_sector": nace,
                "employees_band": row.get("employees_band", ""),
                "recommended_apqc_archetype": archetype,
            },
            "signals": {
                "detected_erp_and_dns_stack": [x.strip() for x in erp.split(",") if x.strip()],
                "friction_signals": json.loads(row.get("friction_signals_json") or "[]"),
                "outreach_hook": row.get("outreach_hook", ""),
            },
            "vr007_prequalification": {
                "automated_score": float(row.get("prequal_score") or 0.0),
                "max_automated_ceiling": 59.0,
                "status": row.get("vr007_status") or "PENDING_VERIFICATION",
                "hard_stops": json.loads(row.get("hard_stops_json") or "{}"),
            },
            "corporate_contact": {
                "email": row.get("corporate_email", ""),
                "phone": row.get("corporate_phone", ""),
                "contact_name": row.get("public_contact_name", ""),
                "contact_title": row.get("public_contact_title", ""),
            },
            "evidence_provenance": {
                "source_url": row.get("gdpr_source_url", ""),
                "captured_utc": row.get("gdpr_captured_at", ""),
                "retention_expires_utc": row.get("gdpr_retention_expires_at", ""),
                "gdpr_lawful_basis": "Art. 6(1)(f) Legitimate Interest — Public B2B Registry",
            },
        })

    return {
        "schema_version": "harvester_handshake_v1",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "producer": "galdraz-harvester-v2",
        "target_consumers": ["GOFE-Python-v0.1.33+", "Galdraz-Triage-v3"],
        "record_count": len(items),
        "prospects": items,
    }


# ---------------------------------------------------------------------------
# 5. Multi-Sheet Excel Export (`openpyxl`) — Zero Silent Discards!
# ---------------------------------------------------------------------------
def build_harvester_excel_bytes(
    prospect_rows: list[dict[str, Any]],
    suppressions: list[dict[str, Any]],
    min_score: float = 20.0,
) -> bytes:
    """Export 3 clean sheets:
      1) Outreach Queue (>= min_score)
      2) Low-Signal Review Queue (< min_score — zero silent discards!)
      3) GDPR Art. 17 Suppression Audit Log (hashed only, zero PII)
    """
    wb = Workbook()
    hdr_fill = PatternFill("solid", fgColor="0F172A")
    hdr_font = Font(color="FFFFFF", bold=True)

    headers = [
        "ID", "Company", "Country", "City", "Reg Number", "Archetype", "NACE",
        "Employees", "VR-007 Score (/59)", "Status", "ERP & DNS Stack",
        "Corporate Email", "Phone", "Domain", "Outreach Hook", "Source URL",
    ]

    def _fill_sheet(ws: Any, rows: list[dict[str, Any]]) -> None:
        ws.append(headers)
        for col_idx in range(1, len(headers) + 1):
            c = ws.cell(row=1, column=col_idx)
            c.fill = hdr_fill
            c.font = hdr_font
        for r in rows:
            nace = r.get("nace_sector") or ""
            erp = r.get("detected_erp_stack") or ""
            arch_code = r.get("archetype") or classify_apqc_archetype(nace, f"{r.get('company_name', '')} {erp}")
            ws.append([
                r.get("id"), r.get("company_name"), r.get("country"), r.get("city"),
                r.get("reg_number"), arch_code, nace, r.get("employees_band"),
                r.get("prequal_score"), r.get("vr007_status"), erp,
                r.get("corporate_email"), r.get("corporate_phone"), r.get("domain"),
                r.get("outreach_hook"), r.get("gdpr_source_url"),
            ])

    ws_main = wb.active
    ws_main.title = f"Outreach Queue (>={int(min_score)})"
    qualified = [r for r in prospect_rows if float(r.get("prequal_score") or 0) >= min_score]
    low_signal = [r for r in prospect_rows if float(r.get("prequal_score") or 0) < min_score]
    _fill_sheet(ws_main, qualified)

    ws_low = wb.create_sheet(title=f"Review Queue (<{int(min_score)})")
    _fill_sheet(ws_low, low_signal)

    ws_sup = wb.create_sheet(title="GDPR Art17 Suppressions")
    ws_sup.append(["SHA-256 Hash Key", "Reason", "Added UTC"])
    for col_idx in range(1, 4):
        c = ws_sup.cell(row=1, column=col_idx)
        c.fill = hdr_fill
        c.font = hdr_font
    for s in suppressions:
        ws_sup.append([s.get("hash_key"), s.get("reason"), s.get("added_at")])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
