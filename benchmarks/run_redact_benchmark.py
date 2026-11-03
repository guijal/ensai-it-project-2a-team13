"""
Script d'orchestration pour exécuter le benchmark REDACT sur Anonymia.

Exemples d'utilisation:
  # Évaluation rapide en mode Regex sur le sample officiel FR (40 docs):
  python -m benchmarks.run_redact_benchmark --split sample --method regex

  # Évaluation complète sur les 543 documents français:
  python -m benchmarks.run_redact_benchmark --split full --method regex

  # Évaluation sur les entités réelles (disclosed=True uniquement) :
  python -m benchmarks.run_redact_benchmark --split full --method regex --only-disclosed
"""
import argparse
import json
import logging
import os
import sys
import time
from pathlib import Path

# Ajouter la racine et le dossier backend au PYTHONPATH pour importer les modules src.*
CURRENT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = CURRENT_DIR.parent
BACKEND_DIR = PROJECT_ROOT / "backend"

sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(BACKEND_DIR))


from benchmarks.adapters.base_adapter import BenchmarkDocument, BenchmarkEntity
from benchmarks.adapters.redact_adapter import RedactAdapter
from benchmarks.scorer import BenchmarkScorer

# Import du service de détection d'Anonymia
from src.business_object.pii_entity import PiiEntity
from src.business_object.pii_type import PiiType
from src.service.detection_service import DetectionService
from src.service.regex_detector import RegexDetector

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("run_benchmark")


def run_anonymia_detection(
    docs: list[BenchmarkDocument],
    method: str = "regex",
    detection_service: DetectionService = None,
) -> list[BenchmarkDocument]:
    """Exécute Anonymia sur chaque document et convertit ses sorties au format pivot."""
    pred_docs = []
    start_time = time.time()

    for idx, doc in enumerate(docs):
        outcome = detection_service.detect(doc.text, method=method)

        pred_entities = []
        for pii in outcome.entities:
            # Récupération du nom du type
            type_name = (
                pii.pii_type.value
                if isinstance(pii.pii_type, PiiType)
                else str(pii.pii_type)
            )

            pred_entities.append(
                BenchmarkEntity(
                    type=type_name,
                    start=pii.start,
                    end=pii.end,
                    value=doc.text[pii.start:pii.end],
                    original_type=type_name,
                )
            )

        pred_docs.append(
            BenchmarkDocument(
                doc_id=doc.doc_id,
                text=doc.text,
                entities=pred_entities,
                metadata={
                    "method": method,
                    "is_degraded": outcome.is_degraded,
                    "detectors_used": outcome.detectors_used,
                },
            )
        )

        if (idx + 1) % 50 == 0 or (idx + 1) == len(docs):
            elapsed = time.time() - start_time
            logger.info(f"Progression : {idx + 1}/{len(docs)} documents traités ({elapsed:.1f}s)")

    return pred_docs


def print_summary_table(results_by_mode: dict):
    """Affiche un tableau clair des métriques globales dans la console."""
    print("\n" + "=" * 78)
    print("                RÉSULTATS GLOBAUX DU BENCHMARK REDACT (FR)")
    print("=" * 78)
    print(f"{'Mode':<12} | {'Précision':<10} | {'Rappel':<10} | {'F1-score':<10} | {'F2-score':<10} | {'TP/FP/FN'}")
    print("-" * 78)

    for mode, res in results_by_mode.items():
        g = res["global"]
        counts = f"{g['tp']}/{g['fp']}/{g['fn']}"
        print(
            f"{mode.capitalize():<12} | {g['precision']:<10.4f} | {g['recall']:<10.4f} | "
            f"{g['f1']:<10.4f} | {g['f2']:<10.4f} | {counts}"
        )
    print("=" * 78)


def print_per_type_table(res_partial: dict):
    """Affiche les détails par type d'entité pour le mode partial."""
    print("\n" + "-" * 78)
    print("               DÉTAIL PAR TYPE DE PII (Mode PARTIAL - Défaut)")
    print("-" * 78)
    print(f"{'Type':<22} | {'Précision':<10} | {'Rappel':<10} | {'F1-score':<10} | {'TP':<5} | {'FP':<5} | {'FN':<5}")
    print("-" * 78)

    for pii_type, m in res_partial["per_type"].items():
        print(
            f"{pii_type:<22} | {m['precision']:<10.4f} | {m['recall']:<10.4f} | "
            f"{m['f1']:<10.4f} | {m['tp']:<5} | {m['fp']:<5} | {m['fn']:<5}"
        )
    print("-" * 78)


