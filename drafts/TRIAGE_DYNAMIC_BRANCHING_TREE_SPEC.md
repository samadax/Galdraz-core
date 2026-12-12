# Galdraz Triage App v3 — Dynamic Archetype-Driven Branching Tree Specification

**Status:** Pre-Implementation Design Spec (Pending Multi-API Epistemic Gate Audit & Founder Approval)  
**Target App:** App 2 — Unified Galdraz Triage Application (`tools/triage_app.py`, `tools/triage_v2.py`, `tools/triage_ui.html`, `tools/contracts.py`)  
**Strict Boundary:** App 1 (`tools/lead_harvester/`) remains a completely separate instance; App 3 (`GOFE.exe`) is never edited directly and is fed atomically via `"Schema": 2` JSON + sidecar + `.bpmn` XML.

---

## 1. Core Architectural Shift: From Flat Forms to Cascading Dynamic Environments

Previous iterations suffered from three structural defects:
1. **Flat, archetype-blind Stage 0:** Forced B2B SaaS or Professional Services companies into physical warehouse/inventory buckets (`BOD`) and duplicated departments across redundant `DEPT / PROD / PROB` inputs.
2. **Question-bank skew (Forensic Audit Result):** Of the existing 88 questions in `tools/triage_engine.py`, **25 questions (28.4%)** and **4 of 10 mirrored contradiction pairs** (`CP-01`, `CP-02`, `CP-03`, `CP-07`) are hard-coupled to physical warehouse/inventory/shipping. **0 questions** specifically cover B2B SaaS onboarding/churn/support, light manufacturing BOM/shop-floor, field-service dispatch, or agency utilization/scope creep.
3. **Feature regression in Gen 4:** Dropping Gen 3's per-department interviewee profiles/timers, Dual-RACI validator, FMEA RPN calculator, ISO SOP builder with `COM-002` caps, and Leader Standard Work (LSW).

**v3 Architectural Rule:** Every stage is a **dynamic environment generator** for the next stage:
- **Stage 0 (Preliminary Discovery)** captures company archetype + tailored departments (with employee count per branch, RAG status, symptom dropdowns) + tailored product/work cycles → **dynamically compiles a customized Stage 1 environment** (only relevant modules, archetype overlays, surgical questions, and courtesy probes).
- **Stage 1 (Formal Assessment — `PRD-001`)** executes surgical department interviews with evidence verification and the `≤10h / >50%` Hour-Gate → **dynamically compiles a customized Stage 2 environment** seeded with verified findings, observed contradictions, and active department swimlanes.
- **Stage 2 (Standardization & Redesign — `PRD-002`)** generates OMG **BPMN 2.0.2** diagrams (visually rendered with `bpmn-js`), Dual-RACI matrices, FMEA risk registers, ISO 9001 SOPs (`COM-002` capped), LSW, and 30/60/90-day roadmaps → **dynamically compiles a dedicated Stage 3 environment**.
- **Stage 3 (Implementation Readiness — `PRD-003 A/B/C/D`)** maps every approved Stage 2 gap to execution tracks, validates customer written approval for any scope/fee change, and exports atomically to `GOFE.exe` (`"Schema": 2`).

---

## 2. Strict Naming & Terminology Firewall (Stage 0 vs. Stage 1)

Enforced in both backend data contracts (`tools/contracts.py`) and UI labels (`tools/triage_ui.html`):

| Concept | Stage 0: Preliminary Discovery (`Preliminary Operational Overview`) | Stage 1: Formal Assessment (`PRD-001` / `TPL-TEC-008`) |
| --- | --- | --- |
| Issues identified | **Reported symptoms** | **Verified findings** |
| Diagnostic claims | **Initial hypotheses** | **Evidence-supported conclusions** |
| Severity rating | **Indicative severity** (`GREEN` / `ORANGE` / `RED`) | **Assessed severity** (OHI score + evidence state) |
| Commercial scope | **Potential scope** | **Contracted scope** |
| Client deliverable | **Preliminary Operational Overview** (1-page free CTA) | **Formal Operational Assessment Report (`TPL-TEC-008`)** |

---

