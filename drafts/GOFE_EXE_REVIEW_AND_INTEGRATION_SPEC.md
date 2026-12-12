# GOFE.exe (`GOFE-source.zip`) — Technical Review, UI Improvement Zones & Feeder Integration Spec for Pablo

> **Prepared by:** Samuel + Antigravity (Commercial & Feeder Tooling)
> **Scope:** Read-only forensic review of Pablo's C# WinForms desktop release (`GOFE-source.zip`, Drive ID `1W1P_0W6upDZHFs0E7kjpXQe-R6JJu51q`). **Samuel will NOT edit `GOFE.exe` directly.** All Stage 0→1→2→3 assessment tools will be built as a **separate feeder application** that exchanges clean JSON with `GOFE.exe` under Decision 01.

---

## 1. What Is Already Strong in `GOFE.exe`
- **Zero-dependency portability:** Compiles cleanly on any Windows .NET Framework 4.x machine via `Build.ps1` with zero external NuGet/cloud dependencies.
- **Sound financial guardrails (`Workspace.cs` & `Customers.cs`):** Uses `decimal` (exact monetary math), enforces the 20% decline / 30% exception / 40% review margin bands, logs approver + rationale, and includes CSV formula-injection neutralization (`CsvCell()`).
- **Safe concurrency check (`Workspace.cs` Line 79–80):** Optimistic string-equality lock (`if (currentText != snapshotText)`) prevents silent overwrites.

---

## 2. Exact Compatibility Boundary (`desktop-leads.json` Schema: 2)
**Critical Finding in `Workspace.cs` Line 52:**
```csharp
if (s == null || (s.Schema != 1 && s.Schema != 2) ...) throw new InvalidDataException(...);
```
Because `GOFE.exe` strictly rejects any `Schema` value other than `1` or `2`:
1. **Our separate Stage 0→1→2→3 Feeder App MUST preserve `"Schema": 2`** when writing/exporting `Customers`, `Leads`, and `Opportunities` payloads for `GOFE.exe`.
2. **Never write directly to `data\desktop-leads.json` while `GOFE.exe` is open** (it would trip `snapshotText` conflict). Instead, use an **`import-inbox\stage0_to_gofe_<id>.json`** staging file that `GOFE.exe` imports on button click (or atomic sync when `GOFE.exe` is closed).
3. **Rich Stage 0/1/2 data** (Green/Orange/Red buckets, surgical question IDs, technical hours burn, contradiction matrix, FMEA/SOPs) will live in a **companion sidecar file** (`data\gofe-assessment-<opp_id>.json`) linked via `Lead.DiscoveryNotes` — zero schema breakage for `GOFE.exe`.

---

## 3. What Is Currently Missing in `GOFE.exe` (For Pablo's Backlog)
1. **No `TPL-COM-001 v2.1` / `VR-007` Qualification Fields in `Opportunity` / `Lead`:** Missing the 7 weighted criteria (`25/15/10/15/15/10/10`), 5 independent `UNVERIFIED | YES | NO` hard stops, and `PENDING_VERIFICATION` lane/badge.
2. **No Stage 0 Bucket Map (`Green / Orange / Red`):** `DiscoveryBoard.cs` tracks only deal lanes (`New → Discovery → Qualified → Quoted → Won → Lost`), not the 4-dimension operational bucket map (`Departments / Products / Problems / Organization`).
3. **No Technical Hours Burn Tracker (`HoursSpent` vs `HoursBudgeted`):** Needed to support the agreed **`PRD-001` Dynamic Rescoping Rule** (`≤ 10h` early pivot to Focused at same quote vs. `> 50%` technical hours consumed → customer-approved add-on department).
4. **Hardcoded Service List (`Customers.cs` Lines 12–18):** Lists only `PRD-003 Service Desk Transformation` instead of the `COM-002 v0.8` 4-variant hierarchy (`PRD-003 A/B/C/D`), and hardcodes the 9 indicative prices in C# instead of reading a small JSON config file.
5. **No `Import External Assessment JSON` Button:** A single button in `DiscoveryBoard.cs` or `Customers.cs` to ingest a `Schema: 2` staging JSON from Samuel's separate Stage 0/1/2 app eliminates all manual re-typing.

---

## 4. UI / UX Improvement Zones & Standardization Instructions for Pablo
1. **`DiscoveryBoard.cs` (Kanban Cards):** Cards are currently standard `Button` controls with plain multi-line text. Standardize into custom-painted `Panel` cards with a **left color strip** (Green/Orange/Red from Stage 0 bucket severity), a **Search/Filter bar** (by Owner, Service, or RAG status), and direct double-click to open the opportunity without an extra modal dialog.
2. **Unified Date Standard (`DD-MM-YYYY` Display / `YYYY-MM-DD` Storage):** Already implemented well in `CalendarGrid.cs` and `Workspace.cs` — enforce this same rule across all new forms and JSON imports.
3. **Standardized Naming Across Tabs:** Align tab titles and lane labels to the `0 → 1 → 2 → 3` lifecycle (`Stage 0: Discovery`, `Stage 1: Assessment`, `Stage 2: Roadmap/Docs`, `Stage 3: Implementation`) so both founders and clients see one consistent vocabulary.
4. **Externalize Tier Config (`config\tiers.json`):** Move the hardcoded `Tier[]` array out of `Customers.cs` into a versioned JSON file so pricing or variant updates (`COM-002 v0.8`) don't require recompiling `GOFE.exe`.
