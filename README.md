# Galdraz Core — Modular Solutions Engineering Platform

Public engineering repository for **Galdraz | Solutions Engineering** (`samadax/Galdraz-core`).

## Live Interactive Demo (Triage v3)

- **Online Demo (GitHub Pages · CPython 3.12 WebAssembly + Offline `bpmn-js@18.33.1`):** https://samadax.github.io/Galdraz-core/
  - Runs the unmodified `apps/triage_v3` Python engine locally in the browser via Pyodide WASM (`localStorage` sandbox, zero external telemetry), including Stage 0 Auto-Vitals & 1-Page PDF, PRD-001 Surgical Questions & 40h Hour-Gate, PRD-002 Interactive OMG BPMN 2.0.2 Swimlanes + Dual-RACI + FMEA + ISO 9001 SOPs, and PRD-003 Atomic `GOFE.exe` (`"Schema": 2`) downloads.

## Clean Modular Architecture (3-App Pipeline)

```text
apps/
├── harvester/          # App 1: Standalone Lead Harvester & VR-007 Pre-Qualifier (SQLite + GDPR Art. 17)
└── triage_v3/          # App 2: Dynamic Branching Tree Triage App (Stage 0 -> PRD-001 | PRD-002 | PRD-003)
    ├── archetypes.py   # 6 APQC B2B Archetypes + Surgical Overlay Question Packs
    ├── triage_v3.py    # Auto-Vitals, BPMN 2.0.2 DI Emitter, Dual-RACI, FMEA, ISO SOPs, ReportLab PDF, GOFE Schema 2 Export
    ├── triage_app.py   # FastAPI Server + SQLite Persistence + SHA-256 Commercial Approvals
    ├── triage_ui.html  # Unified Single-Window Branching Tree Interface
    ├── static/vendor/  # Offline bpmn-js@18.33.1 (100% local, zero CDN dependency)
    └── launch_triage.bat
tests/                  # 27 automated pytest unit & integration tests
drafts/                 # Architecture specs & integration contracts
legacy/                 # Archived prior iterations (strictly separated from active code)
```

*(App 3 — `GOFE.exe` is maintained separately by Pablo and receives atomic `"Schema": 2` JSON + sidecar + `.bpmn` XML via `import-inbox/`.)*

## Quick Start

```powershell
# 1. Run full test suite (27 tests)
.\.venv\Scripts\pytest.exe -v

# 2. Launch Triage v3 (http://127.0.0.1:8790)
.\launch_triage.bat

# 3. Run Harvester CLI (separate app)
.\.venv\Scripts\python.exe -m apps.harvester --help
```
