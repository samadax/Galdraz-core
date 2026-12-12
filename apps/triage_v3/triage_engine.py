# -*- coding: utf-8 -*-
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""
Galdraz Operational Forensics Engine (GOFE v1.0) — Deterministic Scoring & Contradiction CLI
Zero-LLM · Stdlib Only · Local Anonymized Execution (STR-001 Compliant)

Ingests a closed-response JSON file (Yes/No + 5-level A/B/C/D/E answers) and computes:
  1. Composite Operational Health Index (OHI 0-100) & Maturity Band (L1-L5)
  2. 6-Axis Engineering Breakdown (E1 Flow, E2 Controls, E3 Data/ShadowIT, E4 Governance, E5 Financial Leakage, E6 Handoffs)
  3. Per-Department Heatmap & Critical Red Flags
  4. Cross-Area Contradiction Matrix (10 mirrored pairs where |score_up - score_down| >= 2)
  5. Failure Taxonomy (BLIND_SPOT, PEOPLE_OWNERSHIP, PROCESS_DEFECT, DATA_SYSTEM, FINANCIAL_LEAKAGE)
  6. Auto-Generated TPL-TEC-001 Forensic Artifact Request List (upgrading REPORTED/UNVERIFIED -> OBSERVED)
  7. COM-002 Tier & Scope Routing (enforcing Focused <=3 modules vs Department <=6 vs Enterprise)
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

AXIS_NAMES: dict[str, str] = {
    "E1": "E1 · Sistema Operativo y Mecánica de Flujo",
    "E2": "E2 · Infraestructura de Gestión y Controles Duros",
    "E3": "E3 · Integridad de Datos, Maestros y Sistemas Paralelos",
    "E4": "E4 · Derechos de Decisión, Gobernanza y Capital Humano",
    "E5": "E5 · Fugas Financieras y Riesgo Operativo",
    "E6": "E6 · Traspasos Interáreas y Continuidad Operativa",
}

AXIS_WEIGHTS: dict[str, float] = {
    "E1": 0.22,
    "E2": 0.18,
    "E3": 0.15,
    "E4": 0.15,
    "E5": 0.18,
    "E6": 0.12,
}

MODULE_NAMES: dict[str, str] = {
    "DIR": "M0 · Dirección y Gerencia de Operaciones",
    "VEN": "M1 · Ventas y Toma de Pedidos",
    "BOD": "M2 · Bodega, Inventario y Logística",
    "COM": "M3 · Compras y Abastecimiento",
    "FAC": "M4 · Facturación, Cartera y Control Financiero",
    "OPS": "M5 · Operaciones, Servicio Técnico y Campo",
    "TI": "M6 · Tecnología, Datos Maestros y Sistemas Paralelos",
    "STD": "M7 · Compuerta de Estandarización (PRD-002)",
}

TAXONOMY_NAMES: dict[str, str] = {
    "BS": "Puntos Ciegos de Medición",
    "PF": "Fallas de Propiedad y Capital Humano",
    "PD": "Defectos de Proceso y Flujo",
    "DS": "Rupturas de Datos y Sistemas Paralelos",
    "FL": "Fugas Financieras y de Margen",
}

EVIDENCE_OVERRIDES = {
    "REPORTED",
    "UNVERIFIED",
    "OBSERVED_CONFIRMED",
    "OBSERVED_CONTRADICTED",
    "UNVERIFIED_TIMEOUT",
    "REPORTADO",
    "NO_VERIFICADO",
    "OBSERVADO_CONFIRMADO",
    "OBSERVADO_CONTRADICHO",
    "NO_VERIFICADO_PLAZO_VENCIDO",
}

EN_CATALOG_PATH = Path(__file__).resolve().parent / "catalog_en.json"
_EN_CACHE: dict[str, Any] | None = None


def _load_en_catalog() -> dict[str, Any]:
    global _EN_CACHE
    if _EN_CACHE is None:
        _EN_CACHE = json.loads(EN_CATALOG_PATH.read_text(encoding="utf-8"))
    return _EN_CACHE


def _normalize_lang(lang: str | None) -> str:
    return "es" if (lang or "en").strip().lower().startswith("es") else "en"

