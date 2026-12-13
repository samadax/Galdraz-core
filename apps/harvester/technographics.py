# -*- coding: utf-8 -*-
"""
Galdraz Harvester v2.1 — Open-Source SOTA Signal Engine & Native GOFE-Python Feeder (€0/mo).

Upgrades in v2.1 (verified against Pablo's actual GOFE-Python domain.py, views.py, catalog.json):
  1. Native GOFE-Python Dispatch Bundle (`build_gofe_python_dispatch_bundle`):
     - Exact `saveCustomer` + `saveOpportunity` payloads (7 positional `scores[]`, 5 positional `gates[]`)
     - Enforces <= 40,000 bytes per Record (domain.py) and <= 50,000 bytes per HTTP chunk (views.py < 100KB)
     - Explicit `sandbox_fictional` safety toggle so real PII never enters fictional rehearsal DBs.
  2. Auto-Passive DNS TXT/MX fingerprinting (`dnspython`) during NO/FI/FR registry harvests (~50ms/domain).
  3. Free keyless Spain (`ES`) official entity adapter via GLEIF LEI (`api.gleif.org/v1/lei-records`).
  4. Unified `_get_with_backoff` HTTP client respecting `Retry-After` & 429/503 across all registries.
  5. Strict `C14` type normalization (`list[str]` or comma-separated `str`) + `blocked_reason` propagation.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import time
from datetime import datetime, timezone
from typing import Any
from urllib.robotparser import RobotFileParser

import dns.resolver
import httpx
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from selectolax.lexbor import LexborHTMLParser as HTMLParser

from .prequalifier import HARD_STOP_IDS, detect_erp_stack, prequalify_prospect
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

SWEDEN_ARCHETYPE_PRESETS: dict[str, str] = {
    "DIST": "orderkoordinator lager Fortnox Monitor",
    "MFG": "produktionsplanerare Monitor G5 affärssystem",
    "FLD": "servicekoordinator tekniker fältservice",
    "SAAS": "customer success onboarding HubSpot RevOps",
    "LOG": "transportledare speditör logistikkoordinator",
    "PRO": "projektkoordinator konsultchef resursplanering",
}

# Exact positional order from Pablo's GOFE-Python/gofe/catalog.json
GOFE_PYTHON_CRITERIA_KEYS: tuple[str, ...] = (
    "problem_severity",
    "material_impact",
    "urgency",
    "sponsor_authority",
    "budget_signal",
    "data_access_fit",
    "technical_fit",
)

GOFE_PYTHON_RECORD_MAX_BYTES = 40_000
GOFE_PYTHON_CHUNK_MAX_BYTES = 50_000  # Safely under GOFE-Python views.py 100,000-byte HTTP 413 cap


def normalize_stack_list(raw: Any) -> list[str]:
    """C14 type guard: accept list[str], comma-separated str, or None cleanly."""
    if not raw:
        return []
    if isinstance(raw, list):
        return sorted({str(x).strip() for x in raw if str(x).strip()})
    return sorted({x.strip() for x in str(raw).split(",") if x.strip()})


def _get_with_backoff(
    client: httpx.Client,
    url: str,
    params: dict[str, Any] | None = None,
    max_attempts: int = 3,
) -> httpx.Response:
    """Polite HTTP GET honoring Retry-After headers and exponential backoff on 429/503."""
    last_resp: httpx.Response | None = None
    for attempt in range(max_attempts):
        resp = client.get(url, params=params)
        last_resp = resp
        if resp.status_code not in (429, 503):
            return resp
        retry_after = resp.headers.get("Retry-After")
        try:
            wait = min(float(retry_after), 10.0) if retry_after else 1.5 * (attempt + 1)
        except ValueError:
            wait = 1.5 * (attempt + 1)
        time.sleep(wait)
    assert last_resp is not None
    return last_resp


def fingerprint_domain_dns(domain: str, timeout: float = 2.5) -> list[str]:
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
    return sorted({name for name, pat in DNS_SIGNATURES if pat.search(blob)})


def classify_apqc_archetype(
    nace_sector: str = "",
    text_blob: str = "",
    erp_stack: list[str] | str | None = None,
) -> str:
    """Deterministically classify a prospect into one of Galdraz's 6 APQC archetypes
    (DIST, MFG, FLD, SAAS, LOG, PRO) for seamless Triage v3 / GOFE routing."""
    nace = (nace_sector or "").strip()
    stack_list = normalize_stack_list(erp_stack)
    low = f"{nace} {text_blob or ''} {' '.join(stack_list)}".lower()

    m = re.match(r"^(\d{2})", nace)
    if m:
        code2 = int(m.group(1))
        if 10 <= code2 <= 33:
            return "MFG"
        if code2 == 46:
            return "DIST"
        if 49 <= code2 <= 53:
            return "LOG"
        if code2 in (43, 81):
            return "FLD"
        if code2 in (62, 63):
            return "SAAS"
        if 69 <= code2 <= 74:
            return "PRO"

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
        return True


def scan_corporate_site_polite(domain: str, timeout: float = 10.0) -> dict[str, Any]:
    """Polite waterfall enricher: DNS TXT/MX first -> robots.txt check -> selectolax Lexbor scan.
    Never bypasses CAPTCHAs; backs off on 429/503; propagates blocked_reason."""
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
            try:
                resp = _get_with_backoff(client, url, max_attempts=2)
            except httpx.HTTPError:
                continue
            if resp.status_code != 200:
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
# 2. Free, Keyless Official European Public Registry Adapters (€0/mo)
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
    auto_dns: bool = True,
    timeout: float = 15.0,
    city: str = "",
) -> list[dict[str, Any]]:
    """Query Norway's official free Brønnøysundregistrene API + optional auto-DNS fingerprinting."""
    url = "https://data.brreg.no/enhetsregisteret/api/enheter"
    params: dict[str, Any] = {
        "naeringskode": nace_prefix,
        "fraAntallAnsatte": min_employees,
        "tilAntallAnsatte": max_employees,
        "size": min(max(limit, 1), 50),
    }
    if city.strip():
        params["forretningsadresse.poststed"] = city.strip().upper()
    with httpx.Client(timeout=timeout, headers={"User-Agent": USER_AGENT}) as client:
        r = _get_with_backoff(client, url, params=params)
        r.raise_for_status()
        prov = _make_provenance(str(r.url), r.status_code, r.content, "brreg_no_v2")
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
        dns_stack = fingerprint_domain_dns(domain) if (auto_dns and domain) else []
        archetype = classify_apqc_archetype(nace_str, name, dns_stack)

        scored = prequalify_prospect(
            company_name=name,
            country="NO",
            city=city,
            employees=int(emp) if emp is not None else None,
            nace_sector=nace_str,
            source_text=f"{name} {nace_str}",
            detected_erps=dns_stack or None,
        )
        scored.update({
            "company_name": name,
            "country": "NO",
            "city": city,
            "nace_sector": nace_str,
            "employees_band": f"{emp}" if emp is not None else "",
            "reg_number": f"NO-{org_nr}" if org_nr else "",
            "domain": domain,
            "detected_erp_stack": ", ".join(sorted(set(normalize_stack_list(scored.get("detected_erp_stack")) + dns_stack))),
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
    auto_dns: bool = True,
    timeout: float = 15.0,
) -> list[dict[str, Any]]:
    """Query Finland's official free PRH Open Data YTJ API + optional auto-DNS fingerprinting."""
    url = "https://avoindata.prh.fi/opendata-ytj-api/v3/companies"
    params = {"name": name_query, "page": 1}
    with httpx.Client(timeout=timeout, headers={"User-Agent": USER_AGENT}) as client:
        r = _get_with_backoff(client, url, params=params)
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
        dns_stack = fingerprint_domain_dns(domain) if (auto_dns and domain) else []
        archetype = classify_apqc_archetype(nace_str, name, dns_stack)

        scored = prequalify_prospect(
            company_name=name,
            country="FI",
            nace_sector=nace_str,
            source_text=f"{name} {nace_str}",
            detected_erps=dns_stack or None,
        )
        scored.update({
            "company_name": name,
            "country": "FI",
            "city": "",
            "nace_sector": nace_str,
            "reg_number": f"FI-{bid}" if bid else "",
            "domain": domain,
            "detected_erp_stack": ", ".join(sorted(set(normalize_stack_list(scored.get("detected_erp_stack")) + dns_stack))),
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
        r = _get_with_backoff(client, url, params=params)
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


def harvest_spain_gleif(
    query: str = "LOGISTICA",
    city: str = "",
    limit: int = 15,
    timeout: float = 15.0,
) -> list[dict[str, Any]]:
    """Query free official GLEIF LEI API filtered to Spain (ES) legal entities (supports city filter)."""
    url = "https://api.gleif.org/api/v1/lei-records"
    params: dict[str, Any] = {
        "filter[entity.legalAddress.country]": "ES",
        "page[size]": min(max(limit, 1), 30),
    }
    fulltext = " ".join(x for x in (query.strip(), city.strip()) if x).strip()
    if fulltext:
        params["filter[fulltext]"] = fulltext
    with httpx.Client(timeout=timeout, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.api+json"}) as client:
        r = _get_with_backoff(client, url, params=params)
        if r.status_code in (400, 404):
            return []
        r.raise_for_status()
        prov = _make_provenance(str(r.url), r.status_code, r.content, "gleif_es_v1")
        data = r.json()

    results: list[dict[str, Any]] = []
    for rec in data.get("data") or []:
        lei = (rec.get("id") or "").strip()
        attr = rec.get("attributes") or {}
        ent = attr.get("entity") or {}
        if ent.get("status") != "ACTIVE":
            continue
        name = ((ent.get("legalName") or {}).get("name") or "").strip()
        if not name:
            continue
        addr = ent.get("legalAddress") or {}
        city = (addr.get("city") or "").title()
        archetype = classify_apqc_archetype("", f"{name} {query}")

        scored = prequalify_prospect(
            company_name=name,
            country="ES",
            city=city,
            source_text=f"{name} {query}",
        )
        scored.update({
            "company_name": name,
            "country": "ES",
            "city": city,
            "nace_sector": "",
            "reg_number": f"ES-LEI-{lei[:12]}" if lei else "",
            "gdpr_source_url": f"https://api.gleif.org/api/v1/lei-records/{lei}",
            "archetype": archetype,
            "evidence_provenance": prov,
            "idempotency_key": f"harvester:ES:gleif:{lei or hashlib.md5(name.encode()).hexdigest()[:8]}",
        })
        results.append(scored)
    return results


def lookup_gleif_lei(company_name: str, country: str = "", timeout: float = 12.0) -> list[dict[str, Any]]:
    """Query free global GLEIF LEI API for verified legal entity & headquarters data."""
    url = "https://api.gleif.org/api/v1/lei-records"
    params: dict[str, Any] = {"filter[entity.legalName]": company_name, "page[size]": 5}
    if country:
        params["filter[entity.legalAddress.country]"] = country.upper()
    with httpx.Client(timeout=timeout, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.api+json"}) as client:
        r = _get_with_backoff(client, url, params=params)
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
# 3. Native GOFE-Python Dispatch Bundle (Exact domain.py / views.py Contract!)
# ---------------------------------------------------------------------------
def build_gofe_python_dispatch_bundle(
    prospect_rows: list[dict[str, Any]],
    sandbox_fictional: bool = False,
    owner: str = "Samuel",
) -> dict[str, Any]:
    """Emit byte-for-byte compatible `saveCustomer` + `saveOpportunity` payloads for Pablo's
    actual GOFE-Python (Django/PostgreSQL `domain.py` + `catalog.json`):
      - Exact 7-element positional `scores[]` array (0..5 integer values, capped at 59/100)
      - Exact 5-element positional `gates[]` array (`Unverified` until human discovery)
      - Strict <= 40,000-byte Record check & <= 50,000-byte HTTP chunking (under views.py 100KB 413 cap)
      - Explicit `sandbox_fictional` safety flag (False by default so real PII never enters fictional sandbox).
    """
    items: list[dict[str, Any]] = []
    for row in prospect_rows:
        name = (row.get("company_name") or "Unnamed Prospect").strip()[:120]
        country = (row.get("country") or "EU").upper()
        city = (row.get("city") or "").strip()
        location = f"{city}, {country}".strip(", ")[:120]
        reg = (row.get("reg_number") or "").strip()
        dom = (row.get("domain") or "").strip()
        stack_list = normalize_stack_list(row.get("detected_erp_stack"))
        stack_str = ", ".join(stack_list)[:300]
        raw_crit = (
            json.loads(row["criteria_raw_json"])
            if isinstance(row.get("criteria_raw_json"), str) and row.get("criteria_raw_json")
            else (row.get("criteria_raw") or {})
        )
        frictions = (
            json.loads(row["friction_signals_json"])
            if isinstance(row.get("friction_signals_json"), str) and row.get("friction_signals_json")
            else (row.get("friction_signals") or [])
        )
        src_url = (row.get("gdpr_source_url") or "Public B2B Registry")[:300]
        arch_code = row.get("archetype") or classify_apqc_archetype(row.get("nace_sector") or "", name, stack_list)

        save_customer = {
            "action": "saveCustomer",
            "payload": {
                "name": name,
                "contact": (row.get("public_contact_name") or "")[:120],
                "email": (row.get("corporate_email") or "")[:160],
                "phone": (row.get("corporate_phone") or "")[:50],
                "location": location,
                "fictional": bool(sandbox_fictional),
            },
        }

        # Exact 7-item positional scores[] matching GOFE-Python/gofe/catalog.json
        scores_arr: list[dict[str, Any]] = []
        for ckey in GOFE_PYTHON_CRITERIA_KEYS:
            val = raw_crit.get(ckey)
            int_val = int(val) if isinstance(val, (int, float)) and 0 <= int(val) <= 5 else 0
            ev_txt = f"Public signal ({ckey}={int_val}/5; cap VR-007<=59). Source: {src_url}"[:650]
            scores_arr.append({"value": int_val, "evidence": ev_txt})

        # Exact 5-item positional gates[] matching GOFE-Python/gofe/catalog.json
        gates_arr = [
            {
                "state": "Unverified",
                "evidence": f"Pending human discovery ({gid}). Automated scrape cannot self-verify."[:650],
            }
            for gid in HARD_STOP_IDS
        ]

        save_opportunity = {
            "action": "saveOpportunity",
            "payload": {
                "customerId": "<LINK_FROM_SAVE_CUSTOMER_RESPONSE>",
                "intake": {
                    "title": f"{name} — Operational Triage ({arch_code})"[:300],
                    "owner": owner[:300],
                    "sponsor": (row.get("public_contact_title") or "Pending verification")[:300],
                    "budget": "",
                    "systems": stack_str or "Pending DNS/web enrichment",
                    "trigger": (row.get("outreach_hook") or f"Public registry signal ({country})")[:300],
                    "incident": ("; ".join(frictions) or f"Archetype {arch_code} operational pre-qualification")[:1800],
                    "constraints": f"Reg: {reg or 'N/A'} | Domain: {dom or 'N/A'} | GDPR Art.6(1)(f) TTL: {row.get('gdpr_retention_expires_at', '')}"[:300],
                    "nextAction": "Confirm sponsor & schedule 30-min Stage 0 Preliminary Discovery"[:300],
                    "readiness": "Automated VR-007 pre-qualification only (max 59/100); all 5 hard stops Unverified."[:1800],
                    "target": "",
                    "due": "",
                },
                "scores": scores_arr,
                "gates": gates_arr,
            },
        }

        # Enforce GOFE-Python's 40,000-byte single-Record ceiling
        assert len(json.dumps(save_customer, ensure_ascii=False).encode("utf-8")) <= GOFE_PYTHON_RECORD_MAX_BYTES
        assert len(json.dumps(save_opportunity, ensure_ascii=False).encode("utf-8")) <= GOFE_PYTHON_RECORD_MAX_BYTES

        items.append({
            "idempotency_key": f"harvester:{country}:gofe:{reg or dom or row.get('id', 0)}",
            "recommended_apqc_archetype": arch_code,
            "vr007_automated_score": float(row.get("prequal_score") or 0.0),
            "saveCustomer": save_customer,
            "saveOpportunity": save_opportunity,
        })

    # Chunk items into <= 50,000-byte batches (safely under GOFE-Python views.py 100KB HTTP 413 limit)
    chunks: list[list[dict[str, Any]]] = []
    cur_chunk: list[dict[str, Any]] = []
    cur_bytes = 2
    for it in items:
        sz = len(json.dumps(it, ensure_ascii=False).encode("utf-8")) + 2
        if cur_chunk and (cur_bytes + sz) > GOFE_PYTHON_CHUNK_MAX_BYTES:
            chunks.append(cur_chunk)
            cur_chunk = [it]
            cur_bytes = 2 + sz
        else:
            cur_chunk.append(it)
            cur_bytes += sz
    if cur_chunk:
        chunks.append(cur_chunk)

    return {
        "schema_version": "gofe_python_dispatch_bundle_v1",
        "target_runtime": "GOFE-Python (Django/PostgreSQL domain.py + views.py)",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sandbox_fictional_flag": bool(sandbox_fictional),
        "sandbox_warning": (
            "fictional=False (LIVE B2B DATA): Do NOT import into Pablo's fictional sandbox until GOFE-Python live mode is authorized."
            if not sandbox_fictional
            else "fictional=True (REHEARSAL SANDBOX ONLY)"
        ),
        "record_max_bytes_verified": GOFE_PYTHON_RECORD_MAX_BYTES,
        "chunk_max_bytes_verified": GOFE_PYTHON_CHUNK_MAX_BYTES,
        "total_prospects": len(items),
        "chunk_count": len(chunks),
        "chunks": chunks,
    }


# ---------------------------------------------------------------------------
# 4. Versioned Generic Feeder Contract (`harvester_handshake_v1`)
# ---------------------------------------------------------------------------
def build_harvester_handshake_v1(prospect_rows: list[dict[str, Any]], run_id: str = "manual") -> dict[str, Any]:
    """Versioned, idempotent feeder JSON with C14 list/str normalization & blocked_reason propagation."""
    items: list[dict[str, Any]] = []
    for row in prospect_rows:
        country = (row.get("country") or "EU").upper()
        reg = (row.get("reg_number") or "").strip()
        dom = (row.get("domain") or "").strip()
        key_part = reg or dom or str(row.get("id", "0"))
        idem_key = f"harvester:{country}:registry:{key_part}:{run_id}"
        nace = row.get("nace_sector") or ""
        stack_list = normalize_stack_list(row.get("detected_erp_stack"))
        archetype = row.get("archetype") or classify_apqc_archetype(nace, f"{row.get('company_name', '')}", stack_list)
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
                "detected_erp_and_dns_stack": stack_list,
                "friction_signals": json.loads(row.get("friction_signals_json") or "[]") if isinstance(row.get("friction_signals_json"), str) else (row.get("friction_signals") or []),
                "outreach_hook": row.get("outreach_hook", ""),
                "blocked_reason": row.get("blocked_reason", ""),
            },
            "vr007_prequalification": {
                "automated_score": float(row.get("prequal_score") or 0.0),
                "max_automated_ceiling": 59.0,
                "status": row.get("vr007_status") or "PENDING_VERIFICATION",
                "hard_stops": json.loads(row.get("hard_stops_json") or "{}") if isinstance(row.get("hard_stops_json"), str) else (row.get("hard_stops") or {}),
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
        "producer": "galdraz-harvester-v2.1",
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
    """Export 3 clean sheets with C14 type normalization."""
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
            stack_list = normalize_stack_list(r.get("detected_erp_stack"))
            arch_code = r.get("archetype") or classify_apqc_archetype(nace, f"{r.get('company_name', '')}", stack_list)
            ws.append([
                r.get("id"), r.get("company_name"), r.get("country"), r.get("city"),
                r.get("reg_number"), arch_code, nace, r.get("employees_band"),
                r.get("prequal_score"), r.get("vr007_status"), ", ".join(stack_list),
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


# ---------------------------------------------------------------------------
# 6. Harvester v3 Extensions: Token-Bucket Limiter, Leadership (/roller),
#    Scandinavian Email Patterns + Passive MX/SPF/DMARC, & Norway NAV Jobs
# ---------------------------------------------------------------------------
_LAST_REGISTRY_CALL: dict[str, float] = {}


def _rate_limit(bucket: str, max_per_sec: float = 5.0) -> None:
    """Simple per-registry token-bucket pacing (<= 5 req/sec) to prevent IP throttling."""
    min_interval = 1.0 / max(0.5, max_per_sec)
    now = time.monotonic()
    last = _LAST_REGISTRY_CALL.get(bucket, 0.0)
    if (now - last) < min_interval:
        time.sleep(min_interval - (now - last))
    _LAST_REGISTRY_CALL[bucket] = time.monotonic()


def _ascii_slug(part: str) -> str:
    """Normalize Nordic/EU diacritics for corporate email pattern generation."""
    s = (part or "").strip().lower()
    repl = {"å": "a", "ä": "a", "æ": "ae", "ö": "o", "ø": "o", "ü": "u", "ñ": "n", "é": "e", "á": "a", "í": "i", "ó": "o", "ú": "u"}
    for k, v in repl.items():
        s = s.replace(k, v)
    return re.sub(r"[^a-z0-9]", "", s)


def generate_corporate_email_patterns(full_name: str, domain: str) -> list[str]:
    """Generate ranked Nordic/EU B2B corporate email candidates from a verified director name + domain."""
    dom = extract_domain(domain)
    parts = [p for p in (full_name or "").strip().split() if p]
    if not dom or len(parts) < 2:
        return []
    first = _ascii_slug(parts[0])
    last = _ascii_slug(parts[-1])
    if not first or not last:
        return []
    return [
        f"{first}.{last}@{dom}",
        f"{first}@{dom}",
        f"{first[0]}.{last}@{dom}",
        f"{first[0]}{last}@{dom}",
    ]


def check_domain_deliverability(domain: str, timeout: float = 2.5) -> dict[str, Any]:
    """100% passive DNS deliverability check (MX + SPF + DMARC — zero intrusive SMTP probing)."""
    dom = extract_domain(domain)
    if not dom:
        return {"domain": "", "has_mx": False, "has_spf": False, "has_dmarc": False, "grade": "LOW"}
    resolver = dns.resolver.Resolver()
    resolver.lifetime = timeout
    resolver.timeout = timeout
    has_mx = False
    has_spf = False
    has_dmarc = False
    try:
        has_mx = len(list(resolver.resolve(dom, "MX"))) > 0
    except Exception:
        pass
    try:
        txts = [str(r) for r in resolver.resolve(dom, "TXT")]
        has_spf = any("v=spf1" in t.lower() for t in txts)
    except Exception:
        pass
    try:
        dmarcs = [str(r) for r in resolver.resolve(f"_dmarc.{dom}", "TXT")]
        has_dmarc = any("v=dmarc1" in t.lower() for t in dmarcs)
    except Exception:
        pass

    if has_mx and has_spf and has_dmarc:
        grade = "HIGH"
    elif has_mx and (has_spf or has_dmarc):
        grade = "MEDIUM"
    elif has_mx:
        grade = "BASIC"
    else:
        grade = "LOW"
    return {"domain": dom, "has_mx": has_mx, "has_spf": has_spf, "has_dmarc": has_dmarc, "grade": grade}


def fetch_norway_leadership(org_nr: str, timeout: float = 10.0) -> dict[str, Any]:
    """Fetch verified Managing Director (Daglig leder) & Board Chair (Styreleder) from
    Norway's official free Brønnøysundregistrene `/roller` API (<= 5 req/sec paced)."""
    digits = re.sub(r"\D", "", org_nr or "")
    if len(digits) != 9:
        return {"org_nr": digits, "ceo_name": "", "ceo_title": "", "chair_name": ""}
    _rate_limit("brreg_no", max_per_sec=5.0)
    url = f"https://data.brreg.no/enhetsregisteret/api/enheter/{digits}/roller"
    with httpx.Client(timeout=timeout, headers={"User-Agent": USER_AGENT}) as client:
        r = _get_with_backoff(client, url)
        if r.status_code != 200:
            return {"org_nr": digits, "ceo_name": "", "ceo_title": "", "chair_name": ""}
        data = r.json()

    ceo_name, ceo_title, chair_name = "", "", ""
    for grp in data.get("rollegrupper") or []:
        for role in grp.get("roller") or []:
            if role.get("avregistrert"):
                continue
            rtype = ((role.get("type") or {}).get("kode") or "").upper()
            pers = role.get("person") or {}
            if pers.get("erDoed"):
                continue
            navn = pers.get("navn") or {}
            full = " ".join(x for x in (navn.get("fornavn"), navn.get("mellomnavn"), navn.get("etternavn")) if x).strip()
            if not full:
                continue
            if rtype == "DAGL" and not ceo_name:
                ceo_name, ceo_title = full, "Daglig leder (CEO)"
            elif rtype == "LEDE" and not chair_name:
                chair_name = full
    if not ceo_name and chair_name:
        ceo_name, ceo_title = chair_name, "Styreleder (Board Chair)"
    return {"org_nr": digits, "ceo_name": ceo_name, "ceo_title": ceo_title, "chair_name": chair_name}


def harvest_norway_nav_jobs(
    keyword: str = "",
    city: str = "",
    limit: int = 15,
    auto_dns: bool = True,
    timeout: float = 15.0,
) -> list[dict[str, Any]]:
    """Harvest live Norwegian hiring-intent signals from Norway's official free NAV Job Vacancy Feed
    (`pam-stilling-feed.nav.no`) using its open public token."""
    _rate_limit("nav_no", max_per_sec=3.0)
    with httpx.Client(timeout=timeout, headers={"User-Agent": USER_AGENT}) as client:
        tok_r = _get_with_backoff(client, "https://pam-stilling-feed.nav.no/api/publicToken")
        tok_r.raise_for_status()
        # Extract JWT token from plain-text response
        m = re.search(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", tok_r.text)
        if not m:
            return []
        from datetime import timedelta as _td
        from email.utils import format_datetime as _fmt_dt
        jwt = m.group(0)
        ims = _fmt_dt(datetime.now(timezone.utc) - _td(days=3), usegmt=True)
        hdrs = {"Authorization": f"Bearer {jwt}", "Accept": "application/json", "If-Modified-Since": ims}
        feed_r = client.get("https://pam-stilling-feed.nav.no/api/v1/feed", headers=hdrs)
        feed_r.raise_for_status()
        prov = _make_provenance(str(feed_r.url), feed_r.status_code, feed_r.content, "nav_jobs_no_v1")
        data = feed_r.json()
        items = list(data.get("items") or [])

    kw_low = (keyword or "").strip().lower()
    city_low = (city or "").strip().lower()
    results: list[dict[str, Any]] = []
    seen_orgs: set[str] = set()

    for it in items:
        ad = it.get("_feed_entry") or {}
        if ad.get("status") != "ACTIVE":
            continue
        name = (ad.get("businessName") or (ad.get("employer") or {}).get("name") or "").strip()
        if not name:
            continue
        org_nr = re.sub(r"\D", "", str((ad.get("employer") or {}).get("orgnr") or ""))
        dedup_key = org_nr or name.lower()
        if dedup_key in seen_orgs:
            continue
        title = (ad.get("title") or it.get("title") or "").strip()
        desc = (it.get("content_text") or ad.get("description") or "").strip()
        ad_city = (ad.get("municipal") or "").title()
        blob = f"{name} {title} {desc} {ad_city}".lower()
        if kw_low and not any(tok in blob for tok in kw_low.split()):
            continue
        if city_low and city_low not in ad_city.lower():
            continue
        seen_orgs.add(dedup_key)

        domain = extract_domain((ad.get("employer") or {}).get("homepage") or "")
        dns_stack = fingerprint_domain_dns(domain) if (auto_dns and domain) else []
        archetype = classify_apqc_archetype("", f"{name} {title} {desc}", dns_stack)
        scored = prequalify_prospect(
            company_name=name,
            country="NO",
            city=ad_city,
            source_text=f"{title}\n{desc[:3000]}",
            has_active_ops_job=True,
            detected_erps=dns_stack or None,
        )
        scored.update({
            "company_name": name,
            "country": "NO",
            "city": ad_city,
            "nace_sector": "",
            "reg_number": f"NO-{org_nr}" if org_nr else "",
            "domain": domain,
            "detected_erp_stack": ", ".join(sorted(set(normalize_stack_list(scored.get("detected_erp_stack")) + dns_stack))),
            "gdpr_source_url": it.get("url") or "https://arbeidsplassen.nav.no/",
            "archetype": archetype,
            "evidence_provenance": prov,
            "idempotency_key": f"harvester:NO:nav:{org_nr or hashlib.md5(name.encode()).hexdigest()[:8]}",
        })
        results.append(scored)
        if len(results) >= limit:
            break
    return results
