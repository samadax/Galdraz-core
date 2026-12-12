# -*- coding: utf-8 -*-
"""
Galdraz Triage App v3 — APQC-Grounded Company Archetype Tree & Surgical Question Packs.

Eliminates flat, archetype-blind discovery by dynamically branching:
  Stage 0 (Discovery & Qualification)
    -> What does the customer need? (Direct Product Routing Tree)
       ├── PRD-001 (Stage 1: Assessment | Max Stage: S1)
       ├── PRD-002 (Stage 2: Roadmap & Documentation | Max Stage: S2)
       └── PRD-003 (Stage 3: Implementation | Max Stage: S3)

Deterministic invariants (verified by pytest):
- SAAS and PRO archetypes NEVER load any physical warehouse/inventory/shipping question.
- Every question has explicit applicable_archetypes tags (zero ambiguous subsets).
"""
from __future__ import annotations

from typing import Any, Dict, List, Set

from apps.triage_v3 import triage_engine as te

# ---------------------------------------------------------------------------
# 1. Direct Product Routing Tree (Exact Match to Galdraz Architecture)
# ---------------------------------------------------------------------------
PRODUCT_BRANCHES: Dict[str, Dict[str, Any]] = {
    "PRD-001": {
        "code": "PRD-001",
        "stage": "S1",
        "title": "Assessment",
        "subtitle": "Understand the problem.",
        "accent": "orange",
        "max_stage": "S1",
        "boundary_rule": "Maximum stage: S1 — No detailed solution design or implementation.",
        "deliverables": [
            "Operational Health Index (OHI)",
            "Evidence-based findings",
            "Identified risks and bottlenecks",
            "Prioritized next steps",
        ],
        "entry_criteria": "Client reports operational friction or blind spots without verified root-cause evidence.",
    },
    "PRD-002": {
        "code": "PRD-002",
        "stage": "S2",
        "title": "Roadmap & Documentation",
        "subtitle": "Design the solution.",
        "accent": "emerald",
        "max_stage": "S2",
        "boundary_rule": "Maximum stage: S2 — No execution of the operational rollout.",
        "deliverables": [
            "Target process design (OMG BPMN 2.0.2)",
            "SOPs and responsibilities (Dual-RACI + ISO 9001)",
            "Operational controls (FMEA + Leader Standard Work)",
            "30/60/90-day implementation roadmap",
        ],
        "entry_criteria": "Problem is already evidenced (via Stage 1 or verified client documentation); client needs target architecture & SOPs.",
    },
    "PRD-003": {
        "code": "PRD-003",
        "stage": "S3",
        "title": "Implementation",
        "subtitle": "Execute the solution.",
        "accent": "rose",
        "max_stage": "S3",
        "boundary_rule": "Maximum stage: S3 — Execution within authorized scope and verified capability.",
        "deliverables": [
            "Implemented solution (Tracks A/B/C/D)",
            "Operational or technical rollout",
            "Testing and validation",
            "Training and handover",
        ],
        "entry_criteria": "Approved target process design & documented scope exist; execution capability is verified.",
    },
}

# ---------------------------------------------------------------------------
# 2. Exact Per-Question Physical Coupling Matrix (Audited from 88-Q Bank)
# ---------------------------------------------------------------------------
# All 25 questions from tools/triage_engine.py hard-coupled to physical warehouse/inventory/shipping
PHYSICAL_ONLY_QIDS: Set[str] = {
    "DIR-04",
    "VEN-02", "VEN-03", "VEN-08",
    "BOD-01", "BOD-02", "BOD-03", "BOD-04", "BOD-05",
    "BOD-07", "BOD-08", "BOD-09", "BOD-10", "BOD-11", "BOD-12",
    "COM-05", "COM-07", "COM-08",
    "FAC-01", "FAC-02",
    "OPS-02", "OPS-06",
    "TI-04", "TI-06", "TI-08",
}

# Explicit, quantified subsets (closing N3/N4 VAC on FLD & LOG totals)
FLD_PARTS_SUBSET_QIDS: Set[str] = {
    "BOD-01", "BOD-02", "BOD-03", "BOD-07", "BOD-11", "COM-05",
}  # Exact count: 6 questions