# Exact catalog: question_id -> (axis, q_type, tags, artifact_required)
# q_type: "M5" (A=4, B=3, C=2, D=1, E=0) or "YN" (SI=4, NO=0)
QUESTIONS: dict[str, tuple[str, str, list[str], str]] = {
    # M0 DIR
    "DIR-01": ("E2", "M5", ["BS"], "Minuta/tablero de las últimas 4 reuniones operativas"),
    "DIR-02": ("E5", "M5", ["FL", "BS"], "Reporte de mermas, notas de crédito y retrabajos (90 días)"),
    "DIR-03": ("E3", "M5", ["DS", "BS"], "Listado de procesos críticos vs. herramientas reales usadas"),
    "DIR-04": ("E1", "M5", ["PD", "BS"], "Reporte de capacidad vs. demanda/backlog (último mes)"),
    "DIR-05": ("E4", "M5", ["PF"], "Matriz de delegación de autoridad (DoA) o política interna"),
    "DIR-06": ("E5", "M5", ["FL", "BS"], "Reporte de antigüedad de cartera (AR aging) y DSO"),
    "DIR-07": ("E4", "M5", ["PF"], "Matriz de habilidades/respaldos por puesto crítico"),
    "DIR-08": ("E2", "YN", ["PD"], "Registro de evaluación de capacidad previa a compromiso"),
    "DIR-09": ("E4", "M5", ["PF", "PD"], "Últimos 3 reportes de causa raíz / acciones correctivas"),
    "DIR-10": ("E5", "YN", ["FL", "BS"], "Comparativo cotizado vs. real de últimos 5 proyectos/pedidos"),
    # M1 VEN
    "VEN-01": ("E1", "M5", ["PD", "DS"], "Muestra de 20 pedidos recibidos y canal de ingreso"),
    "VEN-02": ("E6", "M5", ["PD", "PF"], "Comparativo fecha prometida en orden vs. stock en esa fecha"),
    "VEN-03": ("E6", "M5", ["PD", "BS"], "Log de órdenes devueltas por datos incompletos"),
    "VEN-04": ("E2", "M5", ["FL", "PF"], "Log de overrides de precio/descuento (últimos 60 días)"),
    "VEN-05": ("E2", "YN", ["FL"], "Captura de regla de bloqueo de crédito en ERP/CRM"),
    "VEN-06": ("E6", "M5", ["PD", "PF"], "Últimos 10 paquetes de handoff comercial->técnico"),
    "VEN-07": ("E3", "M5", ["DS"], "Muestra de 10 cotizaciones recientes y control de versiones"),
    "VEN-08": ("E1", "M5", ["PD", "BS"], "Registro timestamps solicitud -> envío (últimas 20 cotizaciones)"),
    "VEN-09": ("E4", "M5", ["PF", "DS"], "Auditoría de completitud de pipeline por vendedor"),
    "VEN-10": ("E5", "M5", ["BS"], "Reporte de oportunidades perdidas (últimos 90 días)"),
    "VEN-11": ("E4", "YN", ["FL", "PF"], "Política escrita de comisiones comerciales"),
    "VEN-12": ("E1", "M5", ["BS", "PF"], "Reporte de oportunidades estancadas >7 días"),
    # M2 BOD
    "BOD-01": ("E6", "M5", ["PD", "BS"], "Bitácora de órdenes retenidas/corregidas en bodega"),
    "BOD-02": ("E5", "M5", ["FL", "BS"], "Últimos 2 reportes de conteo cíclico / ajustes de inventario"),
    "BOD-03": ("E6", "M5", ["PD", "DS"], "Reporte de quiebres de stock / backorders (últimos 60 días)"),
    "BOD-04": ("E2", "M5", ["PD", "PF"], "Muestra de 15 listas de empaque / logs de escaneo"),
    "BOD-05": ("E6", "M5", ["FL", "DS"], "Timestamps de despacho físico vs. registro en ERP"),
    "BOD-06": ("E1", "M5", ["PD", "BS"], "Reporte de entregas perfectas / reclamos logísticos (90 días)"),
    "BOD-07": ("E1", "M5", ["PD", "BS"], "Registro de incidencias de despacho / devoluciones"),
    "BOD-08": ("E4", "M5", ["PF"], "Mapa de ubicaciones / prueba de ubicación de 10 SKUs al azar"),
    "BOD-09": ("E5", "M5", ["FL", "BS"], "Reporte de envejecimiento de inventario y ajustes por merma"),
    "BOD-10": ("E2", "YN", ["PD", "DS"], "Muestra de 10 recepciones/RMAs en sistema"),
    "BOD-11": ("E1", "M5", ["PD", "BS"], "Reporte timestamps orden liberada -> guía de despacho"),
    "BOD-12": ("E2", "YN", ["DS", "PD"], "Captura de bodegas/estados lógicos en ERP/WMS"),
    # M3 COM
    "COM-01": ("E5", "M5", ["FL", "BS"], "Reporte de facturas pagadas con vs. sin PO (últimos 90 días)"),
    "COM-02": ("E2", "M5", ["FL", "PD"], "Muestra de 15 pagos con expediente de 3 vías"),
    "COM-03": ("E2", "YN", ["FL", "PF"], "Reporte de múltiples POs mismo proveedor/semana"),
    "COM-04": ("E3", "YN", ["FL", "DS"], "Procedimiento y log de alta/cambio bancario de proveedores"),
    "COM-05": ("E6", "M5", ["FL", "PD"], "Listado de compras urgentes / fletes express (90 días)"),
    "COM-06": ("E1", "M5", ["PD", "DS"], "Configuración de puntos de reorden / stock mínimo en ERP"),
    "COM-07": ("E5", "M5", ["BS", "PD"], "Scorecard de proveedores o historial de retrasos"),
    "COM-08": ("E4", "M5", ["PF", "PD"], "Matriz de proveedores críticos y alternativos"),
    "COM-09": ("E5", "M5", ["FL"], "Reporte de facturas vencidas / recargos de proveedores"),
    "COM-10": ("E3", "M5", ["DS", "BS"], "Exportación maestro de proveedores (búsqueda de duplicados)"),
    # M4 FAC
    "FAC-01": ("E6", "M5", ["PD", "FL"], "Registro de facturas retenidas por falta de soporte"),
    "FAC-02": ("E5", "M5", ["FL", "PD"], "Comparativo fecha POD/cierre vs. fecha factura (30 casos)"),
    "FAC-03": ("E6", "M5", ["FL", "PD"], "Reporte de notas de crédito sobre total facturado (90 días)"),
    "FAC-04": ("E6", "M5", ["FL", "BS"], "Conciliación órdenes cerradas/despachadas vs. facturadas"),
    "FAC-05": ("E5", "M5", ["FL", "BS"], "Reporte de antigüedad de cartera (30/60/90+ días)"),
    "FAC-06": ("E6", "M5", ["FL", "PF"], "Muestra de 15 egresos recientes con soporte"),
    "FAC-07": ("E2", "M5", ["FL", "PF"], "Calendario/bitácora de gestión de cobranza"),
    "FAC-08": ("E3", "M5", ["DS", "BS"], "Última conciliación bancaria y listado de partidas abiertas"),
    "FAC-09": ("E1", "M5", ["PD", "DS"], "Fechas de cierre contable de los últimos 3 meses"),
    "FAC-10": ("E3", "M5", ["DS"], "Inventario de Excels usados en facturación y cierre"),
    "FAC-11": ("E4", "YN", ["FL", "PF"], "Matriz de permisos bancarios y de ERP"),
    "FAC-12": ("E6", "M5", ["PD", "FL"], "Registro de facturas en disputa abiertas"),
    # M5 OPS
    "OPS-01": ("E6", "M5", ["PD", "PF"], "Últimas 10 órdenes de servicio/proyecto recibidas"),
    "OPS-02": ("E1", "M5", ["PD", "BS"], "Reporte de revisitas / tickets reabiertos (90 días)"),
    "OPS-03": ("E5", "M5", ["FL", "BS"], "Comparativo horas/materiales estimados vs. reales (10 órdenes)"),
    "OPS-04": ("E6", "M5", ["FL", "PD"], "Muestra de 15 actas de cierre/aceptación"),
    "OPS-05": ("E5", "M5", ["FL", "PF"], "Registro de órdenes de cambio (change orders) último trimestre"),
    "OPS-06": ("E1", "M5", ["PD", "BS"], "Reporte de cumplimiento de SLA / fechas (90 días)"),
    "OPS-07": ("E6", "M5", ["PF", "PD"], "Matriz de severidad/prioridad o cola de despacho"),
    "OPS-08": ("E1", "M5", ["PD", "PF"], "Planilla de programación semanal vs. capacidad real"),
    "OPS-09": ("E2", "M5", ["PD", "PF"], "Muestra de 10 checklists de calidad completados"),
    "OPS-10": ("E3", "M5", ["DS", "PD"], "Inventario de canales de entrada de tickets/órdenes"),
    "OPS-11": ("E4", "M5", ["PF"], "Distribución de tickets/órdenes por técnico (90 días)"),
    "OPS-12": ("E2", "YN", ["BS", "PD"], "Reporte de envejecimiento de backlog abierto"),
    # M6 TI
    "TI-01": ("E3", "M5", ["DS", "PF"], "Permisos de creación de maestros en ERP/CRM"),
    "TI-02": ("E3", "M5", ["DS", "BS"], "Auditoría rápida de duplicados en exportaciones maestras"),
    "TI-03": ("E6", "M5", ["DS", "BS"], "Inventario de herramientas y Excels críticos por área"),
    "TI-04": ("E3", "M5", ["DS", "PD"], "Diagrama real de integraciones y logs de error"),
    "TI-05": ("E2", "YN", ["DS", "PF"], "Listado de usuarios/roles y estado de MFA"),
    "TI-06": ("E2", "M5", ["DS"], "Último reporte de prueba de restauración"),
    "TI-07": ("E3", "YN", ["DS", "FL"], "Captura de audit log de cambios de precio/inventario"),
    "TI-08": ("E4", "M5", ["PF", "DS"], "Checklist de offboarding y cuentas activas de ex-empleados"),
    "TI-09": ("E1", "M5", ["PF", "BS"], "Log de tickets de soporte interno (últimos 60 días)"),
    "TI-10": ("E3", "YN", ["DS"], "Prueba de exportación de datos del sistema principal"),
    # M7 STD (PRD-002 Gate)
    "STD-01": ("E4", "YN", ["PF"], "Carta/correo de designación de sponsor y dueño de proceso"),
    "STD-02": ("E2", "YN", ["BS"], "Reporte TPL-TEC-008 o evidencia primaria verificada"),
    "STD-03": ("E2", "M5", ["PD", "PF"], "Muestra de SOPs vigentes del área"),
    "STD-04": ("E4", "M5", ["PF"], "Matriz RACI actual (si existe)"),
    "STD-05": ("E2", "M5", ["PD"], "Checklists de control en proceso"),
    "STD-06": ("E3", "M5", ["DS"], "Enlace/estructura del repositorio documental del cliente"),
    "STD-07": ("E4", "YN", ["PF"], "Confirmación escrita de disponibilidad del equipo"),
    "STD-08": ("E2", "YN", ["PD"], "Borrador de alcance/exclusiones revisado"),
    "STD-09": ("E1", "M5", ["PD"], "Mapa de alcance propuesto"),
    "STD-10": ("E2", "M5", ["PF"], "Acuerdo de gobernanza post-handover"),
}

