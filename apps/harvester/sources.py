# -*- coding: utf-8 -*-
"""Zero-cost public Nordic/EU harvesters (Sweden Platsbanken JobTech API, Denmark CVR API,
and polite corporate-domain public website footprint scanner).
Strict GDPR-by-Design: filters out personal email providers (gmail, hotmail, yahoo, etc.).
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

import httpx

from .prequalifier import detect_erp_stack, prequalify_prospect

USER_AGENT = "GaldrazHarvester/0.1 (Solutions Engineering Research; B2B Public Registry)"

PERSONAL_EMAIL_DOMAINS = {
    "gmail.com", "googlemail.com", "hotmail.com", "outlook.com", "live.com",
    "yahoo.com", "icloud.com", "me.com", "protonmail.com", "proton.me",
    "telia.com", "bredband.net", "spray.se", "passagen.se",
}

NOISE_EMAIL_FRAGMENTS = (
    "noreply", "no-reply", "sentry.io", "wixpress", "example.com", "wordpress",
    ".png", ".jpg", ".jpeg", ".svg", ".webp", ".gif", "privacy@", "gdpr@", "dpo@",
)

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(r"(?:\+\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?){2,4}\d{2,4}")


def extract_domain(url: str) -> str:
    if not url:
        return ""
    u = url.strip()
    if not u.startswith(("http://", "https://")):
        u = "https://" + u
    host = (urlparse(u).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def filter_corporate_emails(raw_emails: list[str], preferred_domain: str = "") -> list[str]:
    """Keep ONLY corporate-domain B2B emails; discard personal providers & noise."""
    cleaned: list[str] = []
    seen: set[str] = set()
    for e in raw_emails:
        em = e.strip().lower()
        if not em or em in seen:
            continue
        if any(frag in em for frag in NOISE_EMAIL_FRAGMENTS):
            continue
        dom = em.split("@", 1)[-1]
        if dom in PERSONAL_EMAIL_DOMAINS:
            continue
        seen.add(em)
        cleaned.append(em)

    def _rank(em: str) -> tuple[int, int]:
        dom = em.split("@", 1)[-1]
        same_dom = 0 if (preferred_domain and dom == preferred_domain) else 1
        role_prio = 0 if em.startswith(("operations@", "ops@", "order@", "info@", "kontakt@", "contact@", "sales@")) else 1
        return (same_dom, role_prio)

    return sorted(cleaned, key=_rank)


def harvest_sweden_platsbanken(
    query: str = "orderkoordinator Fortnox Monitor",
    limit: int = 20,
    timeout: float = 15.0,
) -> list[dict[str, Any]]:
    """Query Arbetsförmedlingen's official free JobTech Platsbanken API (no API key required).
    Returns pre-qualified VR-007 prospect records with exact Swedish Org.nr when published.
    """
    url = "https://jobsearch.api.jobtechdev.se/search"
    params = {"q": query, "limit": min(max(limit, 1), 100)}
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}

    with httpx.Client(timeout=timeout, headers=headers) as client:
        resp = client.get(url, params=params)
        resp.raise_for_status()
        data = resp.json()

    hits = data.get("hits") or []
    records: list[dict[str, Any]] = []
    seen_employers: set[str] = set()

    for hit in hits:
        emp = hit.get("employer") or {}
        company = (emp.get("name") or "").strip()
        if not company:
            continue
        org_nr = (emp.get("organization_number") or "").strip()
        dedup_key = org_nr or company.lower()
        if dedup_key in seen_employers:
            continue
        seen_employers.add(dedup_key)

        headline = (hit.get("headline") or "").strip()
        desc_text = ((hit.get("description") or {}).get("text") or "").strip()
        addr = hit.get("workplace_address") or {}
        city = (addr.get("municipality") or addr.get("city") or "").strip()
        domain = extract_domain(emp.get("url") or "")
        posting_url = (hit.get("webpage_url") or "").strip()

        # Extract any corporate email listed in application_details (strictly filtered)
        app_det = hit.get("application_details") or {}
        raw_emails = [app_det.get("email") or ""] + EMAIL_RE.findall(desc_text)
        corp_emails = filter_corporate_emails(raw_emails, preferred_domain=domain)

        combined_text = f"{headline}\n{desc_text}"
        pq = prequalify_prospect(
            company_name=company,
            country="SE",
            city=city,
            source_text=combined_text,
            has_active_ops_job=True,
        )

        records.append({
            "reg_number": f"SE-{org_nr}" if org_nr else None,
            "domain": domain or None,
            "company_name": company,
            "country": "SE",
            "city": city,
            "nace_sector": (hit.get("occupation_group") or {}).get("label", ""),
            "employees_band": "",
            "est_revenue_eur": "",
            "corporate_email": corp_emails[0] if corp_emails else "",
            "corporate_phone": "",
            "public_contact_name": "",
            "public_contact_title": headline,
            "gdpr_source_url": posting_url or url,
            **pq,
        })

    return records


def lookup_denmark_cvr(
    search_term: str,
    timeout: float = 12.0,
) -> dict[str, Any] | None:
    """Query Denmark's free public CVR API (cvrapi.dk) by company name or 8-digit CVR number."""
    url = "https://cvrapi.dk/api"
    params = {"search": search_term, "country": "dk"}
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}

    with httpx.Client(timeout=timeout, headers=headers) as client:
        resp = client.get(url, params=params)
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        d = resp.json()

    if d.get("error"):
        return None

    cvr = str(d.get("vat") or "").strip()
    company = (d.get("name") or search_term).strip()
    city = (d.get("city") or "").strip()
    industry = (d.get("industrydesc") or "").strip()
    emp_raw = d.get("employees")
    emp_int = int(emp_raw) if isinstance(emp_raw, (int, float)) else None
    phone = str(d.get("phone") or "").strip()
    raw_email = str(d.get("email") or "").strip()
    corp_emails = filter_corporate_emails([raw_email])

    pq = prequalify_prospect(
        company_name=company,
        country="DK",
        city=city,
        employees=emp_int,
        nace_sector=industry,
        source_text=industry,
        has_active_ops_job=False,
    )

    return {
        "reg_number": f"DK-{cvr}" if cvr else None,
        "domain": None,
        "company_name": company,
        "country": "DK",
        "city": city,
        "nace_sector": industry,
        "employees_band": str(emp_int) if emp_int is not None else "",
        "est_revenue_eur": "",
        "corporate_email": corp_emails[0] if corp_emails else "",
        "corporate_phone": phone,
        "public_contact_name": "",
        "public_contact_title": "",
        "gdpr_source_url": f"https://datacvr.virk.dk/enhed/virksomhed/{cvr}" if cvr else url,
        **pq,
    }