LOG_DISPATCH_SUBSET_QIDS: Set[str] = {
    "BOD-01", "BOD-04", "BOD-05", "BOD-08", "BOD-09", "BOD-10", "FAC-01", "OPS-02",
}  # Exact count: 8 questions

PHYSICAL_CONTRADICTION_IDS: Set[str] = {"CP-01", "CP-02", "CP-03", "CP-07"}

# ---------------------------------------------------------------------------
# 3. Department Catalog (Master Dropdown Definitions + Symptom Dropdowns)
# ---------------------------------------------------------------------------
DEPARTMENT_CATALOG: Dict[str, Dict[str, Any]] = {
    "DIR": {
        "code": "DIR",
        "name": "Executive & Management",
        "role": "Operations / General Manager",
        "symptoms": [
            "Owner bottleneck on daily approvals",
            "No weekly KPI visibility across areas",
            "Conflicting priorities between departments",
            "Shadow spreadsheets overriding ERP truth",
            "Unclear accountability / decision rights",
        ],
    },
    "VEN": {
        "code": "VEN",
        "name": "Sales & Commercial",
        "role": "Head of Sales / Commercial Lead",
        "symptoms": [
            "Incomplete order/scope handoff to delivery",
            "Uncontrolled discounts or pricing overrides",
            "Over-promising lead times or stock/capacity",
            "Manual quote-to-order re-keying",
            "High credit-note or cancellation rate",
        ],
    },
    "BOD": {
        "code": "BOD",
        "name": "Warehouse & Inventory",
        "role": "Warehouse / Inventory Manager",
        "symptoms": [
            "System stock != physical shelf count",
            "Frequent picking / packing errors",
            "Late or unconfirmed dispatch handoffs",
            "Unlogged returns / RMA pile-up",
            "Emergency stockouts & double-promised SKUs",
        ],
    },
    "COM": {
        "code": "COM",
        "name": "Purchasing & Procurement",
        "role": "Procurement / Supply Chain Lead",
        "symptoms": [
            "Frequent rush/emergency supplier orders",
            "Missing 3-way match (PO vs Receipt vs Invoice)",
            "Unverified supplier lead-time slippage",
            "Manual reorder triggers via email/WhatsApp",
            "Overstocking slow movers while core items stock out",
        ],
    },
    "FAC": {
        "code": "FAC",
        "name": "Billing, AR & Finance",
        "role": "Finance / Billing Controller",
        "symptoms": [
            "Chasing delivery/service proof to invoice",
            "High volume of credit notes / invoice disputes",
            "Unbilled work or leaked billable extras",
            "Slow month-end close & manual reconciliation",
            "Delayed AR collections / aging overdue invoices",
        ],
    },
    "OPS": {
        "code": "OPS",
        "name": "Operations & Fulfillment",
        "role": "Operations / Dispatch Lead",
        "symptoms": [
            "Ambiguous handoffs from Sales",
            "No standardized SLA or queue prioritization",
            "High rework or exception handling rate",
            "Tribal knowledge / single-person dependency",
            "Unclosed work orders or missing completion proof",
        ],
    },
    "TI": {
        "code": "TI",
        "name": "IT, Systems & ERP/CRM",
        "role": "IT / Systems Administrator",
        "symptoms": [
            "Disconnected CRM, ERP, and billing tools",
            "Critical workflows running in Excel / WhatsApp",
            "Duplicate master data (customers/SKUs/prices)",
            "Manual CSV exports between systems",
            "No access control or audit trail on edits",
        ],
    },
    "STD": {
        "code": "STD",
        "name": "Quality & Standardization",
        "role": "QA / Process Excellence Lead",
        "symptoms": [
            "Outdated or non-existent SOPs",
            "No onboarding checklist for new hires",
            "Recurring incidents with no root-cause fix",
            "Audit/compliance documentation gaps",
        ],
    },
    # --- Non-physical / Specialized Archetype Departments ---
    "MFG": {
        "code": "MFG",
        "name": "Production & Shop-Floor Planning",
        "role": "Production / Plant Manager",
        "symptoms": [
            "Inaccurate Bills of Materials (BOMs)",
            "Frequent schedule breaks & rush changeovers",
            "High scrap, rework, or yield variance",
            "Sales committing capacity without shop-floor check",
            "WIP bottlenecks and missing job-cost tracking",
        ],
    },
    "QA": {
        "code": "QA",
        "name": "Quality Control & Inspection",
        "role": "Quality Control Lead",
        "symptoms": [
            "Defects escaping to customers (high RMA/claims)",
            "Paper-based or skipped inspection checklists",
            "Slow quarantine / NCR disposition cycle",
            "No traceability from batch to supplier lot",
        ],
    },
    "FLD": {
        "code": "FLD",
        "name": "Field Dispatch & Technicians",
        "role": "Field Service Manager",
        "symptoms": [
            "Low first-time fix rate / repeat truck rolls",
            "Inefficient technician routing & scheduling",
            "Missing parts on service vans",
            "Late or incomplete field job-completion sign-offs",
            "Unbilled travel time or extra parts used on site",
        ],
    },
    "ONB": {
        "code": "ONB",
        "name": "Onboarding & Customer Success",
        "role": "Head of Onboarding / CS",
        "symptoms": [
            "Delayed time-to-value / stalled go-lives",
            "Sales promises custom scope not in contract",
            "Chasing customer data/credentials manually",
            "No standardized health score or churn early-warning",
            "Unbilled custom implementation hours",
        ],
    },
    "SUP": {
        "code": "SUP",
        "name": "Technical Support & SLA Desk",
        "role": "Support / Service Desk Lead",
        "symptoms": [
            "Missed response/resolution SLAs",
            "Un-triaged escalations dumped onto Engineering",
            "Tickets arriving via email/Slack/phone outside desk",
            "Repeated L1 issues with no knowledge base",
            "No root-cause loop back to Product/Ops",
        ],
    },
    "ENG": {
        "code": "ENG",
        "name": "Product & Engineering Handoff",
        "role": "Engineering / Delivery Lead",
        "symptoms": [
            "Ad-hoc custom client requests hijacking sprint",
            "Releases shipped without Support/CS enablement",
            "Ambiguous bug vs. feature escalation criteria",
            "Missing deployment checklists or rollback SOPs",
        ],
    },
    "SUB": {
        "code": "SUB",
        "name": "Recurring Billing & RevOps",
        "role": "RevOps / Billing Lead",
        "symptoms": [
            "Involuntary churn / failed dunning workflows",
            "Manual subscription upgrades, proration, or seats",
            "CRM ARR/MRR does not match accounting ledger",
            "Unbilled usage overages or missed renewals",
        ],
    },
    "PRJ": {
        "code": "PRJ",
        "name": "Delivery & Project Management",
        "role": "Head of Delivery / PMO",
        "symptoms": [
            "Chronic scope creep without change orders",
            "Missed client milestones / margin erosion",
            "Ambiguous SOW handed over from Sales",
            "Inconsistent project kickoff & closure checklists",
        ],
    },
    "RES": {
        "code": "RES",
        "name": "Resource Allocation & Capacity",
        "role": "Resource / Operations Manager",
        "symptoms": [
            "Overbooked senior staff & bench blind spots",
            "No forward 4-8 week capacity forecast",
            "Late or inaccurate time-tracking sheets",
            "Unplanned contractor spend to cover bottlenecks",
        ],
    },
}