def main():
    parser = argparse.ArgumentParser(description="Évaluation d'Anonymia sur le benchmark REDACT")
    parser.add_argument(
        "--split",
        choices=["sample", "full"],
        default="sample",
        help="Sous-ensemble REDACT à utiliser ('sample': 40 docs FR, 'full': 543 docs FR)",
    )
    parser.add_argument(
        "--method",
        choices=["regex", "hybrid"],
        default="regex",
        help="Méthode de détection Anonymia ('regex' ou 'hybrid')",
    )
    parser.add_argument(
        "--only-disclosed",
        action="store_true",
        help="Restreindre l'évaluation aux entités annotées avec disclosed=True",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Limiter l'évaluation aux N premiers documents",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "benchmarks" / "reports",
        help="Dossier où sauvegarder les rapports d'évaluation",
    )
    args = parser.parse_args()

    # 1. Résolution du fichier de données REDACT
    data_filename = (
        "pii_benchmark_sample1000.json"
        if args.split == "sample"
        else "pii_benchmark_full.json"
    )
    redact_file = PROJECT_ROOT / "data" / "external" / "redact" / data_filename

    # Vérification et téléchargement automatique le cas échéant
    if not redact_file.exists() or redact_file.stat().st_size < 10000:
        logger.warning(f"Données REDACT absentes ou incomplètes dans {redact_file}")
        logger.info(f"Tentative de téléchargement automatique de la cible '{args.split}'...")
        from benchmarks.fetch_redact import download_with_git_lfs

        success = download_with_git_lfs(args.split)
        if not success or not redact_file.exists():
            logger.error(
                "\n" + "!" * 78 + "\n"
                "[ERREUR] Données du benchmark REDACT introuvables.\n"
                "Conformément aux conditions d'utilisation (DATASET_TERMS.md), les données externes\n"
                "ne sont pas incluses dans Git. Téléchargez-les avec :\n\n"
                f"  uv run --project backend python -m benchmarks.fetch_redact --target {args.split}\n"
                + "!" * 78 + "\n"
            )
            sys.exit(1)

    # 2. Chargement et adaptation des données REDACT
    adapter = RedactAdapter()
    gold_docs = adapter.load(
        source_path=redact_file,
        languages=["FR"],  # Uniquement français de France
        only_disclosed=args.only_disclosed,
    )

    if args.limit:
        gold_docs = gold_docs[: args.limit]
        logger.info(f"Évaluation limitée aux {args.limit} premiers documents.")

    # 3. Initialisation du détecteur Anonymia
    detection_service = DetectionService()

    logger.info(
        f"Lancement de la détection Anonymia (Méthode: {args.method}) "
        f"sur {len(gold_docs)} documents..."
    )
    pred_docs = run_anonymia_detection(
        docs=gold_docs,
        method=args.method,
        detection_service=detection_service,
    )

    # 4. Évaluation multi-modes avec Scorer
    scorer = BenchmarkScorer(equivalence_groups=adapter.equivalence_groups)
    results = {}

    for mode in ["exact", "partial", "fuzzy"]:
        logger.info(f"Calcul des métriques en mode '{mode}'...")
        res = scorer.evaluate(gold_docs, pred_docs, mode=mode)
        results[mode] = res

    # 5. Affichage des résultats
    print_summary_table(results)
    if "partial" in results:
        print_per_type_table(results["partial"])

    # 6. Sauvegarde du rapport JSON
    args.output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    report_file = (
        args.output_dir
        / f"redact_{args.split}_{args.method}_{timestamp}.json"
    )

    full_report = {
        "benchmark": "REDACT",
        "split": args.split,
        "method": args.method,
        "only_disclosed": args.only_disclosed,
        "total_documents": len(gold_docs),
        "results": results,
    }

    with open(report_file, "w", encoding="utf-8") as f:
        json.dump(full_report, f, indent=2, ensure_ascii=False)

    logger.info(f"Rapport complet sauvegardé : {report_file}")


if __name__ == "__main__":
    main()