CONTRADICTION_PAIRS: list[tuple[str, str, str, str, str]] = [
    ("CP-01", "VEN-03", "BOD-01", "Ventas afirma entregar órdenes completas vs. Bodega reporta rechazos", "Últimas 20 órdenes de venta vs. log de devoluciones en bodega"),
    ("CP-02", "VEN-02", "BOD-03", "Ventas afirma validar stock/ATP vs. Bodega reporta doble promesa", "15 pedidos recientes con entregas parciales o backorders"),
    ("CP-03", "BOD-05", "FAC-01", "Bodega afirma reportar entregas el mismo día vs. Facturación persigue soportes", "Timestamps guía de despacho vs. fecha de factura (30 casos)"),
    ("CP-04", "VEN-04", "FAC-03", "Ventas afirma respetar precios/descuentos vs. Facturación emite notas de crédito", "Reporte de notas de crédito de últimos 90 días con causal"),
    ("CP-05", "OPS-04", "FAC-04", "Operaciones afirma cerrar con acta formal vs. Facturación reporta trabajo no facturado", "Conciliación órdenes de servicio cerradas vs. facturas (60 días)"),
    ("CP-06", "DIR-03", "TI-03", "Dirección cree que opera en ERP vs. TI reporta flujos críticos en Excel/WhatsApp", "Inventario de Excels/chats críticos fuera del ERP"),
    ("CP-07", "BOD-02", "COM-05", "Bodega afirma exactitud de stock vs. Compras hace compras de emergencia", "Últimos 2 conteos cíclicos + compras urgentes (90 días)"),
    ("CP-08", "COM-02", "FAC-06", "Compras afirma cumplir 3-way match vs. Finanzas paga sin soporte completo", "Muestra de 20 pagos a proveedores (PO + Recepción + Factura)"),
    ("CP-09", "DIR-05", "OPS-07", "Dirección afirma escalamiento claro vs. Operaciones escala todo al dueño", "Registro de escalamientos/excepciones (últimas 2 semanas)"),
    ("CP-10", "VEN-06", "OPS-01", "Ventas afirma handoff técnico completo vs. Operaciones recibe alcance ambiguo", "Últimos 10 handoffs comerciales vs. cambios de alcance"),
]

