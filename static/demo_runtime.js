/* Galdraz Triage v3 — Interactive GitHub Pages Browser Runtime (Pyodide CPython WASM)
 * Executes the exact unmodified Python engine (triage_engine.py, archetypes.py, triage_v3.py)
 * inside WebAssembly with browser-local sandbox storage (localStorage) and zero external telemetry.
 */
(function () {
  "use strict";

  const PYODIDE_INDEX_URL = "https://cdn.jsdelivr.net/pyodide/v0.27.2/full/";
  const PYODIDE_JS_URL = PYODIDE_INDEX_URL + "pyodide.js";
  const LS_CASES_KEY = "galdraz_triage_v3_demo_cases";
  const LS_APPROVALS_KEY = "galdraz_triage_v3_demo_approvals";

  // Synthetic demo leads strictly enforcing VR-007 <= 59.0 public-signal cap invariant
  const DEMO_HARVESTER_LEADS = [
    {
      id: "DEMO-SE-SAAS-01",
      company_name: "[DEMO] NordCloud Flow AB",
      country: "SE",
      city: "Stockholm",
      industry: "J62.01 — B2B SaaS & Cloud Software",
      vr007_score: 58.5,
      status: "PRE_QUALIFIED_PUBLIC_CAP",
      archetype: "SAAS",
      total_employees: "51-100",
      primary_contact: "Astrid Lindholm — VP Operations",
      detected_erp_stack: "HubSpot + Stripe + Jira (SaaS)",
      demo_symptoms: {
        VEN: [
          "Incomplete order/scope handoff to delivery",
          "Uncontrolled discounts or pricing overrides",
          "Manual quote-to-order re-keying",
        ],
        ONB: ["Delayed time-to-value / stalled go-lives"],
      },
    },
    {
      id: "DEMO-NO-DIST-02",
      company_name: "[DEMO] FjordSupply Industri AS",
      country: "NO",
      city: "Bergen",
      industry: "G46.69 — Wholesale Industrial Distribution",
      vr007_score: 57.0,
      status: "PRE_QUALIFIED_PUBLIC_CAP",
      archetype: "DIST",
      total_employees: "26-50",
      primary_contact: "Henrik Solberg — COO",
      detected_erp_stack: "Business Central / Dynamics",
      demo_symptoms: {
        VEN: [
          "Selling out-of-stock items / blind date promises",
          "Incomplete order/scope handoff to delivery",
        ],
        BOD: [
          "Stockouts despite positive ERP inventory",
          "Picking errors / wrong SKU dispatched",
          "Unrecorded urgent dispatches bypassing billing",
        ],
        FAC: ["Delayed invoicing after delivery/completion"],
      },
    },
    {
      id: "DEMO-DK-MFG-03",
      company_name: "[DEMO] Jutland Precision Mechanics ApS",
      country: "DK",
      city: "Aarhus",
      industry: "C28.99 — Discrete Industrial Manufacturing",
      vr007_score: 55.5,
      status: "PRE_QUALIFIED_PUBLIC_CAP",
      archetype: "MFG",
      total_employees: "101-250",
      primary_contact: "Mette Krogh — Plant Director",
      detected_erp_stack: "SAP Business One / NetSuite",
      demo_symptoms: {
        MFG: [
          "Broken frozen schedules from rush orders",
          "Material shortages halting active work orders",
          "High scrap/rework not traced to root cause",
        ],
        QA: ["Pre-shipment checks bypassed under deadline pressure"],
      },
    },
    {
      id: "DEMO-ES-PRO-04",
      company_name: "[DEMO] Iberia Ingeniería & Proyectos SL",
      country: "ES",
      city: "Burgos",
      industry: "M71.12 — Engineering & Technical Advisory",
      vr007_score: 54.0,
      status: "PRE_QUALIFIED_PUBLIC_CAP",
      archetype: "PRO",
      total_employees: "26-50",
      primary_contact: "Carlos Mendoza — Managing Director",
      detected_erp_stack: "Odoo / Pipedrive",
      demo_symptoms: {
        PRJ: [
          "Unbilled scope creep without Change Orders",
          "Projects starting without signed SOW exclusions",
        ],
        RES: ["Month-end timesheet leakage delaying billing"],
      },
    },
  ];

  let pyodideReadyPromise = null;
  let pyInstance = null;
  let bundleMeta = null;

  function setDemoStatus(text, tone) {
    const pill = document.getElementById("galdraz-demo-status");
    if (!pill) return;
    pill.textContent = text;
    if (tone === "ok") {
      pill.style.borderColor = "#22c55e";
      pill.style.color = "#86efac";
      pill.style.background = "rgba(34,197,94,.14)";
    } else if (tone === "err") {
      pill.style.borderColor = "#ef4444";
      pill.style.color = "#fca5a5";
      pill.style.background = "rgba(239,68,68,.16)";
    } else {
      pill.style.borderColor = "#38bdf8";
      pill.style.color = "#bae6fd";
      pill.style.background = "rgba(56,189,248,.14)";
    }
  }

  function injectDemoRibbon() {
    if (document.getElementById("galdraz-demo-ribbon")) return;
    const bar = document.createElement("div");
    bar.id = "galdraz-demo-ribbon";
    bar.style.cssText =
      "background:linear-gradient(90deg,#091224,#131e36);border-bottom:1px solid #263147;padding:8px 20px;" +
      "display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px;font-size:12px;color:#cbd5e1;";
    bar.innerHTML = `
      <div style="display:flex;flex-wrap:wrap;align-items:center;gap:8px;">
        <span id="galdraz-demo-status" style="padding:2px 9px;border-radius:999px;border:1px solid #38bdf8;font-weight:700;font-size:11px;color:#bae6fd;background:rgba(56,189,248,.14);">
          ⏳ Initializing CPython 3.12 WebAssembly Engine...
        </span>
        <span style="color:#94a3b8;">
          Interactive GitHub Pages Sandbox · Runs unmodified <code>apps/triage_v3</code> Python engine locally in browser (<code>localStorage</code>; non-anchored demo ledger)
        </span>
      </div>
      <div style="display:flex;flex-wrap:wrap;align-items:center;gap:6px;">
        <button type="button" style="font-size:11.5px;padding:4px 9px;background:#1e3a8a;border-color:#3b82f6;color:#fff;" onclick="window.__galdrazLoadScenario(0)">⚡ Demo: B2B SaaS (0 Warehouse Qs)</button>
        <button type="button" style="font-size:11.5px;padding:4px 9px;" onclick="window.__galdrazLoadScenario(1)">⚡ Demo: Wholesale Distribution</button>
        <button type="button" style="font-size:11.5px;padding:4px 9px;" onclick="window.__galdrazLoadScenario(2)">⚡ Demo: Manufacturing</button>
        <button type="button" style="font-size:11.5px;padding:4px 9px;" onclick="window.__galdrazResetSandbox()">↺ Reset</button>
        <a href="https://github.com/samadax/Galdraz-core/tree/main/apps/triage_v3" target="_blank" rel="noopener noreferrer"
           style="color:#38bdf8;text-decoration:none;font-weight:600;padding:4px 8px;border:1px solid #263147;border-radius:6px;background:#131926;">
          GitHub Source ↗
        </a>
      </div>`;
    document.body.insertBefore(bar, document.body.firstChild);

    // Relabel Save button cleanly for browser sandbox clarity
    const saveBtns = [...document.querySelectorAll("header button.primary")];
    saveBtns.forEach((b) => {
      if (b.textContent.includes("SQLite")) {
        b.textContent = "Save Case (Browser Sandbox)";
      }
    });
  }

  function loadScript(src) {
    return new Promise((resolve, reject) => {
      if (window.loadPyodide) return resolve();
      const s = document.createElement("script");
      s.src = src;
      s.async = true;
      s.onload = () => resolve();
      s.onerror = () => reject(new Error("Failed to load Pyodide WASM runtime from " + src));
      document.head.appendChild(s);
    });
  }

  function readStorageJson(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch (_) {
      return fallback;
    }
  }

  function writeStorageJson(key, val) {
    try {
      localStorage.setItem(key, JSON.stringify(val));
    } catch (_) {}
  }

  async function ensurePyodideEngine() {
    if (pyodideReadyPromise) return pyodideReadyPromise;
    pyodideReadyPromise = (async () => {
      const bundleResp = await nativeFetch("py_bundle.json", { cache: "no-cache" });
      if (!bundleResp.ok) {
        throw new Error("Could not load py_bundle.json (HTTP " + bundleResp.status + ")");
      }
      const bundle = await bundleResp.json();
      bundleMeta = bundle.meta || {};

      await loadScript(PYODIDE_JS_URL);
      pyInstance = await window.loadPyodide({ indexURL: PYODIDE_INDEX_URL });

      // Mount exact package layout /app/apps/triage_v3/* so unmodified absolute imports work
      pyInstance.FS.mkdirTree("/app/apps/triage_v3");
      pyInstance.FS.mkdirTree("/tmp/gofe_export");
      pyInstance.FS.writeFile("/app/apps/__init__.py", "");
      for (const [relName, content] of Object.entries(bundle.files)) {
        pyInstance.FS.writeFile("/app/apps/triage_v3/" + relName, content);
      }

      await pyInstance.runPythonAsync(`
import base64
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

if "/app" not in sys.path:
    sys.path.insert(0, "/app")

from apps.triage_v3 import archetypes as arch
from apps.triage_v3 import triage_v3 as tv3

def _galdraz_py_dispatch(action: str, payload_json: str) -> str:
    payload = json.loads(payload_json) if payload_json else {}
    if action == "archetypes":
        return json.dumps(arch.export_archetype_tree_payload())
    if action == "compile":
        return json.dumps(tv3.compile_v3_stage1_environment(payload, lang=payload.get("lang", "en")))
    if action == "evaluate_stage1":
        return json.dumps(tv3.evaluate_v3_stage1(
            stage0=payload.get("stage0") or {},
            stage1=payload.get("stage1") or {},
            lang=payload.get("lang", "en"),
        ))
    if action == "seed_stage2":
        return json.dumps(tv3.seed_stage2_environment(
            case_id=payload.get("case_id") or "CASE-001",
            stage0=payload.get("stage0") or {},
            stage1_eval=payload.get("stage1_eval"),
        ))
    if action == "validate_stage2":
        raci_val = tv3.validate_dual_raci(payload.get("raci_rows") or [])
        fmea_calc = tv3.compute_fmea_register(payload.get("fmea_register") or [])
        sop_cap = tv3.validate_sop_com002_caps(payload.get("sops") or [], tier=payload.get("tier", "DEPARTMENT"))
        return json.dumps({"raci_validation": raci_val, "fmea_register": fmea_calc, "sop_cap_status": sop_cap})
    if action == "seed_stage3":
        return json.dumps(tv3.seed_stage3_environment(
            stage0=payload.get("stage0") or {},
            stage2=payload.get("stage2"),
            stage1_eval=payload.get("stage1_eval"),
        ))
    if action == "compute_approval":
        now_iso = datetime.now(timezone.utc).isoformat()
        rec_hash = tv3.compute_approval_hash(
            payload["case_id"],
            payload["action_type"],
            payload["approver_name"],
            payload["written_reference"],
            now_iso,
            payload.get("prev_hash", "GENESIS"),
        )
        return json.dumps({"timestamp_utc": now_iso, "record_hash": rec_hash})
    if action == "verify_chain":
        return json.dumps(tv3.verify_approval_chain(payload.get("records") or []))
    if action == "export_gofe":
        export_root = Path("/tmp/gofe_export")
        paths = tv3.export_v3_atomic_for_gofe(
            case_id=payload.get("case_id") or "CASE-001",
            stage0=payload.get("stage0") or {},
            stage1_eval=payload.get("stage1_eval"),
            stage2=payload.get("stage2"),
            stage3=payload.get("stage3"),
            export_root=export_root,
        )
        p_gofe = Path(paths["gofe_schema2_json"])
        p_side = Path(paths["sidecar_json"])
        p_bpmn = Path(paths["bpmn_xml"])
        return json.dumps({
            "status": "EXPORTED_ATOMICALLY",
            "gofe_schema": 2,
            "files": {
                "gofe_schema2_json": "import-inbox/" + p_gofe.name,
                "sidecar_json": "sidecars/" + p_side.name,
                "bpmn_xml": "bpmn/" + p_bpmn.name,
            },
            "downloads": {
                "gofe_schema2_json": {"filename": p_gofe.name, "mime": "application/json", "content": p_gofe.read_text(encoding="utf-8")},
                "sidecar_json": {"filename": p_side.name, "mime": "application/json", "content": p_side.read_text(encoding="utf-8")},
                "bpmn_xml": {"filename": p_bpmn.name, "mime": "application/xml", "content": p_bpmn.read_text(encoding="utf-8")},
            },
        })
    if action == "pdf_overview":
        compiled = tv3.compile_v3_stage1_environment(payload, lang=payload.get("lang", "en"))
        pdf_bytes = tv3.render_preliminary_overview_pdf(compiled["preliminary_operational_overview"])
        return json.dumps({"pdf_b64": base64.b64encode(pdf_bytes).decode("ascii")})
    raise ValueError(f"Unknown action: {action}")
`);

      const shortSha = (bundleMeta.bundle_sha256 || "").slice(0, 10);
      setDemoStatus("✓ Python 3.12 WASM Engine Active" + (shortSha ? " · sha256:" + shortSha : ""), "ok");
      return pyInstance;
    })().catch((err) => {
      setDemoStatus("✕ Python WASM Load Error: " + err.message, "err");
      throw err;
    });
    return pyodideReadyPromise;
  }

  async function callPy(action, payloadObj) {
    const py = await ensurePyodideEngine();
    const fn = py.globals.get("_galdraz_py_dispatch");
    const outStr = fn(action, JSON.stringify(payloadObj || {}));
    return JSON.parse(outStr);
  }

  function jsonResponse(obj, status) {
    return new Response(JSON.stringify(obj), {
      status: status || 200,
      headers: { "Content-Type": "application/json" },
    });
  }

  const nativeFetch = window.fetch.bind(window);

  window.fetch = async function (input, init) {
    const urlStr = typeof input === "string" ? input : (input && input.url) || "";
    const parsed = new URL(urlStr, window.location.href);
    const apiMatch = parsed.pathname.match(/\/api\/v3\/(.+)$/);
    if (!apiMatch) {
      return nativeFetch(input, init);
    }

    const subRoute = apiMatch[1];
    const method = ((init && init.method) || "GET").toUpperCase();
    let bodyObj = {};
    if (init && init.body) {
      try {
        bodyObj = JSON.parse(init.body);
      } catch (_) {}
    }

    try {
      if (method === "GET" && subRoute === "archetypes") {
        return jsonResponse(await callPy("archetypes", {}));
      }
      if (method === "GET" && subRoute === "harvester/leads") {
        return jsonResponse({ leads: DEMO_HARVESTER_LEADS });
      }
      if (method === "GET" && subRoute === "cases") {
        const map = readStorageJson(LS_CASES_KEY, {});
        const list = Object.values(map)
          .sort((a, b) => String(b.updated_at || "").localeCompare(String(a.updated_at || "")))
          .slice(0, 50)
          .map((c) => ({
            case_id: c.case_id,
            company_name: c.company_name,
            current_stage: c.current_stage,
            updated_at: c.updated_at,
          }));
        return jsonResponse({ cases: list });
      }
      if (method === "POST" && subRoute === "cases/save") {
        const map = readStorageJson(LS_CASES_KEY, {});
        const nowIso = new Date().toISOString();
        map[bodyObj.case_id] = {
          case_id: bodyObj.case_id,
          company_name: bodyObj.company_name || "Unnamed Prospect",
          current_stage: bodyObj.current_stage || 0,
          payload: bodyObj.payload || {},
          updated_at: nowIso,
        };
        writeStorageJson(LS_CASES_KEY, map);
        return jsonResponse({ status: "SAVED", case_id: bodyObj.case_id, updated_at: nowIso });
      }
      if (method === "GET" && subRoute.startsWith("cases/")) {
        const cid = decodeURIComponent(subRoute.slice("cases/".length));
        const map = readStorageJson(LS_CASES_KEY, {});
        if (!map[cid]) return jsonResponse({ detail: "Case not found" }, 404);
        return jsonResponse(map[cid]);
      }
      if (method === "POST" && subRoute === "compile") {
        return jsonResponse(await callPy("compile", bodyObj));
      }
      if (method === "POST" && subRoute === "evaluate-stage1") {
        return jsonResponse(await callPy("evaluate_stage1", bodyObj));
      }
      if (method === "POST" && subRoute === "seed-stage2") {
        return jsonResponse(await callPy("seed_stage2", bodyObj));
      }
      if (method === "POST" && subRoute === "validate-stage2") {
        return jsonResponse(await callPy("validate_stage2", bodyObj));
      }
      if (method === "POST" && subRoute === "seed-stage3") {
        return jsonResponse(await callPy("seed_stage3", bodyObj));
      }
      if (method === "POST" && subRoute === "approvals") {
        const approver = String(bodyObj.approver_name || "").trim();
        const ref = String(bodyObj.written_reference || "").trim();
        if (!approver || !ref) {
          return jsonResponse({ detail: "Approver name and written reference are mandatory." }, 400);
        }
        const allAppr = readStorageJson(LS_APPROVALS_KEY, {});
        const list = allAppr[bodyObj.case_id] || [];
        const prevHash = list.length ? list[list.length - 1].record_hash : "GENESIS";
        const computed = await callPy("compute_approval", {
          case_id: bodyObj.case_id,
          action_type: bodyObj.action_type,
          approver_name: approver,
          written_reference: ref,
          prev_hash: prevHash,
        });
        const record = {
          id: list.length + 1,
          case_id: bodyObj.case_id,
          action_type: bodyObj.action_type,
          approver_name: approver,
          written_reference: ref,
          timestamp_utc: computed.timestamp_utc,
          prev_hash: prevHash,
          record_hash: computed.record_hash,
        };
        list.push(record);
        allAppr[bodyObj.case_id] = list;
        writeStorageJson(LS_APPROVALS_KEY, allAppr);
        return jsonResponse({ status: "APPROVED_LOCKED", ...record });
      }
      if (method === "GET" && subRoute.startsWith("approvals/")) {
        const cid = decodeURIComponent(subRoute.slice("approvals/".length));
        const allAppr = readStorageJson(LS_APPROVALS_KEY, {});
        const records = allAppr[cid] || [];
        const verification = await callPy("verify_chain", { records });
        return jsonResponse({ case_id: cid, approvals: records, chain_verification: verification });
      }
      if (method === "POST" && subRoute === "export-gofe") {
        return jsonResponse(await callPy("export_gofe", bodyObj));
      }
      if (method === "POST" && subRoute === "pdf/preliminary-overview") {
        const out = await callPy("pdf_overview", bodyObj);
        const bin = atob(out.pdf_b64);
        const bytes = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
        return new Response(bytes, {
          status: 200,
          headers: { "Content-Type": "application/pdf" },
        });
      }
      return jsonResponse({ detail: "Unknown demo route: " + subRoute }, 404);
    } catch (err) {
      return jsonResponse({ detail: String(err && err.message ? err.message : err) }, 500);
    }
  };

  window.__galdrazLoadScenario = async function (idx) {
    await ensurePyodideEngine();
    const lead = DEMO_HARVESTER_LEADS[idx] || DEMO_HARVESTER_LEADS[0];
    const sel = document.getElementById("harvester-select");
    if (sel) {
      for (const opt of sel.options) {
        if (opt.value && opt.value.includes(lead.id)) {
          sel.value = opt.value;
          break;
        }
      }
      if (typeof window.pullHarvesterLead === "function") {
        await window.pullHarvesterLead();
      }
    }
    // Pre-populate realistic Stage 1 responses & cross-department attribution so Stage 1/2/3 can be explored immediately
    if (window.STATE && window.STATE.compiled_s1) {
      const qs = [...(window.STATE.compiled_s1.compiled_questions || []), ...(window.STATE.compiled_s1.mirror_probes || [])];
      window.STATE.stage1.responses = {};
      window.STATE.stage1.evidence_states = {};
      window.STATE.stage1.attributed_adjacent_depts = {};
      window.STATE.stage1.hours_spent = 8.5;
      qs.slice(0, 8).forEach((q, qi) => {
        const isYn = (q.qtype || q.type || "MC5").toUpperCase() === "YN";
        if (qi === 0) {
          window.STATE.stage1.responses[q.id] = isYn ? "YES" : "A";
          window.STATE.stage1.evidence_states[q.id] = "OBSERVED_CONTRADICTED";
          window.STATE.stage1.attributed_adjacent_depts[q.id] = lead.archetype === "SAAS" ? "SUB" : "FAC";
        } else if (qi % 2 === 1) {
          window.STATE.stage1.responses[q.id] = isYn ? "NO" : "D";
          window.STATE.stage1.evidence_states[q.id] = "OBSERVED_CONFIRMED";
        } else {
          window.STATE.stage1.responses[q.id] = isYn ? "YES" : "B";
          window.STATE.stage1.evidence_states[q.id] = "CLAIMED_UNVERIFIED";
        }
      });
    }
    if (typeof window.switchView === "function") window.switchView("S0");
    if (typeof window.toast === "function") {
      window.toast("Loaded scenario: " + lead.company_name + " — Explore Stage 0, PRD-001, PRD-002 (BPMN) & PRD-003!");
    }
  };

  window.__galdrazResetSandbox = function () {
    localStorage.removeItem(LS_CASES_KEY);
    localStorage.removeItem(LS_APPROVALS_KEY);
    window.location.reload();
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => {
      injectDemoRibbon();
      ensurePyodideEngine();
    });
  } else {
    injectDemoRibbon();
    ensurePyodideEngine();
  }
})();