# ---------------------------------------------------------------------------
# 4. The 6 Real B2B Company Archetypes (APQC PCF Aligned)
# ---------------------------------------------------------------------------
ARCHETYPES: Dict[str, Dict[str, Any]] = {
    "DIST": {
        "code": "DIST",
        "name": "Physical Distribution & Wholesale",
        "apqc_scope": "APQC Cat 3-5 (Order-to-Cash, Inventory, Warehousing & Fulfillment)",
        "default_departments": ["DIR", "VEN", "BOD", "COM", "FAC", "OPS", "TI"],
        "work_cycles": [
            "Standard Stock Order (O2C)",
            "Backorder / Drop-Ship Fulfillment",
            "Returns & RMA Processing",
            "Bulk B2B / Key Account Contract",
            "Supplier Replenishment (P2P)",
        ],
        "uses_physical_core": True,
        "physical_subset": None,  # Uses all 25 physical questions
    },
    "MFG": {
        "code": "MFG",
        "name": "Light Manufacturing & Assembly",
        "apqc_scope": "APQC Cat 4 (Supply Chain, Production Planning, Shop Floor & QA)",
        "default_departments": ["DIR", "VEN", "MFG", "BOD", "COM", "QA", "FAC", "TI"],
        "work_cycles": [
            "Make-to-Order (MTO) Production",
            "Make-to-Stock (MTS) Replenishment",
            "Custom Engineering / BOM Job",
            "Quality Hold / Rework / Warranty",
            "Raw Material Procurement",
        ],
        "uses_physical_core": True,
        "physical_subset": None,
    },
    "FLD": {
        "code": "FLD",
        "name": "Field & Technical Services / Installation",
        "apqc_scope": "APQC Cat 5 (Service Delivery, Field Dispatch & Job Costing)",
        "default_departments": ["DIR", "VEN", "FLD", "BOD", "FAC", "SUP", "TI"],
        "work_cycles": [
            "Emergency Break-Fix Dispatch",
            "Preventive Maintenance SLA Contract",
            "New Site Installation Project",
            "Spare Parts / Van Replenishment",
            "Job Close-Out & Service Invoicing",
        ],
        "uses_physical_core": False,
        "physical_subset": sorted(FLD_PARTS_SUBSET_QIDS),
    },
    "SAAS": {
        "code": "SAAS",
        "name": "B2B SaaS & Software",
        "apqc_scope": "APQC Cat 3, 5, 6 (Lead-to-Close, Onboarding, Support SLA & RevOps)",
        "default_departments": ["DIR", "VEN", "ONB", "SUP", "ENG", "SUB", "TI"],
        "work_cycles": [
            "Self-Serve / PLG Conversion",
            "Mid-Market Assisted Onboarding",
            "Enterprise Custom Implementation",
            "L1/L2 Support & Engineering Escalation",
            "Renewals, Expansion & Recurring Billing",
        ],
        "uses_physical_core": False,
        "physical_subset": [],  # Strictly 0 warehouse questions
    },
    "LOG": {
        "code": "LOG",
        "name": "Logistics, Freight & 3PL",
        "apqc_scope": "APQC Cat 4.4 (Freight Booking, Fleet Dispatch, Cross-Dock & POD)",
        "default_departments": ["DIR", "VEN", "OPS", "BOD", "FAC", "COM", "TI"],
        "work_cycles": [
            "FTL / LTL Freight Booking & Dispatch",
            "3PL Pick-Pack-Ship Fulfillment",
            "Cross-Border Customs & Documentation",
            "POD Capture & Freight Billing",
            "Claims, Detention & Demurrage",
        ],
        "uses_physical_core": False,
        "physical_subset": sorted(LOG_DISPATCH_SUBSET_QIDS),
    },
    "PRO": {
        "code": "PRO",
        "name": "B2B Managed / Professional Services & Agency",
        "apqc_scope": "APQC Cat 5 (SOW Scoping, Resource Utilization, Delivery & Time-to-Bill)",
        "default_departments": ["DIR", "VEN", "PRJ", "RES", "FAC", "TI"],
        "work_cycles": [
            "Fixed-Fee SOW Project Delivery",
            "Monthly Retainer / Managed Service",
            "Time & Materials (T&M) Engagement",
            "Change-Order & Scope Control",
            "Timesheet Capture & Client Billing",
        ],
        "uses_physical_core": False,
        "physical_subset": [],  # Strictly 0 warehouse questions
    },
}