M5_MAP = {"A": 4, "B": 3, "C": 2, "D": 1, "E": 0}
YN_MAP = {"SI": 4, "SÍ": 4, "YES": 4, "TRUE": 4, "1": 4, "NO": 0, "FALSE": 0, "0": 0}


def parse_answer(qid: str, raw: Any, lang: str = "en") -> tuple[int, str]:
    """Deterministically normalize closed responses (M5 or YN) to (score 0..4, initial evidence state)."""
    lang = _normalize_lang(lang)
    _, q_type, _, _ = QUESTIONS[qid]
    val = str(raw).strip().upper()
    if q_type == "M5":
        if val not in M5_MAP:
            raise ValueError(f"{qid}: invalid answer '{raw}' (expected A/B/C/D/E)")
        score = M5_MAP[val]
        if lang == "es":
            ev_state = "NO_VERIFICADO" if val == "E" else "REPORTADO"
        else:
            ev_state = "UNVERIFIED" if val == "E" else "REPORTED"
        return score, ev_state
    if val not in YN_MAP:
        raise ValueError(f"{qid}: invalid answer '{raw}' (expected YES/NO or SI/NO)")
    return YN_MAP[val], ("REPORTADO" if lang == "es" else "REPORTED")


def maturity_band(score_pct: float, lang: str = "en") -> str:
    if _normalize_lang(lang) == "es":
        if score_pct >= 85.0:
            return "Nivel 5 · Optimizado"
        if score_pct >= 70.0:
            return "Nivel 4 · Gestionado"
        if score_pct >= 55.0:
            return "Nivel 3 · Fricción Estructural"
        if score_pct >= 35.0:
            return "Nivel 2 · Reactivo con Fugas Activas"
        return "Nivel 1 · Caótico / Riesgo Crítico"
    if score_pct >= 85.0:
        return "Level 5 · Optimized"
    if score_pct >= 70.0:
        return "Level 4 · Managed"
    if score_pct >= 55.0:
        return "Level 3 · Structural Friction"
    if score_pct >= 35.0:
        return "Level 2 · Reactive with Active Leakage"
    return "Level 1 · Chaotic / Critical Risk"


def evaluate(payload: dict[str, Any], lang: str | None = None) -> dict[str, Any]:
    lang = _normalize_lang(lang or payload.get("lang"))
    en_cat = _load_en_catalog() if lang == "en" else None
    mod_names = en_cat["modules"] if en_cat else MODULE_NAMES
    responses: dict[str, Any] = payload.get("responses") or {}
    evidence_states: dict[str, str] = payload.get("evidence_states") or {}
    if not responses:
        raise ValueError("Input payload contains no 'responses' dictionary.")

    unknown = sorted(set(responses.keys()) - set(QUESTIONS.keys()))
    if unknown:
        raise ValueError(f"Unknown question ID(s): {', '.join(unknown)}")

    parsed: dict[str, dict[str, Any]] = {}
    axis_buckets: dict[str, list[int]] = {k: [] for k in AXIS_NAMES}
    module_buckets: dict[str, list[int]] = {}
    failure_counts: dict[str, int] = {"BS": 0, "PF": 0, "PD": 0, "DS": 0, "FL": 0}
    artifacts_needed: list[dict[str, Any]] = []

    for qid, raw in sorted(responses.items()):
        score, ev_state = parse_answer(qid, raw, lang=lang)
        override = str(evidence_states.get(qid, "")).strip().upper()
        if override in EVIDENCE_OVERRIDES:
            ev_state = override
            if override in ("OBSERVED_CONTRADICTED", "OBSERVADO_CONTRADICHO"):
                score = min(score, 1)
            elif override in ("UNVERIFIED_TIMEOUT", "NO_VERIFICADO_PLAZO_VENCIDO"):
                score = 0

        axis, q_type, tags, es_artifact = QUESTIONS[qid]
        artifact = en_cat["questions"][qid]["artifact"] if en_cat else es_artifact
        mod = qid.split("-")[0]
        parsed[qid] = {
            "raw": str(raw).strip().upper(),
            "score": score,
            "axis": axis,
            "module": mod,
            "type": q_type,
            "evidence_state": ev_state,
            "tags": tags,
        }
        axis_buckets[axis].append(score)
        module_buckets.setdefault(mod, []).append(score)

        if score <= 1:
            for t in tags:
                failure_counts[t] = failure_counts.get(t, 0) + 1
            if ev_state in ("UNVERIFIED", "UNVERIFIED_TIMEOUT", "NO_VERIFICADO", "NO_VERIFICADO_PLAZO_VENCIDO") and "BS" not in tags:
                failure_counts["BS"] += 1
            prio = ("CRÍTICA" if score == 0 else "ALTA") if lang == "es" else ("CRITICAL" if score == 0 else "HIGH")
            artifacts_needed.append({
                "qid": qid,
                "module": mod,
                "score": score,
                "evidence_state": ev_state,
                "tags": tags,
                "artifact": artifact,
                "priority": prio,
            })

    axis_scores: dict[str, float] = {}
    weighted_num = 0.0
    weighted_den = 0.0
    for ax, vals in axis_buckets.items():
        if vals:
            pct = round(100.0 * sum(vals) / (4.0 * len(vals)), 1)
            axis_scores[ax] = pct
            weighted_num += AXIS_WEIGHTS[ax] * pct
            weighted_den += AXIS_WEIGHTS[ax]

    ohi = round(weighted_num / weighted_den, 1) if weighted_den > 0 else 0.0

    module_scores: dict[str, dict[str, Any]] = {}
    for mod, vals in sorted(module_buckets.items()):
        pct = round(100.0 * sum(vals) / (4.0 * len(vals)), 1)
        reds = sum(1 for v in vals if v <= 1)
        module_scores[mod] = {
            "name": mod_names.get(mod, mod),
            "answered": len(vals),
            "score_pct": pct,
            "band": maturity_band(pct, lang=lang),
            "critical_items": reds,
        }

    contradictions: list[dict[str, Any]] = []
    en_cp_map = {c["id"]: c for c in en_cat["contradictions"]} if en_cat else {}
    for cpid, q_up, q_dn, es_desc, es_art in CONTRADICTION_PAIRS:
        if q_up in parsed and q_dn in parsed:
            s_up = parsed[q_up]["score"]
            s_dn = parsed[q_dn]["score"]
            delta = abs(s_up - s_dn)
            if delta >= 2:
                desc = en_cp_map[cpid]["desc"] if en_cat else es_desc
                art = en_cp_map[cpid]["artifact"] if en_cat else es_art
                contradictions.append({
                    "pair_id": cpid,
                    "upstream": f"{q_up} ({parsed[q_up]['raw']}={s_up})",
                    "downstream": f"{q_dn} ({parsed[q_dn]['raw']}={s_dn})",
                    "delta": delta,
                    "description": desc,
                    "artifact": art,
                })

    active_ops_modules = [m for m in module_scores if m != "STD"]
    n_mods = len(active_ops_modules)
    if lang == "es":
        if n_mods <= 3:
            tier_fit = "PRD-001 Focalizado (≤3 entrevistas · 1 proceso acotado · 12–20 horas)"
        elif n_mods <= 6:
            tier_fit = "PRD-001 Departamental (≤6 entrevistas · ≤4 procesos · 24–40 horas)"
        else:
            tier_fit = "PRD-001 Empresarial (alcance por fases)"
    else:
        if n_mods <= 3:
            tier_fit = "PRD-001 Focused (≤3 interviews · 1 bounded process · 12–20 hours)"
        elif n_mods <= 6:
            tier_fit = "PRD-001 Department (≤6 interviews · ≤4 processes · 24–40 hours)"
        else:
            tier_fit = "PRD-001 Enterprise (phased custom scope)"

    prd002_ready = (
        "STD" in module_scores
        and parsed.get("STD-01", {}).get("score", 0) == 4
        and parsed.get("STD-02", {}).get("score", 0) == 4
        and parsed.get("STD-07", {}).get("score", 0) == 4
        and parsed.get("STD-08", {}).get("score", 0) == 4
    )

    return {
        "lang": lang,
        "case_id": payload.get("case_id", "CASE-001" if lang == "en" else "CASO-001"),
        "workflow_boundary": payload.get("workflow_boundary", "Unspecified" if lang == "en" else "Sin especificar"),
        "total_answered": len(parsed),
        "ohi_score": ohi,
        "maturity_band": maturity_band(ohi, lang=lang),
        "axis_scores": axis_scores,
        "module_scores": module_scores,
        "failure_taxonomy": failure_counts,
        "contradictions": contradictions,
        "artifacts_needed": artifacts_needed,
        "com002_tier_routing": tier_fit,
        "prd002_gate_passed": prd002_ready,
    }


