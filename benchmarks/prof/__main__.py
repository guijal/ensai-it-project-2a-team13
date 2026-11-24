"""
Interface en ligne de commande pour le benchmark Corpus Enseignant modulaire.

Sous-commandes :
  run     Exécute une méthode/un modèle avec checkpointing et reprise automatique
  score   Recalcule les scores depuis predictions.jsonl (sans appel LLM)
  report  Génère le rapport Markdown comparatif multi-runs dans doc/rapport_benchmark_prof.md
  list    Affiche les runs sauvegardés pour le corpus enseignant
"""
from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path
import sys

import dotenv

CURRENT_DIR = Path(__file__).resolve().parent
BENCHMARKS_DIR = CURRENT_DIR.parent
PROJECT_ROOT = BENCHMARKS_DIR.parent
BACKEND_DIR = PROJECT_ROOT / "backend"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

dotenv.load_dotenv(PROJECT_ROOT / ".env")

from benchmarks.adapters.prof_adapter import ProfCorpusAdapter
from benchmarks.prof.reporter import (
    DEFAULT_PROF_RESULTS_DIR,
    PROF_SPLIT,
    generate_prof_multi_run_report,
    load_prof_corpus,
    print_prof_multi_run_table,
    score_prof_run,
)
from benchmarks.redact.__main__ import _resolve_llm_params
from benchmarks.redact.runner import (
    build_detection_service,
    normalize_method,
    run_redact_incremental,
)
from benchmarks.redact.store import RunStore, list_runs
from benchmarks.scorer import BenchmarkScorer

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("benchmarks.prof")


def _cmd_run(args: argparse.Namespace) -> int:
    eval_method = normalize_method(args.method)
    model_name, base_url, timeout, api_key = _resolve_llm_params(args)
    effective_model = model_name if eval_method in ("llm", "hybrid") else None
    raw_effort = getattr(args, "reasoning_effort", "none")
    reasoning_effort = None if raw_effort == "default" else raw_effort
    if eval_method not in ("llm", "hybrid"):
        reasoning_effort = None

    data_dir = PROJECT_ROOT / args.data_dir
    _, _, docs = load_prof_corpus(data_dir=data_dir, limit=args.limit)
    gold_c12, gold_c3, gold_all = load_prof_corpus(data_dir=data_dir)

    logger.info(
        "Corpus Enseignant chargé : %d/%d documents sélectionnés (méthode=%s%s%s).",
        len(docs),
        len(gold_all),
        eval_method,
        f", modèle={effective_model}" if effective_model else "",
        f", reasoning_effort={raw_effort}" if effective_model else "",
    )

    store = RunStore(
        split=PROF_SPLIT,
        method=eval_method,
        model_name=effective_model,
        only_disclosed=False,
        results_dir=DEFAULT_PROF_RESULTS_DIR,
        reasoning_effort=reasoning_effort,
    )

    def _factory():
        return build_detection_service(
            method=eval_method,
            base_url=base_url,
            model_name=effective_model,
            timeout=timeout,
            api_key=api_key,
            reasoning_effort=reasoning_effort,
        )

    try:
        run_redact_incremental(
            store=store,
            docs=docs,
            detection_service_factory=_factory,
            retry_failed=args.retry_failed,
            force=args.force,
            workers=args.workers,
        )
    except RuntimeError as exc:
        logger.error("%s", exc)
        return 1

    adapter = ProfCorpusAdapter()
    scorer = BenchmarkScorer(equivalence_groups=adapter.equivalence_groups)
    score_prof_run(store, gold_c12, gold_c3, gold_all, scorer=scorer)

    if not args.no_report:
        report_path, results = generate_prof_multi_run_report(gold_c12, gold_c3, gold_all)
        print_prof_multi_run_table(results)
        logger.info("Rapport comparatif mis à jour : %s", report_path)
    return 0