# ---------------------------------------------------------------------------
# 5. Archetype Overlay Question Packs (Surgical, Non-Physical & Specialized)
# ---------------------------------------------------------------------------
_MC5_STD = [
    {"code": "A", "label": "Fully standardized, automated & audited", "score": 100},
    {"code": "B", "label": "Documented & followed consistently (>85%)", "score": 75},
    {"code": "C", "label": "Partially structured; frequent manual workarounds", "score": 50},
    {"code": "D", "label": "Ad-hoc / hero-driven; frequent errors or delays", "score": 25},
    {"code": "E", "label": "Non-existent / blind spot", "score": 0},
]
_YN_STD = [
    {"code": "YES", "label": "Yes — verified in live workflow", "score": 100},
    {"code": "NO", "label": "No — absent or unverified", "score": 0},
]

ARCHETYPE_OVERLAY_QUESTIONS: List[Dict[str, Any]] = [
    # --- SAAS OVERLAY (12 surgical questions across ONB, SUP, ENG, SUB) ---
    {"id": "ONB-01", "module": "ONB", "axis": "E1", "qtype": "MC5", "applicable_archetypes": ["SAAS"],
     "text": "Does Sales deliver a complete technical & scope handoff packet to Onboarding before kickoff?",
     "artifact": "Last 10 closed-won deals vs. onboarding kickoff checklists"},
    {"id": "ONB-02", "module": "ONB", "axis": "E2", "qtype": "MC5", "applicable_archetypes": ["SAAS"],
     "text": "Is time-to-first-value (go-live) tracked against a standardized milestone plan with automated stall alerts?",
     "artifact": "Onboarding tracker showing median & P90 days-to-live (last 90 days)"},
    {"id": "ONB-03", "module": "ONB", "axis": "E5", "qtype": "YN", "applicable_archetypes": ["SAAS"],
     "text": "Are custom integration or data-migration requests outside standard onboarding gated by a signed change order?",
     "artifact": "Sample of 5 enterprise implementations with custom scope"},
    {"id": "SUP-01", "module": "SUP", "axis": "E2", "qtype": "MC5", "applicable_archetypes": ["SAAS", "FLD"],
     "text": "Do 100% of customer support requests enter a single ticketing queue with enforced SLA timers (not WhatsApp/direct emails)?",
     "artifact": "Ticket queue intake report + SLA breach log (last 30 days)"},
    {"id": "SUP-02", "module": "SUP", "axis": "E1", "qtype": "MC5", "applicable_archetypes": ["SAAS"],
     "text": "Are escalations from Support to Engineering gated by a mandatory reproduction & severity template?",
     "artifact": "Last 20 escalated L2/L3 engineering tickets"},
    {"id": "SUP-03", "module": "SUP", "axis": "E6", "qtype": "YN", "applicable_archetypes": ["SAAS", "FLD"],
     "text": "Is there a recurring weekly review converting top L1 repeat tickets into KB articles or product fixes?",
     "artifact": "Top-10 ticket driver report & KB update log"},
    {"id": "ENG-01", "module": "ENG", "axis": "E2", "qtype": "MC5", "applicable_archetypes": ["SAAS"],
     "text": "Are ad-hoc customer requests blocked from entering active engineering sprints without formal triage?",
     "artifact": "Last 3 sprint logs showing unplanned interrupt work %"},
    {"id": "ENG-02", "module": "ENG", "axis": "E6", "qtype": "YN", "applicable_archetypes": ["SAAS"],
     "text": "Do production releases include mandatory release notes and enablement sign-off for Support & CS before launch?",
     "artifact": "Last 5 release checklists & internal enablement logs"},
    {"id": "SUB-01", "module": "SUB", "axis": "E3", "qtype": "MC5", "applicable_archetypes": ["SAAS"],
     "text": "Are CRM contract values (ARR/MRR, seats, renewals) automatically synced with the recurring billing ledger?",
     "artifact": "CRM ARR vs. billing system reconciliation report"},
    {"id": "SUB-02", "module": "SUB", "axis": "E4", "qtype": "MC5", "applicable_archetypes": ["SAAS"],
     "text": "Is failed-payment dunning and renewal outreach automated before subscription expiration?",
     "artifact": "Involuntary churn & failed-payment recovery report (90 days)"},
    {"id": "SUB-03", "module": "SUB", "axis": "E3", "qtype": "YN", "applicable_archetypes": ["SAAS"],
     "text": "Are seat upgrades, usage overages, and mid-term prorations captured automatically without manual spreadsheets?",
     "artifact": "Sample of 15 mid-term expansion invoices"},
    {"id": "ONB-04", "module": "ONB", "axis": "E4", "qtype": "MC5", "applicable_archetypes": ["SAAS"],
     "text": "Does Customer Success operate on an objective product-usage health score to trigger churn interventions 90 days pre-renewal?",
     "artifact": "Renewal pipeline & at-risk account intervention log"},

    # --- MFG OVERLAY (8 surgical questions across MFG, QA) ---
    {"id": "MFG-01", "module": "MFG", "axis": "E1", "qtype": "MC5", "applicable_archetypes": ["MFG"],
     "text": "Does Sales verify live shop-floor capacity and material availability before committing delivery dates?",
     "artifact": "Last 20 MTO orders: promised date vs. actual ship date"},
    {"id": "MFG-02", "module": "MFG", "axis": "E3", "qtype": "MC5", "applicable_archetypes": ["MFG"],
     "text": "Are Bills of Materials (BOMs) version-controlled in the ERP so production never builds from outdated drawings?",
     "artifact": "BOM revision log + last 10 shop-floor rework tickets"},
    {"id": "MFG-03", "module": "MFG", "axis": "E2", "qtype": "MC5", "applicable_archetypes": ["MFG"],
     "text": "Is the production schedule frozen within a defined time-fence (e.g., 48-72h) to prevent chaotic rush changeovers?",
     "artifact": "Schedule adherence % & emergency changeover log (30 days)"},
    {"id": "MFG-04", "module": "MFG", "axis": "E4", "qtype": "YN", "applicable_archetypes": ["MFG"],
     "text": "Are actual labor hours, material consumption, and scrap recorded per work order to compute real job margin?",
     "artifact": "Variance report: standard vs. actual job cost (last 15 jobs)"},
    {"id": "QA-01", "module": "QA", "axis": "E6", "qtype": "MC5", "applicable_archetypes": ["MFG"],
     "text": "Are in-process and pre-shipment quality inspections digitally gated before goods can move to finished inventory?",
     "artifact": "QC sign-off logs vs. customer defect/RMA rate (90 days)"},
    {"id": "QA-02", "module": "QA", "axis": "E5", "qtype": "YN", "applicable_archetypes": ["MFG"],
     "text": "Does every non-conformance (NCR) trigger a documented root-cause & corrective action (CAPA) with an owner?",
     "artifact": "NCR / CAPA register (last 6 months)"},

    # --- FLD OVERLAY (6 surgical questions for FLD) ---
    {"id": "FLD-01", "module": "FLD", "axis": "E2", "qtype": "MC5", "applicable_archetypes": ["FLD"],
     "text": "Are field jobs dispatched via a unified scheduling board matching technician skills, location, and parts availability?",
     "artifact": "First-time fix rate & repeat truck-roll report (60 days)"},
    {"id": "FLD-02", "module": "FLD", "axis": "E3", "qtype": "MC5", "applicable_archetypes": ["FLD"],
     "text": "Do technicians capture digital customer sign-off, photos, and parts consumed on-site before closing a work order?",
     "artifact": "Sample of 20 completed field work orders vs. invoices"},
    {"id": "FLD-03", "module": "FLD", "axis": "E4", "qtype": "YN", "applicable_archetypes": ["FLD"],
     "text": "Is van/truck parts inventory reconciled weekly against closed work orders to prevent unbilled parts leakage?",
     "artifact": "Van stock reconciliation & unbilled parts audit"},
    {"id": "FLD-04", "module": "FLD", "axis": "E1", "qtype": "MC5", "applicable_archetypes": ["FLD"],
     "text": "Does estimating/sales provide full site specs, access constraints, and required permits before dispatch?",
     "artifact": "Aborted/rescheduled site visit log (last 60 days)"},

    # --- LOG OVERLAY (4 surgical questions for LOG) ---
    {"id": "LOG-01", "module": "OPS", "axis": "E2", "qtype": "MC5", "applicable_archetypes": ["LOG"],
     "text": "Are booking intake, carrier assignment, and dock scheduling managed in a single TMS without manual re-keying?",
     "artifact": "Booking-to-dispatch error & detention log (30 days)"},
    {"id": "LOG-02", "module": "FAC", "axis": "E3", "qtype": "MC5", "applicable_archetypes": ["LOG"],
     "text": "Is Proof of Delivery (POD) captured digitally within 24h to trigger automated freight invoicing?",
     "artifact": "POD-to-invoice lag report (last 30 shipments)"},

    # --- PRO OVERLAY (8 surgical questions across PRJ, RES) ---
    {"id": "PRJ-01", "module": "PRJ", "axis": "E1", "qtype": "MC5", "applicable_archetypes": ["PRO"],
     "text": "Does every sold engagement transfer via a signed Statement of Work (SOW) with explicit deliverables and exclusions?",
     "artifact": "Last 10 client SOWs vs. delivery kickoff notes"},
    {"id": "PRJ-02", "module": "PRJ", "axis": "E5", "qtype": "MC5", "applicable_archetypes": ["PRO"],
     "text": "Are client scope additions formally halted until a written Change Order is approved?",
     "artifact": "Scope-creep / unbilled hours write-off report (90 days)"},
    {"id": "PRJ-03", "module": "PRJ", "axis": "E6", "qtype": "YN", "applicable_archetypes": ["PRO"],
     "text": "Do all client projects follow standardized kickoff, milestone sign-off, and closure checklists?",
     "artifact": "Sample of 5 closed projects with acceptance records"},
    {"id": "RES-01", "module": "RES", "axis": "E2", "qtype": "MC5", "applicable_archetypes": ["PRO"],
     "text": "Does leadership maintain a live 4-8 week capacity & utilization forecast before Sales commits start dates?",
     "artifact": "Resource utilization forecast vs. actual hours (60 days)"},
    {"id": "RES-02", "module": "RES", "axis": "E3", "qtype": "MC5", "applicable_archetypes": ["PRO"],
     "text": "Are billable timesheets submitted and approved weekly so zero billable hours are lost at month-end?",
     "artifact": "Timesheet compliance & billing lag report (last 8 weeks)"},
    {"id": "RES-03", "module": "RES", "axis": "E4", "qtype": "YN", "applicable_archetypes": ["PRO"],
     "text": "Is project gross margin (billed fee minus actual staff/contractor hours) reviewed monthly per active client?",
     "artifact": "Client profitability / realization rate report"},
]