def load_full_catalog(lang: str = "en", md_path: Path | None = None) -> dict[str, Any]:
    """Load the complete 88-question catalog in pure Executive English (default) or pure Executive Spanish."""
    lang = _normalize_lang(lang)
    if lang == "en":
        en = _load_en_catalog()
        q_list: list[dict[str, Any]] = []
        for qid, (axis, q_type, tags, _) in QUESTIONS.items():
            entry = en["questions"][qid]
            mod = qid.split("-")[0]
            if q_type == "YN":
                opts = [
                    {"code": "YES", "score": 4, "label": entry["opts"][0]},
                    {"code": "NO", "score": 0, "label": entry["opts"][1]},
                ]
            else:
                codes = ["A", "B", "C", "D", "E"]
                opts = [{"code": c, "score": M5_MAP[c], "label": entry["opts"][i]} for i, c in enumerate(codes)]
            q_list.append({
                "id": qid,
                "module": mod,
                "axis": axis,
                "type": q_type,
                "text": entry["text"],
                "options": opts,
                "tags": tags,
                "artifact": entry["artifact"],
            })
        return {
            "lang": "en",
            "axes": en["axes"],
            "weights": AXIS_WEIGHTS,
            "modules": en["modules"],
            "taxonomy": en["taxonomy"],
            "questions": q_list,
            "contradictions": en["contradictions"],
        }

    target = md_path or (Path(__file__).resolve().parent.parent.parent / "drafts" / "meta1_linear_triage_questionnaire.md")
    md_text = target.read_text(encoding="utf-8")
    row_re = re.compile(
        r"^\|\s*\*\*([A-Z]{2,3}-\d{2})\*\*\s*\|\s*(E\d)\s*\|\s*(M5|S/N)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|$",
        re.MULTILINE,
    )
    questions_list: list[dict[str, Any]] = []
    for m in row_re.finditer(md_text):
        qid, axis, qtype, qtext, opts_raw, _, _ = [x.strip() for x in m.groups()]
        if qid not in QUESTIONS:
            continue
        mod = qid.split("-")[0]
        norm_type = "YN" if qtype == "S/N" else "M5"
        opts = []
        if norm_type == "YN":
            opts = [
                {"code": "SI", "score": 4, "label": "Sí — Control operativo activo y verificable"},
                {"code": "NO", "score": 0, "label": "No — Ausencia de control formal"},
            ]
        else:
            for p in [x.strip() for x in opts_raw.split("·")]:
                om = re.match(r"^\*\*([A-E])\)\*\*\s*(.+)$", p)
                if om:
                    code, lbl = om.group(1), om.group(2).strip()
                    opts.append({"code": code, "score": M5_MAP[code], "label": lbl})
        _, _, tags, eng_artifact = QUESTIONS[qid]
        questions_list.append({
            "id": qid,
            "module": mod,
            "axis": axis,
            "type": norm_type,
            "text": qtext.replace("**", "").replace("*", ""),
            "options": opts,
            "tags": tags,
            "artifact": eng_artifact,
        })
    return {
        "lang": "es",
        "axes": AXIS_NAMES,
        "weights": AXIS_WEIGHTS,
        "modules": MODULE_NAMES,
        "taxonomy": TAXONOMY_NAMES,
        "questions": questions_list,
        "contradictions": [
            {"id": c[0], "up": c[1], "dn": c[2], "desc": c[3], "artifact": c[4]}
            for c in CONTRADICTION_PAIRS
        ],
    }


