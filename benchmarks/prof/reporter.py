"""
Scoring découplé et génération de rapports comparatifs multi-runs pour le Corpus Enseignant.

Réutilise le stockage incrémental `RunStore` (JSONL) et les fonctions d'analyse
du corpus enseignant (`analyze_negative_documents`, `analyze_adversarial_robustness`).
"""
from __future__ import annotations

import logging
from pathlib import Path
import time
from typing import Any

from benchmarks.adapters.base_adapter import BenchmarkDocument
from benchmarks.adapters.prof_adapter import ProfCorpusAdapter
from benchmarks.markdown_reporter import (
    C12_TYPES,
    C3_TYPES,
    compute_latency_stats,
    generate_prof_markdown_report,
)
from benchmarks.redact.store import RunStore, format_run_label, list_runs
from benchmarks.run_prof_benchmark import (
    analyze_adversarial_robustness,
    analyze_negative_documents,
)
from benchmarks.scorer import BenchmarkScorer

logger = logging.getLogger("benchmarks.prof.reporter")

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_PROF_RESULTS_DIR = PROJECT_ROOT / "benchmarks" / "results" / "prof"
PROF_SPLIT = "corpus"


def load_prof_corpus(
    data_dir: Path | None = None,
    limit: int | None = None,
) -> tuple[list[BenchmarkDocument], list[BenchmarkDocument], list[BenchmarkDocument]]:
    """Charge `(gold_docs_c12, gold_docs_c3, gold_docs_all)` du corpus enseignant."""
    base = data_dir or (PROJECT_ROOT / "data")
    docs_dir = base / "documents"
    spans_path = base / "ground_truth_spans.csv"
    manifest_path = base / "manifest_documents.csv"

    if not docs_dir.exists() or not spans_path.exists():
        raise FileNotFoundError(f"Données du corpus enseignant introuvables dans {base}")

    adapter = ProfCorpusAdapter()
    gold_c12 = adapter.load(docs_dir, spans_path, manifest_path, cercles=[1, 2], limit=limit)
    gold_c3 = adapter.load(docs_dir, spans_path, manifest_path, cercles=[3], limit=limit)
    gold_all = adapter.load(docs_dir, spans_path, manifest_path, cercles=[1, 2, 3], limit=limit)

    if limit is not None and limit > 0:
        gold_c12 = gold_c12[:limit]
        gold_c3 = gold_c3[:limit]
        gold_all = gold_all[:limit]

    return gold_c12, gold_c3, gold_all


def score_prof_run(
    store: RunStore,
    gold_docs_c12: list[BenchmarkDocument],
    gold_docs_c3: list[BenchmarkDocument],
    gold_docs_all: list[BenchmarkDocument],
    scorer: BenchmarkScorer | None = None,
) -> dict[str, Any]:
    """
    Évalue un run sauvegardé du corpus enseignant (Cercles 1-2, Cercle 3, Pureté, Adversarial)
    et sauvegarde `scores.json`.
    """
    if scorer is None:
        adapter = ProfCorpusAdapter()
        scorer = BenchmarkScorer(equivalence_groups=adapter.equivalence_groups)

    records = store.load_records()
    eval_c12: list[BenchmarkDocument] = []
    eval_c3: list[BenchmarkDocument] = []
    eval_all: list[BenchmarkDocument] = []
    pred_docs: list[BenchmarkDocument] = []
    latencies: list[float] = []
    status_counts = {"ok": 0, "degraded": 0, "error": 0}

    c12_by_id = {d.doc_id: d for d in gold_docs_c12}
    c3_by_id = {d.doc_id: d for d in gold_docs_c3}

    for gdoc in gold_docs_all:
        rec = records.get(gdoc.doc_id)
        if rec is None:
            continue
        raw_doc = rec.to_benchmark_document(gdoc.text)
        harmonized = ProfCorpusAdapter.harmonize_predictions(raw_doc.entities, gdoc.text)
        pred_docs.append(
            BenchmarkDocument(
                doc_id=gdoc.doc_id,
                text=gdoc.text,
                entities=harmonized,
                metadata=raw_doc.metadata,
            )
        )
        eval_all.append(gdoc)
        eval_c12.append(c12_by_id[gdoc.doc_id])
        eval_c3.append(c3_by_id[gdoc.doc_id])
        latencies.append(rec.latency_sec)
        status_counts[rec.status] = status_counts.get(rec.status, 0) + 1

    pred_c12 = [
        BenchmarkDocument(
            doc_id=d.doc_id,
            text=d.text,
            entities=[e for e in d.entities if e.type in C12_TYPES],
            metadata=d.metadata,
        )
        for d in pred_docs
    ]
    pred_c3 = [
        BenchmarkDocument(
            doc_id=d.doc_id,
            text=d.text,
            entities=[e for e in d.entities if e.type in C3_TYPES],
            metadata=d.metadata,
        )
        for d in pred_docs
    ]

    scores_c12 = {
        mode: scorer.evaluate(eval_c12, pred_c12, mode=mode)
        for mode in ("partial", "exact", "fuzzy")
    }
    scores_c3 = {
        mode: scorer.evaluate(eval_c3, pred_c3, mode=mode)
        for mode in ("partial", "exact", "fuzzy")
    }

    neg_analysis = analyze_negative_documents(eval_all, pred_docs)
    adv_analysis = analyze_adversarial_robustness(eval_all, pred_docs, scorer=scorer, mode="partial")

    payload: dict[str, Any] = {
        "run_id": store.run_id,
        "split": store.split,
        "method": store.method,
        "model_name": store.model_name,
        "reasoning_effort": store.reasoning_effort,
        "label": format_run_label(store.method, store.model_name, store.reasoning_effort),
        "evaluated_docs": len(eval_all),
        "total_split_docs": len(gold_docs_all),
        "status_counts": status_counts,
        "degraded_count": status_counts["degraded"] + status_counts["error"],
        "latencies": [round(lat, 4) for lat in latencies],
        "scored_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "scores": scores_c12,
        "scores_c3": scores_c3,
        "negative_analysis": neg_analysis,
        "adversarial_analysis": adv_analysis,
    }
    store.save_scores(payload)
    return payload