ARCHETYPE_CONTRADICTION_PAIRS: Dict[str, List[tuple]] = {
    "SAAS": [
        ("CP-SAAS-01", "VEN-06", "ONB-01",
         "Sales claims clean scope handoff vs. Onboarding discovers uncontracted promises",
         "Last 10 closed-won deals vs. onboarding kickoff checklists"),
        ("CP-SAAS-02", "SUP-02", "ENG-01",
         "Support claims triaged escalations vs. Engineering reports unplanned sprint hijacks",
         "Last 20 L2/L3 escalations & sprint interrupt logs"),
        ("CP-SAAS-03", "VEN-04", "SUB-01",
         "Sales claims standard pricing vs. RevOps reports manual billing/ARR mismatches",
         "CRM ARR vs. billing ledger reconciliation"),
    ],
    "MFG": [
        ("CP-MFG-01", "VEN-06", "MFG-01",
         "Sales commits lead times vs. Production lacks capacity/BOM verification",
         "Last 20 MTO orders: promised vs. actual ship date"),
        ("CP-MFG-02", "MFG-02", "QA-01",
         "Production claims current BOMs vs. QC logs recurring specification defects",
         "BOM revision log vs. NCR/RMA defect log"),
    ],
    "FLD": [
        ("CP-FLD-01", "VEN-06", "FLD-04",
         "Sales/Estimating claims complete site specs vs. Field reports aborted visits",
         "Aborted site-visit log (60 days)"),
        ("CP-FLD-02", "FLD-02", "FAC-04",
         "Field claims completed work orders vs. Billing reports unbilled parts/labor",
         "20 closed field work orders vs. customer invoices"),
    ],
    "PRO": [
        ("CP-PRO-01", "VEN-06", "PRJ-01",
         "Sales claims clear SOW vs. Delivery reports ambiguous scope & immediate creep",
         "Last 10 SOWs vs. delivery kickoff notes"),
        ("CP-PRO-02", "PRJ-02", "FAC-04",
         "Delivery claims change orders enforced vs. Finance writes off unbilled hours",
         "90-day realization & unbilled hours write-off report"),
        ("CP-PRO-03", "RES-01", "DIR-05",
         "Resource Mgmt claims balanced capacity vs. Leadership resolves daily staffing fires",
         "4-8 week utilization forecast vs. escalation log"),
    ],
    "LOG": [
        ("CP-LOG-01", "LOG-01", "LOG-02",
         "Dispatch claims clean booking/POD vs. Billing waits >72h for delivery proof",
         "POD-to-invoice lag report (30 shipments)"),
    ],
}