## 3. Stage 0: APQC-Grounded Company Archetype Branching Tree

Designed to be **strictly linear, dropdown-driven, and clutter-free**. Free-text fields are collapsed by default and used **only in exceptional cases**.

### 3.1 The 6 Real B2B Company Archetypes (APQC PCF Aligned)

Selecting an archetype in **Step 0.1** immediately reconfigures all downstream dropdowns (Departments, Symptom Categories, Products/Work-Cycles, and Stage 1 Question Packs):

| Code | Archetype | Default Departments (Dropdown Auto-Loaded) | Default Products / Work Cycles (Dropdown) | Stage 1 Question Pack Loaded |
| --- | --- | --- | --- | --- |
| `DIST` | **Physical Distribution & Wholesale** | `DIR` Executive, `VEN` Sales/Commercial, `BOD` Warehouse & Inventory, `COM` Purchasing/Procurement, `FAC` Billing & Finance, `OPS` Fulfillment/Dispatch, `TI` IT/ERP | Standard Stock Order (O2C), Backorder / Drop-Ship, Returns & RMA, Bulk B2B Contract | 63 Core + 25 Physical O2C (`88Q` full bank) |
| `MFG` | **Light Manufacturing & Assembly** | `DIR` Executive, `VEN` Sales/Quoting, `MFG` Production & Planning, `BOD` Raw Materials & Warehouse, `COM` Purchasing/Suppliers, `QA` Quality Control, `FAC` Billing & Costing, `TI` IT/ERP | Make-to-Order (MTO), Make-to-Stock (MTS), Custom Engineering / BOM Job, Warranty/Rework | 63 Core + 25 Physical O2C + `MFG` Overlay (12Q) |
| `FLD` | **Field & Technical Services / Installation** | `DIR` Executive, `VEN` Commercial/Estimating, `FLD` Dispatch & Field Ops, `BOD` Parts & Van Inventory, `FAC` Billing & Job Costing, `SUP` Service Desk/Intake, `TI` IT/FSM | Emergency Break-Fix, Preventive Maintenance SLA, New Site Installation, Parts Replacement | 63 Core + Physical Parts subset + `FLD` Overlay (12Q) |
| `SAAS` | **B2B SaaS & Software** | `DIR` Executive, `VEN` Sales / AE, `ONB` Onboarding & Customer Success, `SUP` Technical Support & SLA, `ENG` Product & Engineering Handoff, `SUB` Recurring Billing & RevOps, `TI` Internal IT/Security | Self-Serve / PLG, Mid-Market Assisted Onboarding, Enterprise Custom Implementation, Renewals & Expansion | 63 Core + `SAAS` Overlay (16Q: `ONB/SUP/SUB/ENG`) — **0 Warehouse Qs!** |
| `LOG` | **Logistics, Freight & 3PL** | `DIR` Executive, `VEN` Commercial/Key Accounts, `OPS` Fleet & Route Dispatch, `BOD` Cross-Dock / 3PL Storage, `FAC` Freight Billing & Claims, `COM` Carrier/Broker Procurement, `TI` TMS/GPS/IT | FTL/LTL Freight Booking, 3PL Pick-Pack-Ship, Cross-Border Customs, Claims & Demurrage | 63 Core + Physical/Dispatch subset + `LOG` Overlay (10Q) |
| `PRO` | **B2B Managed / Professional Services & Agency** | `DIR` Executive, `VEN` Business Development/Scoping, `PRJ` Delivery & Project Management, `RES` Resource Allocation / Capacity, `FAC` Time-to-Bill & Retainers, `TI` Internal Tools/PM | Fixed-Fee Project (SOW), Monthly Retainer / Managed Service, Time & Materials (T&M), Audit / Advisory | 63 Core + `PRO` Overlay (12Q: `PRJ/RES`) — **0 Warehouse Qs!** |

### 3.2 Linear 4-Step Stage 0 UI Workflow (Zero Clutter)

1. **Step 0.1 — Lead Pull & Company Profile:**
   - Optional 1-click **Pull Warm Lead from Harvester DB** (read-only import from `data/galdraz_harvester.db`, zero coupling).
   - Fields: Company Name, Country (dropdown), Total Employees (band dropdown), **Company Archetype (dropdown — master tree switch)**, Primary ERP/CRM Stack (multi-select dropdown), Commercial Executive.
