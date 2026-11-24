"""
Scoring découplé et génération de rapports comparatifs multi-runs pour REDACT.

Permet de :
- recalculer les métriques d'un run à partir de son `predictions.jsonl` sans appel LLM ;
- comparer librement toutes les méthodes et modèles enregistrés sur un même split
  dans `doc/rapport_benchmark_redact.md`.
"""
from __future__ import annotations

import logging
from pathlib import Path
import time
from typing import Any

from benchmarks.adapters.base_adapter import BenchmarkDocument
from benchmarks.adapters.redact_adapter import RedactAdapter
from benchmarks.markdown_reporter import compute_latency_stats, generate_markdown_report
from benchmarks.redact.store import RunStore, format_run_label, list_runs
from benchmarks.scorer import BenchmarkScorer

logger = logging.getLogger("benchmarks.redact.reporter")

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def score_run(
    store: RunStore,
    gold_docs: list[BenchmarkDocument],
    scorer: BenchmarkScorer | None = None,
) -> dict[str, Any]:
    """
    Évalue un run sauvegardé face aux documents de vérité terrain et sauvegarde `scores.json`.
    Seuls les documents présents dans `predictions.jsonl` (et dans `gold_docs`) sont évalués.
    """
    if scorer is None:
        adapter = RedactAdapter()
        scorer = BenchmarkScorer(equivalence_groups=adapter.equivalence_groups)

    records = store.load_records()
    evaluated_gold: list[BenchmarkDocument] = []
    pred_docs: list[BenchmarkDocument] = []
    latencies: list[float] = []
    status_counts = {"ok": 0, "degraded": 0, "error": 0}

    for gdoc in gold_docs:
        rec = records.get(gdoc.doc_id)
        if rec is None:
            continue
        evaluated_gold.append(gdoc)
        pred_docs.append(rec.to_benchmark_document(gdoc.text))
        latencies.append(rec.latency_sec)
        status_counts[rec.status] = status_counts.get(rec.status, 0) + 1

    scores = {
        mode: scorer.evaluate(evaluated_gold, pred_docs, mode=mode)
        for mode in ("exact", "partial", "fuzzy")
    }

    payload: dict[str, Any] = {
        "run_id": store.run_id,
        "split": store.split,
        "method": store.method,
        "model_name": store.model_name,
        "reasoning_effort": store.reasoning_effort,
        "label": format_run_label(store.method, store.model_name, store.reasoning_effort),
        "only_disclosed": store.only_disclosed,
        "evaluated_docs": len(evaluated_gold),
        "total_split_docs": len(gold_docs),
        "status_counts": status_counts,
        "degraded_count": status_counts["degraded"] + status_counts["error"],
        "latencies": [round(lat, 4) for lat in latencies],
        "scored_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "scores": scores,
    }
    store.save_scores(payload)
    return payload


def print_multi_run_table(results_by_model: dict[str, dict[str, Any]]) -> None:
    """Affiche en console le tableau comparatif de tous les runs agrégés."""
    print("\n" + "=" * 114)
    print("                  TABLEAU COMPARATIF MULTI-RUNS DU BENCHMARK REDACT (FR)")
    print("=" * 114)
    print(
        f"{'Run / Modèle':<28} | {'Docs':<8} | {'Précision':<9} | {'Rappel':<8} | "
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
            f"{label:<28} | {f'{ev}/{tot}':<8} | {g['precision']:<9.4f} | {g['recall']:<8.4f} | "
            f"{g['f1']:<8.4f} | {g['f2']:<8.4f} | {med_lat:<7.2f}s | {f'{deg}/{ev}':<8}"
        )
    print("=" * 114)


def generate_multi_run_report(
    split: str,
    gold_docs: list[BenchmarkDocument],
    *,
    results_dir: Path | None = None,
    run_ids: list[str] | None = None,
    only_disclosed: bool = False,
    rescore: bool = False,
    output_path: Path | None = None,
) -> tuple[Path, dict[str, dict[str, Any]]]:
    """
    Agrège les runs disponibles pour `split` et génère le rapport Markdown unifié.
    """
    stores = list_runs(split, results_dir=results_dir)
    if run_ids:
        wanted = set(run_ids)
        stores = [s for s in stores if s.run_id in wanted]
    else:
        stores = [s for s in stores if s.only_disclosed == only_disclosed]

    if not stores:
        raise ValueError(f"Aucun run REDACT trouvé pour split='{split}' (only_disclosed={only_disclosed}).")

    adapter = RedactAdapter()
    scorer = BenchmarkScorer(equivalence_groups=adapter.equivalence_groups)

    # Placer regex en premier pour que Δ Rappel vs Regex soit calculé proprement
    stores.sort(key=lambda s: (0 if s.method == "regex" else 1 if s.method == "ner" else 2, s.run_id))

    results_by_model: dict[str, dict[str, Any]] = {}
    doc_counts: list[int] = []

    for store in stores:
        cached = None if rescore else store.load_scores()
        if cached is None:
            cached = score_run(store, gold_docs, scorer=scorer)
        ev_docs = cached.get("evaluated_docs", 0)
        if ev_docs == 0:
            continue
        doc_counts.append(ev_docs)
        label = cached["label"]
        if ev_docs < len(gold_docs):
            label = f"{label} [{ev_docs}/{len(gold_docs)} docs]"
        results_by_model[label] = cached

    if not results_by_model:
        raise ValueError(f"Aucun document évalué dans les runs du split '{split}'.")

    max_docs = max(doc_counts)
    limit = max_docs if max_docs < len(gold_docs) else None
    report_path = generate_markdown_report(
        split=split,
        total_documents=max_docs,
        results_by_model=results_by_model,
        only_disclosed=only_disclosed,
        limit=limit,
        output_path=output_path,
    )
    return report_path, results_by_model
