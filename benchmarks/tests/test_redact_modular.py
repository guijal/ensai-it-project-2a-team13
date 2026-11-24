"""Tests unitaires pour le benchmark REDACT modulaire (store, reprise, multi-runs)."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from benchmarks.adapters.base_adapter import BenchmarkDocument, BenchmarkEntity
from benchmarks.redact.reporter import generate_multi_run_report, score_run
from benchmarks.redact.runner import build_detection_service, run_redact_incremental
from benchmarks.redact.store import DocumentPredictionRecord, RunStore, list_runs, make_run_id
from benchmarks.scorer import BenchmarkScorer
from src.business_object.pii_entity import PiiEntity
from src.business_object.pii_type import PiiType
from src.service.detection_service import DetectionOutcome


def _make_gold_docs() -> list[BenchmarkDocument]:
    return [
        BenchmarkDocument(
            doc_id="redact_1",
            text="Email: alice@test.fr",
            entities=[BenchmarkEntity(type="EMAIL", start=7, end=20, value="alice@test.fr")],
        ),
        BenchmarkDocument(
            doc_id="redact_2",
            text="Email: bob@test.fr",
            entities=[BenchmarkEntity(type="EMAIL", start=7, end=18, value="bob@test.fr")],
        ),
        BenchmarkDocument(
            doc_id="redact_3",
            text="Tel: 0601020304",
            entities=[BenchmarkEntity(type="TELEPHONE", start=5, end=15, value="0601020304")],
        ),
    ]


def test_make_run_id_and_store_roundtrip(tmp_path):
    assert make_run_id("regex") == "regex"
    assert make_run_id("hybrid", "qwen3/8:27b") == "hybrid__qwen3_8_27b"
    assert make_run_id("hybrid", "qwen3-8-27b", reasoning_effort="none") == "hybrid__qwen3-8-27b__no_reasoning"
    assert make_run_id("hybrid", "qwen3-8-27b", reasoning_effort="low") == "hybrid__qwen3-8-27b__reasoning_low"
    assert make_run_id("llm", "gemma4:e4b", only_disclosed=True) == "llm__gemma4_e4b__disclosed"

    store = RunStore("sample", "hybrid", "qwen3-8-27b", results_dir=tmp_path)
    store.ensure_initialized()
    store.append_record(
        DocumentPredictionRecord(
            doc_id="redact_1",
            status="error",
            latency_sec=1.0,
            detectors_used=[],
            entities=[],
            error="timeout",
        )
    )
    store.append_record(
        DocumentPredictionRecord(
            doc_id="redact_1",
            status="ok",
            latency_sec=2.5,
            detectors_used=["RegexDetector"],
            entities=[{"type": "EMAIL", "start": 7, "end": 20, "value": "alice@test.fr"}],
        )
    )

    loaded = store.load_records()
    assert len(loaded) == 1
    assert loaded["redact_1"].status == "ok"
    assert loaded["redact_1"].latency_sec == 2.5

    store.compact()
    lines = store.predictions_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1

    runs = list_runs("sample", results_dir=tmp_path)
    assert [r.run_id for r in runs] == ["hybrid__qwen3-8-27b"]


def test_runner_resume_retry_and_force(tmp_path):
    docs = _make_gold_docs()
    store = RunStore("sample", "regex", results_dir=tmp_path)

    # Pré-remplir redact_1 (ok) et redact_2 (degraded)
    store.ensure_initialized()
    store.append_record(
        DocumentPredictionRecord(
            doc_id="redact_1",
            status="ok",
            latency_sec=0.01,
            detectors_used=["RegexDetector"],
            entities=[{"type": "EMAIL", "start": 7, "end": 20, "value": "alice@test.fr"}],
        )
    )
    store.append_record(
        DocumentPredictionRecord(
            doc_id="redact_2",
            status="degraded",
            latency_sec=0.02,
            detectors_used=["RegexDetector"],
            entities=[],
            error="timeout",
        )
    )

    seen_texts: list[str] = []

    def _make_fake_service():
        svc = MagicMock()

        def _detect(text, method="regex"):
            seen_texts.append(text)
            if "0601020304" in text:
                raise ValueError("boom on doc 3")
            return DetectionOutcome(
                entities=[PiiEntity(start=7, end=18, pii_type=PiiType.EMAIL, confidence=1.0, detector="RegexDetector")],
                detectors_used=["RegexDetector"],
                is_degraded=False,
            )

        svc.detect.side_effect = _detect
        return svc

    # 1. Reprise normale : seul redact_3 doit être exécuté (redact_1 ok, redact_2 degraded ignorés)
    run_redact_incremental(store, docs, _make_fake_service, retry_failed=False)
    assert seen_texts == ["Tel: 0601020304"]
    recs = store.load_records()
    assert recs["redact_3"].status == "error"
    assert "boom on doc 3" in (recs["redact_3"].error or "")

    # 2. --retry-failed : redact_2 (degraded) et redact_3 (error) sont relancés, redact_1 (ok) reste sauté
    seen_texts.clear()
    run_redact_incremental(store, docs, _make_fake_service, retry_failed=True)
    assert seen_texts == ["Email: bob@test.fr", "Tel: 0601020304"]
    assert store.load_records()["redact_2"].status == "ok"

    # 3. --force : tout est effacé et relancé
    seen_texts.clear()
    run_redact_incremental(store, docs, _make_fake_service, force=True)
    assert len(seen_texts) == 3


def test_multi_run_scoring_and_report(tmp_path):
    gold_docs = _make_gold_docs()
    scorer = BenchmarkScorer()

    # Run 1 : regex (1/3)
    s_regex = RunStore("sample", "regex", results_dir=tmp_path)
    s_regex.ensure_initialized()
    s_regex.append_record(
        DocumentPredictionRecord(
            doc_id="redact_1",
            status="ok",
            latency_sec=0.01,
            detectors_used=["RegexDetector"],
            entities=[{"type": "EMAIL", "start": 7, "end": 20, "value": "alice@test.fr"}],
        )
    )
    score_run(s_regex, gold_docs, scorer=scorer)

    # Run 2 : hybrid__qwen3-8-27b (3/3)
    s_hyb = RunStore("sample", "hybrid", "qwen3-8-27b", results_dir=tmp_path)
    s_hyb.ensure_initialized()
    for d in gold_docs:
        ent = d.entities[0]
        s_hyb.append_record(
            DocumentPredictionRecord(
                doc_id=d.doc_id,
                status="ok",
                latency_sec=10.0,
                detectors_used=["RegexDetector", "LlmDetector"],
                entities=[{"type": ent.type, "start": ent.start, "end": ent.end, "value": ent.value}],
            )
        )

    out_md = tmp_path / "rapport.md"
    report_path, results = generate_multi_run_report(
        split="sample",
        gold_docs=gold_docs,
        results_dir=tmp_path,
        output_path=out_md,
    )
    assert report_path == out_md
    content = out_md.read_text(encoding="utf-8")
    assert "Regex Baseline" in content
    assert "qwen3-8-27b (Hybrid)" in content
    assert len(results) == 2


def test_build_detection_service_fails_fast_when_llm_unavailable(monkeypatch):
    fake_ds = MagicMock()
    fake_ds.configure_llm.return_value = {"is_available": False, "installed_models": []}
    monkeypatch.setattr("benchmarks.redact.runner.DetectionService", lambda ner_detector=None: fake_ds)

    with pytest.raises(RuntimeError, match="n'est pas joignable"):
        build_detection_service(
            method="llm",
            base_url="https://llm.lab.sspcloud.fr/api",
            model_name="qwen3-8-27b",
            api_key="key",
        )
