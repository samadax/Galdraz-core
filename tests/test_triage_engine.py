# -*- coding: utf-8 -*-
import json
import random
from pathlib import Path
import pytest
from apps.triage_v3 import triage_engine as te
from apps.triage_v3 import lead_qualifier as lq


def test_catalog_loads_all_88_questions_in_en_and_es():
    for lang in ("en", "es"):
        cat = te.load_full_catalog(lang=lang)
        assert cat["lang"] == lang
        assert len(cat["questions"]) == 88
        assert abs(sum(cat["weights"].values()) - 1.0) < 1e-9
        for q in cat["questions"]:
            assert q["id"] in te.QUESTIONS
            assert len(q["options"]) in (2, 5)


def test_boundary_all_best_and_all_worst():
    best = {qid: ("YES" if qt == "YN" else "A") for qid, (_, qt, _, _) in te.QUESTIONS.items()}
    worst = {qid: ("NO" if qt == "YN" else "E") for qid, (_, qt, _, _) in te.QUESTIONS.items()}
    r_best = te.evaluate({"case_id": "MAX", "responses": best}, lang="en")
    r_worst = te.evaluate({"case_id": "MIN", "responses": worst}, lang="en")
    assert r_best["ohi_score"] == 100.0
    assert r_worst["ohi_score"] == 0.0
    assert len(r_best["contradictions"]) == 0
    assert len(r_best["artifacts_needed"]) == 0


def test_evidence_override_downgrades_inflated_score():
    base = te.evaluate({"case_id": "EV1", "responses": {"VEN-03": "A", "BOD-01": "D"}}, lang="en")
    downgraded = te.evaluate({
        "case_id": "EV1",
        "responses": {"VEN-03": "A", "BOD-01": "D"},
        "evidence_states": {"VEN-03": "OBSERVED_CONTRADICTED"},
    }, lang="en")
    assert len(base["contradictions"]) == 1
    assert downgraded["ohi_score"] < base["ohi_score"]
    assert len(downgraded["contradictions"]) == 0


def test_client_reports_pure_en_and_pure_es():
    sample_path = Path(__file__).resolve().parent.parent / "apps" / "triage_v3" / "sample_order_to_dispatch_triage.json"
    data = json.loads(sample_path.read_text(encoding="utf-8"))

    res_en = te.evaluate(data, lang="en")
    rep_en = te.render_client_report_tpl_tec_008(res_en, lang="en")
    assert res_en["ohi_score"] == 30.1
    assert len(res_en["contradictions"]) == 4
    for forbidden in ("Resumen Ejecutivo", "Mapa de Calor"):
        assert forbidden not in rep_en

    res_es = te.evaluate(data, lang="es")
    rep_es = te.render_client_report_tpl_tec_008(res_es, lang="es")
    for forbidden in ("Operational Health Index", "Executive Summary"):
        assert forbidden not in rep_es


def test_invalid_answer_raises():
    with pytest.raises(ValueError):
        te.evaluate({"responses": {"VEN-01": "Z"}}, lang="en")


def test_fuzz_50_randomized_messy_datasets():
    """Fuzz-test GOFE v1.0 across 50 randomized partial/contradictory datasets (EN & ES)."""
    rng = random.Random(2026)
    all_qids = list(te.QUESTIONS.keys())
    for i in range(50):
        lang = "en" if i % 2 == 0 else "es"
        k = rng.randint(5, len(all_qids))
        chosen = rng.sample(all_qids, k)
        responses = {}
        ev_overrides = {}
        for qid in chosen:
            _, qtype, _, _ = te.QUESTIONS[qid]
            if qtype == "YN":
                responses[qid] = rng.choice(["YES", "NO"] if lang == "en" else ["SI", "NO"])
            else:
                responses[qid] = rng.choice(["A", "B", "C", "D", "E"])
            if rng.random() < 0.15:
                ev_overrides[qid] = rng.choice(["OBSERVED_CONFIRMED", "OBSERVED_CONTRADICTED", "UNVERIFIED_TIMEOUT"])
        res = te.evaluate({"case_id": f"FUZZ-{i:02d}", "responses": responses, "evidence_states": ev_overrides}, lang=lang)
        assert 0.0 <= res["ohi_score"] <= 100.0
        assert res["total_answered"] == k
        rep = te.render_client_report_tpl_tec_008(res, lang=lang)
        assert len(rep) > 50


def test_lead_qualifier_hard_stops_and_scoring():
    good = {
        "lead_id": "L-01", "company": "Nordic Dist AB", "country": "SE", "employees": 45,
        "scores": {k: 4 for k in lq.WEIGHTS},
        "hard_stops": {k: "YES" for k in lq.HARD_STOPS},
    }
    blocked = {**good, "lead_id": "L-02", "hard_stops": {**good["hard_stops"], "has_named_sponsor": "NO"}}
    unverified = {**good, "lead_id": "L-03", "hard_stops": {}}
    r_good = lq.qualify_lead(good)
    r_blocked = lq.qualify_lead(blocked)
    r_unv = lq.qualify_lead(unverified)
    assert r_good["score"] == 80.0 and r_good["decision"] == "QUALIFIED"
    assert r_blocked["decision"] == "BLOCKED_HARD_STOP"
    assert "has_named_sponsor" in r_blocked["failed_hard_stops"]
    assert r_unv["decision"] == "PENDING_VERIFICATION"
    assert len(r_unv["unverified_hard_stops"]) == 5