def render_markdown(res: dict[str, Any]) -> str:
    lines = [
        f"# GOFE v1.0 — Reporte Forense Operativo (`{res['case_id']}`)",
        "",
        f"- **Alcance evaluado:** {res['workflow_boundary']}",
        f"- **Preguntas respondidas:** `{res['total_answered']}` (todas iniciadas en `REPORTED` / `UNVERIFIED` hasta verificación documental en `TPL-TEC-001`)",
        f"- **Operational Health Index (OHI):** **`{res['ohi_score']} / 100`** — **{res['maturity_band']}**",
        f"- **Enrutamiento `COM-002`:** {res['com002_tier_routing']}",
        f"- **Compuerta `PRD-002` (Estandarización):** `{'LISTO' if res['prd002_gate_passed'] else 'BLOQUEADO (requiere PRD-001 o cierre de compuertas STD-01/02/07/08)'}`",
        "",
        "## 1. Radar de 6 Ejes de Ingeniería Operativa",
        "| Eje | Peso | Puntaje |",
        "|---|---:|---:|",
    ]
    for ax, pct in res["axis_scores"].items():
        lines.append(f"| {AXIS_NAMES[ax]} | {int(AXIS_WEIGHTS[ax]*100)}% | **{pct}%** |")

    lines += [
        "",
        "## 2. Mapa de Calor por Área",
        "| Área | Respondidas | Salud (%) | Banda de Madurez | Críticos (≤1 pt) |",
        "|---|---:|---:|---|---:|",
    ]
    for _, info in res["module_scores"].items():
        lines.append(f"| {info['name']} | {info['answered']} | **{info['score_pct']}%** | {info['band']} | {info['critical_items']} |")

    lines += [
        "",
        "## 3. Matriz de Contradicciones entre Áreas (`|Δ| >= 2`)",
    ]
    if res["contradictions"]:
        lines += [
            "| Par | Origen (Upstream) | Receptora (Downstream) | Δ | Hallazgo | Artefacto Forense (`TPL-TEC-001`) |",
            "|---|---|---|---:|---|---|",
        ]
        for c in res["contradictions"]:
            lines.append(f"| **{c['pair_id']}** | `{c['upstream']}` | `{c['downstream']}` | `{c['delta']}` | {c['description']} | {c['artifact']} |")
    else:
        lines.append("- Sin contradicciones `|Δ| >= 2` detectadas entre los módulos evaluados.")

    ft = res["failure_taxonomy"]
    lines += [
        "",
        "## 4. Taxonomía de Fallas (Ítems ≤ 1 pt)",
        f"- **`[BS]` Puntos Ciegos (Blind Spots):** `{ft['BS']}`",
        f"- **`[PF]` Fallas de Personal / Propiedad:** `{ft['PF']}`",
        f"- **`[PD]` Defectos de Proceso / Flujo:** `{ft['PD']}`",
        f"- **`[DS]` Rupturas de Datos / Shadow IT:** `{ft['DS']}`",
        f"- **`[FL]` Fugas Financieras (COPQ / DSO / Margen):** `{ft['FL']}`",
        "",
        "## 5. Lista Automática de Artefactos Forenses (`TPL-TEC-001`: `REPORTED/UNVERIFIED` → `OBSERVED`)",
        "| Prioridad | ID | Estado Inicial | Etiquetas | Artefacto Primario a Solicitar |",
        "|---|---|---|---|---|",
    ]
    for a in res["artifacts_needed"]:
        tags_str = " ".join(f"`[{t}]`" for t in a["tags"])
        lines.append(f"| **{a['priority']}** | `{a['qid']}` | `{a['evidence_state']}` | {tags_str} | {a['artifact']} |")

    return "\n".join(lines) + "\n"