def print_prof_multi_run_table(results_by_model: dict[str, dict[str, Any]]) -> None:
    """Affiche en console le tableau comparatif de tous les runs du corpus enseignant."""
    print("\n" + "=" * 114)
    print("               TABLEAU COMPARATIF MULTI-RUNS — CORPUS ENSEIGNANT (Cercles 1 & 2)")
    print("=" * 114)
    print(
        f"{'Run / Modèle':<28} | {'Docs':<7} | {'Précision':<9} | {'Rappel':<8} | "
        f"{'F1-score':<8} | {'F2-score':<8} | {'Lat. Méd.':<9} | {'Dégradé':<8}"
    )
    print("-" * 114)

    for label, data in results_by_model.items():
        g = data["scores"]["partial"]["global"]
        med_lat, _ = compute_latency_stats(data.get("latencies", []))
        ev = data.get("evaluated_docs", len(data.get("latencies", [])))
        tot = data.get("total_split_docs", ev)
        deg = data.get("degraded_count", 0)
        print(
            f"{label:<28} | {f'{ev}/{tot}':<7} | {g['precision']:<9.4f} | {g['recall']:<8.4f} | "
            f"{g['f1']:<8.4f} | {g['f2']:<8.4f} | {med_lat:<7.2f}s | {f'{deg}/{ev}':<8}"
        )
    print("=" * 114)


def generate_prof_multi_run_report(
    gold_docs_c12: list[BenchmarkDocument],
    gold_docs_c3: list[BenchmarkDocument],
    gold_docs_all: list[BenchmarkDocument],
    *,
    results_dir: Path | None = None,
    run_ids: list[str] | None = None,
    rescore: bool = False,
    output_path: Path | None = None,
) -> tuple[Path, dict[str, dict[str, Any]]]:
    """Agrège les runs disponibles du corpus enseignant et génère `doc/rapport_benchmark_prof.md`."""
    stores = list_runs(PROF_SPLIT, results_dir=results_dir or DEFAULT_PROF_RESULTS_DIR)
    if run_ids:
        wanted = set(run_ids)
        stores = [s for s in stores if s.run_id in wanted]

    if not stores:
        raise ValueError("Aucun run enregistré pour le corpus enseignant.")

    adapter = ProfCorpusAdapter()
    scorer = BenchmarkScorer(equivalence_groups=adapter.equivalence_groups)
    stores.sort(key=lambda s: (0 if s.method == "regex" else 1 if s.method == "ner" else 2, s.run_id))

    results_c12: dict[str, dict[str, Any]] = {}
    results_c3: dict[str, dict[str, Any]] = {}
    neg_analyses: dict[str, dict[str, Any]] = {}
    adv_analyses: dict[str, dict[str, Any]] = {}
    doc_counts: list[int] = []

    for store in stores:
        cached = None if rescore else store.load_scores()
        if cached is None:
            cached = score_prof_run(store, gold_docs_c12, gold_docs_c3, gold_docs_all, scorer=scorer)
        ev_docs = cached.get("evaluated_docs", 0)
        if ev_docs == 0:
            continue
        doc_counts.append(ev_docs)
        label = cached["label"]
        if ev_docs < len(gold_docs_all):
            label = f"{label} [{ev_docs}/{len(gold_docs_all)} docs]"
        results_c12[label] = cached
        results_c3[label] = {
            "method": cached["method"],
            "scores": cached["scores_c3"],
            "latencies": cached["latencies"],
            "degraded_count": cached["degraded_count"],
        }
        if cached.get("negative_analysis"):
            neg_analyses[label] = cached["negative_analysis"]
        if cached.get("adversarial_analysis") and cached.get("method") in ("llm", "hybrid"):
            adv_analyses[label] = cached["adversarial_analysis"]

    if not results_c12:
        raise ValueError("Aucun document évalué dans les runs du corpus enseignant.")

    max_docs = max(doc_counts)
    limit = max_docs if max_docs < len(gold_docs_all) else None
    report_path = generate_prof_markdown_report(
        cercles=[1, 2],
        total_documents=max_docs,
        results_by_model=results_c12,
        results_by_model_c3=results_c3,
        negative_analyses=neg_analyses,
        adversarial_analyses=adv_analyses,
        limit=limit,
        output_path=output_path,
    )
    return report_path, results_c12