2. **Step 0.2 — Department Branches Matrix (Auto-Populated by Archetype):**
   - Renders a compact, scannable table pre-filled with the archetype's default departments (plus `+ Add Custom Department` dropdown for exceptions).
   - Each row has **4 crisp controls + 1 collapsed exception toggle**:
     - `Active?` (checkbox)
     - `Branch Headcount` (integer: number of employees in this department/branch)
     - `Indicative Status` (3-state pill selector: `GREEN` / `ORANGE` / `RED`)
     - `Reported Symptom Categories` (department-specific multi-select dropdown — e.g., `BOD` shows `[Stock Accuracy Drift, Picking/Packing Errors, Late Dispatch, Unlogged Returns]`; `ONB` shows `[Delayed Go-Live, Ambiguous Sales Handoff, Missing Client Data, Unbilled Customizations]`)
     - `+ Note` (collapsed icon button; opens a 1-line text box ONLY for exceptional cases)
3. **Step 0.3 — Core Products / Service Lines & Work Cycles:**
   - Archetype-filtered dropdown of product/work-cycle types.
   - Each selected row has: `Volume Band` (dropdown), `Primary Bottleneck Area` (dropdown limited to active Step 0.2 departments), `Indicative Status` (`GREEN` / `ORANGE` / `RED`).