def render_client_report_tpl_tec_008(res: dict[str, Any], lang: str | None = None) -> str:
    """Generate the client-facing Operational Assessment Report (TPL-TEC-008) in pure Executive English (default) or pure Spanish."""
    lang = _normalize_lang(lang or res.get("lang"))
    today = date.today().isoformat()
    ft = res["failure_taxonomy"]

    if lang == "en":
        en = _load_en_catalog()
        lines = [
            "# Galdraz · Solutions Engineering — Operational Assessment Report (`TPL-TEC-008`)",
            "",
            f"- **Case Reference:** `{res['case_id']}` | **Date:** `{today}`",
            f"- **Evaluated Workflow Boundary:** {res['workflow_boundary']}",
            "- **Document Status:** Operational Engineering Diagnostic (Not a formal financial, legal, tax, or regulatory compliance audit).",
            "",
            "---",
            "",
            "## 1. Executive Summary",
            f"- **Operational Health Index (OHI):** **`{res['ohi_score']} / 100`** — **{res['maturity_band']}**",
            f"- **Closed Controls Evaluated:** `{res['total_answered']}` indicators across `{len(res['module_scores'])}` operational area(s).",
            f"- **Cross-Area Handoff Contradictions Detected (`|Δ| ≥ 2`):** `{len(res['contradictions'])}`",
            f"- **Structural Risk Profile:** `{ft['PD']}` process and flow defects, `{ft['FL']}` financial leakage signals, `{ft['DS']}` data and shadow-IT breaks, `{ft['BS']}` measurement blind spots, and `{ft['PF']}` ownership and people gaps.",
            "",
            "> **Evidence Discipline (`TPL-TEC-001`):** Every interview response starts as `REPORTED` (or `UNVERIFIED` when no measurement exists) and upgrades to `OBSERVED_CONFIRMED` only upon inspection of a primary supporting artifact.",
            "",
            "## 2. Six-Axis Operational Engineering Profile",
            "| Engineering Axis | Score (%) | Status |",
            "|---|---:|---|",
        ]
        for ax, pct in res["axis_scores"].items():
            status = "Critical" if pct < 35 else ("High Friction" if pct < 55 else ("Stabilizing" if pct < 70 else "Healthy"))
            lines.append(f"| {en['axes'][ax]} | **{pct}%** | {status} |")
        lines += [
            "",
            "## 3. Operational Area Heatmap",
            "| Operational Area | Indicators | Health (%) | Maturity Level | Critical Flags (≤1 pt) |",
            "|---|---:|---:|---|---:|",
        ]
        for _, info in res["module_scores"].items():
            lines.append(f"| {info['name']} | {info['answered']} | **{info['score_pct']}%** | {info['band']} | {info['critical_items']} |")
        lines += ["", "## 4. Cross-Area Handoff Findings (Upstream vs. Downstream Contradictions)"]
        if res["contradictions"]:
            lines += [
                "| Ref | Upstream Area | Downstream Area | Gap (Δ) | Operational Breakdown | Verification Artifact (`TPL-TEC-001`) |",
                "|---|---|---|---:|---|---|",
            ]
            for c in res["contradictions"]:
                lines.append(f"| **{c['pair_id']}** | `{c['upstream']}` | `{c['downstream']}` | `{c['delta']}` | {c['description']} | {c['artifact']} |")
        else:
            lines.append("- No cross-area contradictions (`|Δ| ≥ 2`) were detected within the evaluated boundary.")
        lines += [
            "",
            "## 5. Prioritized Findings & Verification Artifacts Register",
            "| Priority | Code | Evidence Grade | Category | Primary Verification Artifact (`TPL-TEC-001`) |",
            "|---|---|---|---|---|",
        ]
        for a in res["artifacts_needed"]:
            tags_str = ", ".join(en["taxonomy"].get(t, t) for t in a["tags"])
            lines.append(f"| **{a['priority']}** | `{a['qid']}` | `{a['evidence_state']}` | {tags_str} | {a['artifact']} |")
        lines += [
            "",
            "## 6. Sequenced Improvement Roadmap",
            "1. **Immediate (Days 1–7 · Evidence Lock):** Verify all `CRITICAL` and contradiction artifacts listed in Sections 4–5 to promote findings to `OBSERVED_CONFIRMED`.",
            "2. **Near Term (Days 8–30 · Handoff & Control Stabilization):** Formalize inter-department input/output contracts, assign one accountable owner per workflow, and eliminate unmeasured blind spots (`E = 0`).",
            "3. **Next Phase (Separately Scoped · Operational Standardization `PRD-002`):** Once root causes are verified and a Process Owner is designated, standardize target workflows, SOPs, RACI matrices, checklists, and team handover training.",
            "",
            "## 7. Scope Boundaries, Exclusions & Acceptance",
            "- **Included:** Current-state diagnostic within the agreed boundary, evidence-linked findings register, prioritized roadmap, sponsor readout, and **one factual correction round**.",
            "- **Excluded:** Implementation of recommendations, full SOP authoring, ERP/CRM procurement, configuration or migration, formal legal/tax/regulatory audit opinions, and guaranteed financial savings.",
            "- **Delivery Acceptance:** Client Sponsor: `[                    ]` | Process Owner: `[                    ]` | Date: `[YYYY-MM-DD]` | Factual Corrections Closed: `[Yes / No]`",
        ]
        return "\n".join(lines) + "\n"

    lines = [
        "# Galdraz · Ingeniería de Soluciones — Informe de Evaluación Operativa (`TPL-TEC-008`)",
        "",
        f"- **Referencia del caso:** `{res['case_id']}` | **Fecha:** `{today}`",
        f"- **Frontera del flujo evaluado:** {res['workflow_boundary']}",
        "- **Naturaleza del documento:** Diagnóstico operativo de ingeniería (no constituye auditoría financiera, legal, fiscal ni de certificación regulatoria).",
        "",
        "---",
        "",
        "## 1. Resumen Ejecutivo",
        f"- **Índice de Salud Operativa (ISO):** **`{res['ohi_score']} / 100`** — **{res['maturity_band']}**",
        f"- **Controles cerrados evaluados:** `{res['total_answered']}` indicadores en `{len(res['module_scores'])}` área(s) operativa(s).",
        f"- **Contradicciones interáreas detectadas (`|Δ| ≥ 2`):** `{len(res['contradictions'])}`",
        f"- **Perfil estructural de hallazgos:** `{ft['PD']}` defectos de proceso y flujo, `{ft['FL']}` señales de fuga financiera, `{ft['DS']}` rupturas de datos y sistemas paralelos, `{ft['BS']}` puntos ciegos de medición y `{ft['PF']}` brechas de propiedad y capital humano.",
        "",
        "> **Disciplina probatoria (`TPL-TEC-001`):** Toda respuesta recabada en entrevista inicia en estado `REPORTADO` (o `NO_VERIFICADO` cuando no existe medición) y asciende a `OBSERVADO_CONFIRMADO` únicamente tras la revisión de un soporte documental primario.",
        "",
        "## 2. Perfil de Ingeniería Operativa en Seis Ejes",
        "| Eje de Ingeniería | Puntaje (%) | Situación |",
        "|---|---:|---|",
    ]
    for ax, pct in res["axis_scores"].items():
        status = "Crítico" if pct < 35 else ("Fricción Alta" if pct < 55 else ("En Estabilización" if pct < 70 else "Saludable"))
        lines.append(f"| {AXIS_NAMES[ax]} | **{pct}%** | {status} |")
    lines += [
        "",
        "## 3. Mapa de Calor por Área Operativa",
        "| Área Operativa | Indicadores | Salud (%) | Nivel de Madurez | Hallazgos Críticos (≤1 pt) |",
        "|---|---:|---:|---|---:|",
    ]
    for _, info in res["module_scores"].items():
        lines.append(f"| {info['name']} | {info['answered']} | **{info['score_pct']}%** | {info['band']} | {info['critical_items']} |")
    lines += ["", "## 4. Hallazgos en Traspasos Interáreas (Contradicciones Origen vs. Destino)"]
    if res["contradictions"]:
        lines += [
            "| Ref. | Área Origen | Área Receptora | Brecha (Δ) | Ruptura Operativa Detectada | Soporte de Verificación (`TPL-TEC-001`) |",
            "|---|---|---|---:|---|---|",
        ]
        for c in res["contradictions"]:
            lines.append(f"| **{c['pair_id']}** | `{c['upstream']}` | `{c['downstream']}` | `{c['delta']}` | {c['description']} | {c['artifact']} |")
    else:
        lines.append("- No se detectaron contradicciones interáreas (`|Δ| ≥ 2`) dentro de la frontera evaluada.")
    lines += [
        "",
        "## 5. Registro Priorizado de Hallazgos y Soportes a Verificar",
        "| Prioridad | Código | Estado Probatorio | Clasificación | Soporte Documental Primario (`TPL-TEC-001`) |",
        "|---|---|---|---|---|",
    ]
    for a in res["artifacts_needed"]:
        tags_str = ", ".join(TAXONOMY_NAMES.get(t, t) for t in a["tags"])
        lines.append(f"| **{a['priority']}** | `{a['qid']}` | `{a['evidence_state']}` | {tags_str} | {a['artifact']} |")
    lines += [
        "",
        "## 6. Hoja de Ruta Priorizada (Secuenciada)",
        "1. **Corto plazo (Días 1–7 · Cierre probatorio):** Verificar los soportes marcados con prioridad `CRÍTICA` y los pares de contradicción de las secciones 4 y 5 para consolidar cada hallazgo en estado `OBSERVADO_CONFIRMADO`.",
        "2. **Mediano plazo (Días 8–30 · Estabilización de traspasos y controles duros):** Formalizar contratos de entrada/salida entre áreas, asignar un único responsable por flujo y eliminar los puntos ciegos sin medición (`E = 0`).",
        "3. **Fase siguiente (Cotizada por separado · Estandarización Operativa `PRD-002`):** Una vez verificadas las causas raíz y designado el dueño del proceso, documentar el flujo objetivo, procedimientos operativos estándar, matriz de responsabilidades, listas de verificación y capacitación del equipo.",
        "",
        "## 7. Fronteras de Alcance, Exclusiones y Aceptación",
        "- **Incluido:** Diagnóstico del flujo dentro de la frontera acordada, registro de hallazgos trazables a evidencia, plan de acción priorizado, presentación ejecutiva y **una ronda de corrección factual**.",
        "- **Excluido:** Implementación de recomendaciones, redacción de manuales completos de procedimientos, compra/configuración/migración de software ERP o CRM, dictámenes legales, contables o regulatorios y garantía de ahorros financieros.",
        "- **Conformidad de entrega:** Patrocinador del cliente: `[                    ]` | Dueño del proceso: `[                    ]` | Fecha: `[AAAA-MM-DD]` | Correcciones factuales cerradas: `[Sí / No]`",
    ]
    return "\n".join(lines) + "\n"