def fetch_public_footprint(domain_or_url: str, timeout: float = 8.0) -> dict[str, Any]:
    """Politely fetch public corporate pages (/, /contact, /kontakt, /about) to detect
    ERP stack clues and public corporate-domain emails (500 KB cap per page)."""
    dom = extract_domain(domain_or_url)
    if not dom:
        return {"domain": "", "corporate_emails": [], "detected_erps": [], "pages_fetched": 0}

    paths = ("/", "/contact", "/kontakt", "/about", "/om-oss")
    headers = {"User-Agent": USER_AGENT}
    collected_text: list[str] = []
    raw_emails: list[str] = []
    fetched = 0

    with httpx.Client(timeout=timeout, headers=headers, follow_redirects=True) as client:
        for p in paths:
            try:
                r = client.get(f"https://{dom}{p}")
                if r.status_code != 200 or "text/html" not in (r.headers.get("content-type") or ""):
                    continue
                body = r.text[:500_000]
                fetched += 1
                raw_emails.extend(EMAIL_RE.findall(body))
                # Strip tags lightly for ERP keyword scan
                plain = re.sub(r"<[^>]+>", " ", body)
                collected_text.append(plain[:50_000])
            except httpx.HTTPError:
                continue

    corp_emails = filter_corporate_emails(raw_emails, preferred_domain=dom)
    erps = detect_erp_stack("\n".join(collected_text))
    return {
        "domain": dom,
        "corporate_emails": corp_emails[:5],
        "detected_erps": erps,
        "pages_fetched": fetched,
    }