4. **Step 0.4 — Preliminary Operational Overview & Commercial Executive Legend:**
   - **Commercial Executive Legend (Collapsible Side-Panel):** Exact plain-English guidance for the sales rep on (a) how to frame the free 30–45 min discovery call, (b) what NOT to promise (never claim verified findings or name a technical solution before Pablo's review), and (c) how to present the 1-page CTA.
   - **Auto-Generated 1-Page `Preliminary Operational Overview`:** Displays Reported Symptoms, Initial Hypotheses, Indicative Severity heatmap (by department + branch headcount), and Potential Scope (`PRD-001 Focused` vs `PRD-001 Department` vs `PRD-001 Multi-Area`), with 1-click **Generate Customized Stage 1 Environment →**.

---

## 4. Stage 1: Customized Formal Assessment Environment (`PRD-001`)

Generated **deterministically** from Stage 0's output:

1. **Surgical Question Selection (Zero Brute-Force):**
   - Selects ONLY questions from `(Archetype Question Pack) ∩ (Contracted RED/ORANGE Departments + Linked Work Cycles)`.
   - Automatically adds **1–3 Courtesy Discovery Probes** when a contracted department blames an adjacent non-contracted department (e.g., Sales blames Warehouse → adds `BOD-01`, `BOD-03`, `BOD-05` as labeled `COURTESY_PROBE` items).
   - Activates ONLY the **Mirrored Contradiction Pairs** applicable to that archetype (`CP-01..10` for physical; `CP-SAAS-01..04` for SaaS; `CP-MFG-01..03` for Manufacturing; `CP-FLD-01..03` for Field Services; `CP-PRO-01..03` for Professional Services).
2. **Full Gen 3 Interview Execution Rigor (Restored):**
   - **Per-Department Tabs** (generated strictly from the active Stage 0 departments) showing branch headcount, **Interviewee Profile** (Name, Title, Tenure), and **Live Session Timer** (Start / Pause / Log Hours).
   - **Evidence State Machine** (`TPL-TEC-001` Decision 05): Every answer starts as `CLAIMED_UNVERIFIED` and transitions to `OBSERVED_CONFIRMED`, `OBSERVED_CONTRADICTED` (penalizing inflated self-reports), or `UNVERIFIED_TIMEOUT` with artifact reference.
3. **Hour-Gated Dynamic Rescoping (`40h PRD-001 Department` Baseline):**
   - Live tracker aggregates logged interview + analysis hours against the `40h` baseline:
     - **Band 1 (`≤ 10h` spent) + cross-department root cause discovered via courtesy probes:** Proposes automatic rescope to **`PRD-001 Focused`** at the **SAME quote** (deliverables updated).
     - **Band 2 (`10h < hours ≤ 20h`):** Normal execution; flags any out-of-scope friction as an optional future finding.
     - **Band 3 (`> 50%` / `> 20h` spent) + verified out-of-scope department friction:** Proposes an **Additional Department Add-On** quote.
   - **Hard Commercial Lock:** No rescope or additional fee can be activated in state without recording **Explicit Written Customer Approval** (approver name, date/timestamp, written reference).
4. **Stage 1 Output:** Computes **Assessed Severity** (weighted OHI across 6 axes `E1–E6`), **Verified Findings**, **Evidence-Supported Conclusions**, and **Contracted Scope** for Stage 2, with 1-click **Generate Customized Stage 2 Environment →**.

---

## 5. Stage 2: Customized Standardization & Redesign Environment (`PRD-002`)

Auto-seeded directly from Stage 1's **Verified Findings** and **Observed Contradictions**:

1. **Interactive OMG BPMN 2.0.2 Process Modeler & Viewer (Golden Rule):**
   - Auto-generates valid **OMG BPMN 2.0.2 XML** with `<bpmn:laneSet>` swimlanes matching ONLY the client's active Stage 0/1 departments, `<bpmn:sequenceFlow>` handoffs, and `<bpmn:exclusiveGateway>` decision points for every verified contradiction.
   - Uses open-source **`bpmn-auto-layout`** (generating `<bpmndi:BPMNDiagram>` visual coordinates) and **`bpmn-js`** (bundled locally for offline use) to render an interactive pan/zoom BPMN diagram right inside the Stage 2 tab!
2. **Dual-RACI Validator (Restored from Gen 3):**
   - Auto-populates rows from the BPMN handoff tasks and columns from active department roles.
   - Enforces hard invariant: **exactly 1 `A` (Accountable)** and **`≥ 1 R` (Responsible)** per task; highlights orphan/multi-owner rows in red and blocks Stage 3 promotion until clean.
3. **FMEA Risk Register (Restored from Gen 3):**
   - Auto-seeded from Stage 1's `OBSERVED_CONTRADICTED` pairs and lowest-scoring findings (`score ≤ 40`).
   - Computes `Initial RPN = Severity × Occurrence × Detection` and `Residual RPN` after mitigation controls (strictly clamped to `[1, 10]`).
4. **ISO 9001:2015 SOP Builder with `COM-002` Complexity Caps (Restored from Gen 3):**
   - Generates structured SOP drafts (Purpose, Scope, Trigger, Inputs/Outputs, Step-by-Step, Exception Handling, KPI) with live counter against `COM-002` deliverable caps (e.g., max SOPs per tier).
5. **Leader Standard Work (LSW) & 30/60/90-Day Roadmap:**
   - Daily/Weekly/Monthly control routines assigned to the department managers recorded in Stage 1, plus sequenced 30/60/90-day remediation waves.
   - 1-click **Generate Dedicated Stage 3 Environment →**.

---

## 6. Stage 3: Dedicated Implementation Readiness Environment (`PRD-003`) & `GOFE.exe` Handoff

Auto-generated from approved Stage 2 deliverables:

1. **PRD-003 Implementation Track Classifier (`A / B / C / D`):**
   - `Track A — Operational Adoption`: SOP rollout, LSW coaching, KPI cadence.
   - `Track B — System Integration & Automation`: ERP/CRM API connectors, webhook automation, intake/billing sync.
   - `Track C — Lightweight Custom Tooling`: Internal validation forms, dispatch/handoff micro-apps.
   - `Track D — Partner / Hardware Ecosystem`: Strictly gated behind post-incorporation status + mandatory client conflict-disclosure clause.
2. **Atomic `GOFE.exe` Handoff Export (Strict `"Schema": 2`):**
   - Writes atomically (`.tmp` → `os.replace()`):
     - `import-inbox/<case_id>.json` (`"Schema": 2` — 100% compatible with Pablo's `Workspace.cs` Line 52)
     - `sidecars/gofe-assessment-<case_id>.json` (full Stage 0–3 evidence, RACI, FMEA, SOP, LSW metadata)
     - `bpmn/<case_id>.bpmn` (valid OMG BPMN 2.0.2 XML **with `<bpmndi:BPMNDiagram>` visual layout coordinates**).

---

## 7. Missing Open-Source Tools, Libraries & Skills Audit (Zero Paid SaaS)

| Need | Recommended Open-Source Tool / Library | License | Why It's Needed |
| --- | --- | --- | --- |
| **Interactive BPMN 2.0.2 rendering inside Stage 2 UI** | **`bpmn-js`** (`bpmn-navigated-viewer.production.min.js`, bundled locally in `tools/static/vendor/`) | bpmn.io (MIT-style open-source) | Renders real OMG BPMN 2.0.2 XML interactively (pan/zoom/inspect) directly inside `triage_ui.html` with zero internet dependency. |
| **Auto-layout visual coordinates (`<bpmndi:BPMNDiagram>`)** | **`bpmn-auto-layout`** (or deterministic Python grid-layout emitter inside `triage_v2.py`) | MIT / Pure Python | Without `<bpmndi:BPMNDiagram>` coordinates, `.bpmn` XML is structurally valid but blank in Camunda/bpmn-js. Pure-Python swimlane DI coordinate emitter avoids adding a Node.js runtime dependency! |
| **Boardroom-grade Client PDFs** (1-page Overview & `TPL-TEC-008`) | **`reportlab`** (Python, BSD license) or clean `@media print` CSS | BSD | Produces crisp, consistent, zero-watermarks client PDFs without needing Chrome/Puppeteer or paid PDF APIs. |
| **Standalone Windows `.exe` Packaging (`triage.exe`)** | **`PyInstaller`** (GPL/open-source with bootloader exception) | GPL + Exception | Packages `tools/triage_app.py` + `tools/triage_ui.html` + `bpmn-js` into a single `triage.exe` when v3 is verified and approved. |
| **Diagramming / Tree Visualization** | **Local `mermaid.min.js`** (MIT, optional) | MIT | Only if needed for non-BPMN org trees; **BPMN 2.0.2 remains the sole standard for Stage 2 processes**. |
| **Marketplace Plugins / Skills** | Checked via `search_marketplace` | N/A | No dedicated BPMN or APQC plugin exists in the Marketplace; our local open-source Python + `bpmn-js` stack is cleaner, faster, and 100% under Galdraz's control. |

---

## 8. Feature-Parity & Regression Checklist (Mandatory Before v3 Sign-Off)

Every single item below MUST be verified by automated `pytest` + UI smoke checks before replacing `tools/triage_ui.html`:
- [ ] All 6 APQC archetypes dynamically switch default departments, symptom dropdowns, and work-cycle dropdowns (zero warehouse leakage into `SAAS` or `PRO`).
- [ ] Every Stage 0 department row captures: `Active`, `Branch Headcount`, `Indicative Status (G/O/R)`, `Symptom Dropdowns`, and collapsed optional note.
- [ ] Stage 0 strictly uses `Reported symptoms / Initial hypotheses / Indicative severity / Potential scope` + `Preliminary Operational Overview` + Commercial Executive Legend.
- [ ] Stage 1 strictly uses `Verified findings / Evidence-supported conclusions / Assessed severity / Contracted scope` + per-department interviewee profiles & live timers + evidence state machine + `≤10h / >50%` Hour-Gate + written customer approval lock.
- [ ] Stage 2 renders live interactive **OMG BPMN 2.0.2** (`bpmn-js` with `<bpmndi:BPMNDiagram>` coordinates) + Dual-RACI validator + FMEA Initial→Residual RPN + ISO SOP builder (`COM-002` caps) + LSW + 30/60/90d Roadmap.
- [ ] Stage 3 classifies `PRD-003 A/B/C/D` tracks + exports atomic `"Schema": 2` JSON + sidecar + `.bpmn` XML for `GOFE.exe`.
- [ ] Harvester (`tools/lead_harvester/`) stays 100% separate; 1-click read-only SQLite lead pull works seamlessly.
- [ ] Zero legacy files left alongside active code; `_meta/keep-out-entity.txt` and `_meta/keep-out-client.txt` pass with `0` violations.