def export_csv_template(out_path: Path, modules: list[str] | None = None) -> None:
    """Export a ready-to-import CSV capture sheet for Google Sheets / Excel."""
    selected = {m.upper() for m in modules} if modules else set(MODULE_NAMES.keys())
    with out_path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["Question_ID", "Module", "Axis", "Input_Type", "Allowed_Values", "Answer", "Evidence_Ref_Optional", "Verification_Artifact"])
        for qid, (axis, q_type, _, artifact) in QUESTIONS.items():
            mod = qid.split("-")[0]
            if mod not in selected:
                continue
            allowed = "A / B / C / D / E (E=No se mide)" if q_type == "M5" else "SI / NO"
            w.writerow([qid, MODULE_NAMES.get(mod, mod), axis, q_type, allowed, "", "", artifact])


def load_input(path: Path, case_id: str | None = None, boundary: str | None = None) -> dict[str, Any]:
    if path.suffix.lower() == ".csv":
        responses: dict[str, str] = {}
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                qid = (row.get("Question_ID") or "").strip().upper()
                ans = (row.get("Answer") or "").strip().upper()
                if qid and ans:
                    responses[qid] = ans
        return {
            "case_id": case_id or path.stem,
            "workflow_boundary": boundary or f"CSV Capture ({path.name})",
            "responses": responses,
        }
    return json.loads(path.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Galdraz Operational Forensics Engine (GOFE v1.0)")
    p.add_argument("input_file", nargs="?", default=None, help="Path to closed-response JSON or CSV file")
    p.add_argument("--export-csv", default=None, help="Export blank capture CSV template for Google Sheets / Excel")
    p.add_argument("--modules", nargs="*", default=None, help="Optional module filter for --export-csv (e.g. VEN BOD FAC)")
    p.add_argument("--case-id", default=None, help="Optional case ID override when loading CSV")
    p.add_argument("--boundary", default=None, help="Optional workflow boundary override when loading CSV")
    p.add_argument("--md-out", default=None, help="Optional path to write internal forensic Markdown report")
    p.add_argument("--client-md-out", default=None, help="Optional path to write client-facing TPL-TEC-008 report (zero internal economics)")
    p.add_argument("--json-out", default=None, help="Optional path to write JSON summary")
    args = p.parse_args(argv)

    if args.export_csv:
        out = Path(args.export_csv)
        export_csv_template(out, modules=args.modules)
        print(f"Exported capture template: {out}")
        if not args.input_file:
            return 0

    if not args.input_file:
        p.error("Provide an input_file (JSON or CSV) or use --export-csv.")

    data = load_input(Path(args.input_file), case_id=args.case_id, boundary=args.boundary)
    res = evaluate(data)
    md = render_markdown(res)
    if args.md_out:
        Path(args.md_out).write_text(md, encoding="utf-8")
    if args.client_md_out:
        Path(args.client_md_out).write_text(render_client_report_tpl_tec_008(res), encoding="utf-8")
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