def get_question_bank_for_archetype(archetype_code: str, lang: str = "en") -> List[Dict[str, Any]]:
    """Return the exact, deterministic question bank for a given archetype.
    Guarantees 0 warehouse/inventory questions for SAAS and PRO."""
    code = archetype_code.upper()
    if code not in ARCHETYPES:
        raise ValueError(f"Unknown archetype: {archetype_code}")
    arch = ARCHETYPES[code]
    base_cat = te.load_full_catalog(lang=lang)["questions"]

    selected: List[Dict[str, Any]] = []
    allowed_phys: Set[str] = (
        PHYSICAL_ONLY_QIDS if arch["uses_physical_core"]
        else set(arch["physical_subset"] or [])
    )

    for q in base_cat:
        qid = q["id"]
        if qid in PHYSICAL_ONLY_QIDS and qid not in allowed_phys:
            continue
        q_copy = dict(q)
        q_copy["module"] = qid.split("-")[0]
        q_copy["source"] = "CORE_88"
        q_copy["is_physical_coupled"] = qid in PHYSICAL_ONLY_QIDS
        selected.append(q_copy)

    # Append archetype-specific overlay questions
    for oq in ARCHETYPE_OVERLAY_QUESTIONS:
        if code in oq["applicable_archetypes"]:
            opts = _YN_STD if oq["qtype"] == "YN" else _MC5_STD
            selected.append({
                "id": oq["id"],
                "module": oq["module"],
                "axis": oq["axis"],
                "qtype": oq["qtype"],
                "text": oq["text"],
                "options": opts,
                "artifact": oq["artifact"],
                "source": f"OVERLAY_{code}",
                "is_physical_coupled": False,
            })

    return selected


def get_contradiction_pairs_for_archetype(archetype_code: str) -> List[tuple]:
    """Return applicable mirrored contradiction pairs (excluding physical pairs for SAAS/PRO)."""
    code = archetype_code.upper()
    arch = ARCHETYPES.get(code, ARCHETYPES["DIST"])
    pairs: List[tuple] = []
    for p in te.CONTRADICTION_PAIRS:
        cid = p[0]
        if cid in PHYSICAL_CONTRADICTION_IDS and not arch["uses_physical_core"]:
            continue
        pairs.append(p)
    pairs.extend(ARCHETYPE_CONTRADICTION_PAIRS.get(code, []))
    return pairs


def export_archetype_tree_payload() -> Dict[str, Any]:
    """Full JSON-serializable payload for the frontend dynamic branching tree."""
    return {
        "product_branches": PRODUCT_BRANCHES,
        "archetypes": ARCHETYPES,
        "departments": DEPARTMENT_CATALOG,
        "physical_only_qids": sorted(PHYSICAL_ONLY_QIDS),
        "com002_sop_caps": {"FOCUSED": 3, "DEPARTMENT": 8, "MULTI_AREA": 15},
    }