def _cmd_score(args: argparse.Namespace) -> int:
    data_dir = PROJECT_ROOT / args.data_dir
    gold_c12, gold_c3, gold_all = load_prof_corpus(data_dir=data_dir)
    adapter = ProfCorpusAdapter()
    scorer = BenchmarkScorer(equivalence_groups=adapter.equivalence_groups)

    stores = list_runs(PROF_SPLIT, results_dir=DEFAULT_PROF_RESULTS_DIR)
    if args.run_id:
        stores = [s for s in stores if s.run_id == args.run_id]
    if not stores:
        logger.error("Aucun run trouvé pour le corpus enseignant%s.", f" (run_id='{args.run_id}')" if args.run_id else "")
        return 1

    for store in stores:
        payload = score_prof_run(store, gold_c12, gold_c3, gold_all, scorer=scorer)
        g = payload["scores"]["partial"]["global"]
        logger.info(
            "[%s] %d/%d docs | P=%.3f R=%.3f F1=%.3f F2=%.3f",
            store.run_id,
            payload["evaluated_docs"],
            payload["total_split_docs"],
            g["precision"],
            g["recall"],
            g["f1"],
            g["f2"],
        )
    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    data_dir = PROJECT_ROOT / args.data_dir
    gold_c12, gold_c3, gold_all = load_prof_corpus(data_dir=data_dir)
    report_path, results = generate_prof_multi_run_report(
        gold_c12,
        gold_c3,
        gold_all,
        run_ids=args.runs,
        rescore=args.rescore,
    )
    print_prof_multi_run_table(results)
    logger.info("Rapport Markdown généré : %s", report_path)
    return 0


def _cmd_list(args: argparse.Namespace) -> int:
    stores = list_runs(PROF_SPLIT, results_dir=DEFAULT_PROF_RESULTS_DIR)
    if not stores:
        print("Aucun run enregistré pour le corpus enseignant.")
        return 0

    print("\nRuns enregistrés pour Corpus Enseignant (68 docs) :")
    print("-" * 92)
    print(f"{'Run ID':<34} | {'Docs':<6} | {'OK/Deg/Err':<12} | {'F1 (C1&2)':<12} | {'Mis à jour'}")
    print("-" * 92)
    for store in stores:
        recs = store.load_records()
        ok = sum(1 for r in recs.values() if r.status == "ok")
        deg = sum(1 for r in recs.values() if r.status == "degraded")
        err = sum(1 for r in recs.values() if r.status == "error")
        scores = store.load_scores()
        f1_str = f"{scores['scores']['partial']['global']['f1'] * 100:.1f}%" if scores else "non scoré"
        updated = store.load_meta().get("updated_at", "-")
        print(f"{store.run_id:<34} | {len(recs):<6} | {f'{ok}/{deg}/{err}':<12} | {f1_str:<12} | {updated}")
    print("-" * 92)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m benchmarks.prof",
        description="Benchmark Corpus Enseignant modulaire (checkpointing, reprise, comparaison multi-runs)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    default_base_url = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1")
    default_model = os.getenv("LLM_MODEL", "gemma4:e4b")
    default_api_key = os.getenv("LLM_API_KEY") or None
    default_timeout = float(os.getenv("LLM_TIMEOUT", "180.0"))

    p_run = sub.add_parser("run", help="Exécute un run (avec reprise automatique sur checkpoint)")
    p_run.add_argument("--data-dir", default="data")
    p_run.add_argument(
        "--method",
        choices=["regex", "ner", "llm", "hybrid", "regex+ner", "regex+llm", "regex+llm+ner"],
        default="regex",
    )
    p_run.add_argument("--model", default=default_model)
    p_run.add_argument("--base-url", default=default_base_url)
    p_run.add_argument("--timeout", type=float, default=default_timeout)
    p_run.add_argument("--api-key", default=default_api_key)
    p_run.add_argument("--from-ui", action="store_true")
    p_run.add_argument("--user-id", type=int, default=1)
    p_run.add_argument("--limit", type=int, default=None)
    p_run.add_argument("--workers", type=int, default=1)
    p_run.add_argument(
        "--reasoning-effort",
        choices=["none", "default", "low", "medium", "high"],
        default="none",
        help="Contrôle du raisonnement LLM ('none' par défaut pour le benchmark, 'default' pour le raisonnement natif)",
    )
    p_run.add_argument("--retry-failed", action="store_true")
    p_run.add_argument("--force", action="store_true")
    p_run.add_argument("--no-report", action="store_true")
    p_run.set_defaults(func=_cmd_run)

    p_score = sub.add_parser("score", help="Recalcule les scores depuis predictions.jsonl")
    p_score.add_argument("--data-dir", default="data")
    p_score.add_argument("--run-id", default=None)
    p_score.set_defaults(func=_cmd_score)

    p_report = sub.add_parser("report", help="Génère le rapport Markdown comparatif multi-runs")
    p_report.add_argument("--data-dir", default="data")
    p_report.add_argument("--runs", nargs="+", default=None)
    p_report.add_argument("--rescore", action="store_true")
    p_report.set_defaults(func=_cmd_report)

    p_list = sub.add_parser("list", help="Liste les runs sauvegardés")
    p_list.set_defaults(func=_cmd_list)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
