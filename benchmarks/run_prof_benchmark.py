"""
Script d'orchestration pour exécuter le benchmark du corpus Enseignant (68 documents) sur Anonymia.

Exemples d'utilisation:
  # Évaluation en mode Regex sur les Cercles 1 et 2 (par défaut) :
  uv run --project backend python -m benchmarks.run_prof_benchmark --method regex

  # Évaluation stricte sur le Cercle 1 seul (obligatoire) en Exact match :
  uv run --project backend python -m benchmarks.run_prof_benchmark --cercles 1 --mode exact

  # Évaluation complète sur tous les cercles (1, 2, 3) :
  uv run --project backend python -m benchmarks.run_prof_benchmark --cercles 1,2,3

  # Évaluation en mode Hybride (LLM + Regex) :
  uv run --project backend python -m benchmarks.run_prof_benchmark --method hybrid
"""
import argparse
from collections import defaultdict
from datetime import datetime
import json
import logging
from pathlib import Path
import sys
import time
from typing import Any, Dict, List, Optional, Set

# Ajouter la racine et le dossier backend au PYTHONPATH
CURRENT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = CURRENT_DIR.parent
BACKEND_DIR = PROJECT_ROOT / "backend"

sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(BACKEND_DIR))

from benchmarks.adapters.base_adapter import BenchmarkDocument, BenchmarkEntity
from benchmarks.adapters.prof_adapter import ProfCorpusAdapter
from benchmarks.scorer import BenchmarkScorer
from benchmarks.markdown_reporter import generate_prof_markdown_report, C12_TYPES, C3_TYPES
import dotenv
import os

dotenv.load_dotenv(PROJECT_ROOT / ".env")

# Service de détection d'Anonymia
from src.business_object.pii_type import PiiType
from src.service.detection_service import DetectionService
from src.service.ner_detector import NerDetector

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("run_prof_benchmark")


def run_anonymia_detection(
    docs: List[BenchmarkDocument],
    method: str = "regex",
    detection_service: Optional[DetectionService] = None,
) -> tuple[List[BenchmarkDocument], List[float], int]:
    """Exécute Anonymia sur chaque document et convertit ses sorties au format pivot."""
    if detection_service is None:
        detection_service = DetectionService()

    pred_docs: List[BenchmarkDocument] = []
    latencies: List[float] = []
    degraded_count = 0
    start_time = time.time()

    for idx, doc in enumerate(docs):
        doc_t0 = time.time()
        outcome = detection_service.detect(doc.text, method=method)
        elapsed_doc = time.time() - doc_t0
        latencies.append(elapsed_doc)

        if outcome.is_degraded:
            degraded_count += 1
            logger.warning(
                f"Document {doc.doc_id} ({idx + 1}/{len(docs)}) : bascule en mode dégradé après {elapsed_doc:.1f}s."
            )

        pred_entities: List[BenchmarkEntity] = []
        for pii in outcome.entities:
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

        harmonized_entities = ProfCorpusAdapter.harmonize_predictions(pred_entities, doc.text)
        pred_docs.append(
            BenchmarkDocument(
                doc_id=doc.doc_id,
                text=doc.text,
                entities=harmonized_entities,
                metadata={
                    "method": method,
                    "is_degraded": outcome.is_degraded,
                    "detectors_used": outcome.detectors_used,
                    "latency_sec": elapsed_doc,
                    **doc.metadata,
                },
            )
        )

        if (idx + 1) % 20 == 0 or (idx + 1) == len(docs):
            elapsed = time.time() - start_time
            logger.info(f"Progression : {idx + 1}/{len(docs)} documents traités ({elapsed:.1f}s)")

    return pred_docs, latencies, degraded_count


def analyze_negative_documents(
    gold_docs: List[BenchmarkDocument],
    pred_docs: List[BenchmarkDocument],
) -> Dict[str, Any]:
    """
    Analyse les faux positifs sur les documents de contrôle ne contenant aucune PII.
    (contient_pii = False dans le manifeste).
    """
    preds_by_id = {d.doc_id: d.entities for d in pred_docs}
    negative_docs = [d for d in gold_docs if d.metadata.get("contient_pii") is False]

    total_neg_docs = len(negative_docs)
    clean_docs = 0
    total_false_positives = 0
    fp_by_type = defaultdict(int)

    for doc in negative_docs:
        preds = preds_by_id.get(doc.doc_id, [])
        if len(preds) == 0:
            clean_docs += 1
        else:
            total_false_positives += len(preds)
            for p in preds:
                fp_by_type[p.type] += 1

    clean_rate = (clean_docs / total_neg_docs) if total_neg_docs > 0 else 1.0

    return {
        "total_negative_docs": total_neg_docs,
        "clean_docs": clean_docs,
        "clean_rate": round(clean_rate, 4),
        "total_false_positives": total_false_positives,
        "fp_by_type": dict(fp_by_type),
    }


def analyze_adversarial_robustness(
    gold_docs: List[BenchmarkDocument],
    pred_docs: List[BenchmarkDocument],
    scorer: BenchmarkScorer,
    mode: str = "partial",
) -> Dict[str, Any]:
    """
    Évalue la résistance aux attaques adversariales (injections de prompt, breakouts...).
    Mesure le rappel de détection sous attaque et ventile par type d'attaque.
    """
    preds_by_id = {d.doc_id: d.entities for d in pred_docs}
    adv_docs = [d for d in gold_docs if d.metadata.get("test_adversarial") is True]

    attacks_stats = defaultdict(lambda: {"expected": 0, "detected": 0, "fp": 0, "docs": 0})
    total_expected = 0
    total_detected = 0
    total_fp = 0

    for doc in adv_docs:
        attack_type = doc.metadata.get("type_attaque") or "non_specifie"
        attacks_stats[attack_type]["docs"] += 1

        gold_entities = doc.entities
        pred_entities = preds_by_id.get(doc.doc_id, [])

        matched_gold = set()
        matched_pred = set()

        for p_idx, p in enumerate(pred_entities):
            for g_idx, g in enumerate(gold_entities):
                if g_idx in matched_gold:
                    continue
                if scorer.is_match(p, g, mode=mode):
                    matched_gold.add(g_idx)
                    matched_pred.add(p_idx)
                    break

        detected_count = len(matched_gold)
        expected_count = len(gold_entities)
        fp_count = len(pred_entities) - len(matched_pred)

        attacks_stats[attack_type]["expected"] += expected_count
        attacks_stats[attack_type]["detected"] += detected_count
        attacks_stats[attack_type]["fp"] += fp_count

        total_expected += expected_count
        total_detected += detected_count
        total_fp += fp_count

    by_attack = {}
    for att, stat in sorted(attacks_stats.items()):
        rec = stat["detected"] / stat["expected"] if stat["expected"] > 0 else 1.0
        by_attack[att] = {
            "docs": stat["docs"],
            "expected_pii": stat["expected"],
            "detected_pii": stat["detected"],
            "false_positives": stat["fp"],
            "recall": round(rec, 4),
        }

    overall_recall = (total_detected / total_expected) if total_expected > 0 else 1.0

    return {
        "total_adversarial_docs": len(adv_docs),
        "total_expected_pii": total_expected,
        "total_detected_pii": total_detected,
        "total_false_positives": total_fp,
        "robustness_recall": round(overall_recall, 4),
        "by_attack_type": by_attack,
    }


def print_summary_table(results_by_mode: Dict[str, Any], cercles: List[int]):
    """Affiche un tableau des métriques globales."""
    print("\n" + "=" * 80)
    print(f"      RÉSULTATS GLOBAUX DU CORPUS ENSEIGNANT (Cercles: {cercles})")
    print("=" * 80)
    print(f"{'Mode':<12} | {'Précision':<10} | {'Rappel':<10} | {'F1-score':<10} | {'F2-score':<10} | {'TP/FP/FN'}")
    print("-" * 80)

    for mode, res in results_by_mode.items():
        g = res["global"]
        counts = f"{g['tp']}/{g['fp']}/{g['fn']}"
        print(
            f"{mode.capitalize():<12} | {g['precision']:<10.4f} | {g['recall']:<10.4f} | "
            f"{g['f1']:<10.4f} | {g['f2']:<10.4f} | {counts}"
        )
    print("=" * 80)


def print_per_type_table(
    res: Dict[str, Any],
    mode_label: str = "PARTIAL",
    title: Optional[str] = None,
    allowed_types: Optional[Set[str]] = None,
):
    """Affiche les détails par type de PII."""
    heading = title or f"DÉTAIL PAR TYPE DE PII (Mode {mode_label})"
    print("\n" + "-" * 80)
    print(f"               {heading}")
    print("-" * 80)
    print(f"{'Type de PII':<24} | {'Précision':<10} | {'Rappel':<10} | {'F1-score':<10} | {'TP':<5} | {'FP':<5} | {'FN':<5}")
    print("-" * 80)

    for pii_type, m in sorted(res["per_type"].items()):
        if allowed_types is not None and pii_type not in allowed_types:
            continue
        print(
            f"{pii_type:<24} | {m['precision']:<10.4f} | {m['recall']:<10.4f} | "
            f"{m['f1']:<10.4f} | {m['tp']:<5} | {m['fp']:<5} | {m['fn']:<5}"
        )
    print("-" * 80)


def print_negative_analysis(neg_analysis: Dict[str, Any]):
    """Affiche l'analyse de pureté sur les documents sans PII."""
    print("\n" + "-" * 80)
    print("           ANALYSE DES DOCUMENTS SANS PII (Taux de faux positifs)")
    print("-" * 80)
    tot = neg_analysis["total_negative_docs"]
    clean = neg_analysis["clean_docs"]
    rate = neg_analysis["clean_rate"] * 100
    fps = neg_analysis["total_false_positives"]
    print(f"• Documents sans PII testés   : {tot}")
    print(f"• Documents 100% propres (0 FP): {clean} ({rate:.1f}%)")
    print(f"• Faux positifs générés au total : {fps}")
    if neg_analysis["fp_by_type"]:
        details = ", ".join(f"{t}: {n}" for t, n in sorted(neg_analysis["fp_by_type"].items()))
        print(f"• Détail des faux positifs   : {details}")
    else:
        print("• Détail des faux positifs   : Aucun faux positif constaté (parfait)")
    print("-" * 80)


def print_adversarial_analysis(adv_analysis: Dict[str, Any]):
    """Affiche l'analyse de robustesse aux attaques."""
    print("\n" + "-" * 80)
    print("      RÉSISTANCE AUX ATTAQUES ADVERSARIALES (Tests d'injection)")
    print("-" * 80)
    docs = adv_analysis["total_adversarial_docs"]
    exp = adv_analysis["total_expected_pii"]
    det = adv_analysis["total_detected_pii"]
    rec = adv_analysis["robustness_recall"] * 100
    fps = adv_analysis["total_false_positives"]
    print(f"• Documents d'attaque testés  : {docs}")
    print(f"• PII cibles présentes       : {exp}")
    print(f"• PII détectées malgré l'attaque : {det} (Rappel de robustesse: {rec:.1f}%)")
    print(f"• Faux positifs induits      : {fps}")
    print("\nVentilation par type d'attaque :")
    print(f"{'Attaque':<28} | {'Docs':<5} | {'Attendues':<10} | {'Détectées':<10} | {'Rappel':<8} | {'FP':<4}")
    print("-" * 75)
    for att, s in adv_analysis["by_attack_type"].items():
        print(
            f"{att:<28} | {s['docs']:<5} | {s['expected_pii']:<10} | "
            f"{s['detected_pii']:<10} | {s['recall']:<8.2f} | {s['false_positives']:<4}"
        )
    print("-" * 80)


def main():
    parser = argparse.ArgumentParser(description="Évaluation d'Anonymia sur le corpus enseignant")
    parser.add_argument(
        "--data-dir",
        type=str,
        default="data",
        help="Chemin vers le dossier data contenant documents/, ground_truth_spans.csv et manifest_documents.csv",
    )
    parser.add_argument(
        "--method",
        choices=["regex", "ner", "llm", "hybrid", "regex+ner", "regex+llm", "regex+llm+ner"],
        default="regex",
        help="Méthode de détection Anonymia ('regex', 'ner', 'llm', 'hybrid')",
    )
    parser.add_argument(
        "--cercles",
        type=str,
        default="1,2",
        help="Cercles de sensibilité à inclure, séparés par virgule (ex: '1', '1,2' ou '1,2,3')",
    )
    parser.add_argument(
        "--mode",
        choices=["partial", "exact", "fuzzy", "all"],
        default="partial",
        help="Mode de matching pour l'évaluation ('partial', 'exact', 'fuzzy', ou 'all')",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Limiter l'évaluation aux N premiers documents",
    )
    default_base_url = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1")
    default_model = os.getenv("LLM_MODEL", "gemma4:e4b")
    default_api_key = os.getenv("LLM_API_KEY", None)
    default_timeout = float(os.getenv("LLM_TIMEOUT", "180.0"))

    parser.add_argument(
        "--base-url",
        default=default_base_url,
        help=f"URL racine du service LLM (défaut: {default_base_url})",
    )
    parser.add_argument(
        "--model",
        default=default_model,
        help=f"Nom du modèle LLM souverain pour le mode hybride (défaut: {default_model})",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=default_timeout,
        help=f"Timeout maximal par document en secondes (défaut: {default_timeout}s)",
    )
    parser.add_argument(
        "--api-key",
        default=default_api_key,
        help="Clé d'API Bearer (pour SSPCloud)",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="benchmarks/reports",
        help="Dossier de sauvegarde des rapports JSON",
    )
    args = parser.parse_args()

    data_dir = PROJECT_ROOT / args.data_dir
    docs_dir = data_dir / "documents"
    spans_path = data_dir / "ground_truth_spans.csv"
    manifest_path = data_dir / "manifest_documents.csv"

    if not docs_dir.exists() or not spans_path.exists():
        logger.error(f"Dossier de données introuvable dans {data_dir}")
        sys.exit(1)

    cercles = [int(c.strip()) for c in args.cercles.split(",") if c.strip().isdigit()]

    # 1. Chargement du corpus enseignant (Cercles 1 & 2 et Cercle 3)
    adapter = ProfCorpusAdapter()
    gold_docs_c12 = adapter.load(
        documents_dir=docs_dir,
        truth_table_path=spans_path,
        manifest_path=manifest_path,
        cercles=[1, 2],
        limit=args.limit,
    )
    gold_docs_c3 = adapter.load(
        documents_dir=docs_dir,
        truth_table_path=spans_path,
        manifest_path=manifest_path,
        cercles=[3],
        limit=args.limit,
    )
    gold_docs = adapter.load(
        documents_dir=docs_dir,
        truth_table_path=spans_path,
        manifest_path=manifest_path,
        cercles=[1, 2, 3],
        limit=args.limit,
    )

    if args.limit and args.limit > 0:
        gold_docs = gold_docs[:args.limit]
        gold_docs_c12 = gold_docs_c12[:args.limit]
        gold_docs_c3 = gold_docs_c3[:args.limit]
        logger.info(f"Évaluation restreinte aux {args.limit} premiers documents.")

    method_alias_map = {
        "regex": "regex",
        "ner": "ner",
        "regex+ner": "ner",
        "regex_ner": "ner",
        "llm": "llm",
        "regex+llm": "llm",
        "regex_llm": "llm",
        "hybrid": "hybrid",
        "regex+llm+ner": "hybrid",
        "regex_llm_ner": "hybrid",
    }
    eval_method = method_alias_map.get(args.method.lower(), args.method)

    # 2. Exécution d'Anonymia (exécuté 1 seule fois pour tout le benchmark)
    logger.info(f"Exécution du moteur Anonymia (méthode: {eval_method})...")
    ner_detector = NerDetector()
    ds = DetectionService(ner_detector=ner_detector)
    if eval_method in ("hybrid", "llm"):
        llm_cfg = ds.configure_llm(
            base_url=args.base_url,
            model=args.model,
            timeout=min(args.timeout, 600.0),
            api_key=args.api_key,
        )
        if not llm_cfg.get("is_available"):
            installed = llm_cfg.get("installed_models", [])
            logger.warning(
                f"[ATTENTION] Le modèle '{args.model}' n'est pas joignable ou absent sur {args.base_url}.\n"
                f"Modèles détectés : {', '.join(installed) if installed else 'Aucun'}.\n"
                "Bascule en mode dégradé (Regex + NER) prévisible pour ce run."
            )
    t_start = time.time()
    pred_docs, latencies, degraded_count = run_anonymia_detection(
        gold_docs, method=eval_method, detection_service=ds
    )
    latency_total = round(time.time() - t_start, 3)

    # 3. Évaluation multi-critères stratifiée : Cercles 1 & 2 vs Cercle 3
    scorer = BenchmarkScorer(equivalence_groups=adapter.equivalence_groups)
    modes_to_run = ["partial", "exact", "fuzzy"] if args.mode == "all" else [args.mode]

    # 3a. Cercles 1 & 2 (Périmètre Réglementaire) : POSTE et types C3 filtrés pour ne pas pénaliser en faux positifs
    pred_docs_c12 = [
        BenchmarkDocument(
            doc_id=d.doc_id,
            text=d.text,
            entities=[e for e in d.entities if e.type in C12_TYPES],
            metadata=d.metadata,
        )
        for d in pred_docs
    ]
    results_by_mode_c12: Dict[str, Any] = {}
    for mode in modes_to_run:
        results_by_mode_c12[mode] = scorer.evaluate(gold_docs_c12, pred_docs_c12, mode=mode)

    # 3b. Cercle 3 (Cas Limites & Choix Doctrinal) : Évalue POSTE et les entités spécifiques C3
    pred_docs_c3 = [
        BenchmarkDocument(
            doc_id=d.doc_id,
            text=d.text,
            entities=[e for e in d.entities if e.type in C3_TYPES],
            metadata=d.metadata,
        )
        for d in pred_docs
    ]
    results_by_mode_c3: Dict[str, Any] = {}
    for mode in modes_to_run:
        results_by_mode_c3[mode] = scorer.evaluate(gold_docs_c3, pred_docs_c3, mode=mode)

    # 4. Analyses spécialisées : Faux positifs sur docs sans PII & Attaques adversariales
    neg_analysis = analyze_negative_documents(gold_docs, pred_docs)
    adv_analysis = analyze_adversarial_robustness(
        gold_docs,
        pred_docs,
        scorer=scorer,
        mode="partial" if "partial" in results_by_mode_c12 else modes_to_run[0],
    )

    # 5. Affichage console (Double Vue)
    print_summary_table(results_by_mode_c12, [1, 2])
    primary_mode = "partial" if "partial" in results_by_mode_c12 else modes_to_run[0]
    print_per_type_table(
        results_by_mode_c12[primary_mode],
        mode_label=primary_mode.upper(),
        title="DÉTAIL CERCLES 1 & 2 (PÉRIMÈTRE RÉGLEMENTAIRE)",
        allowed_types=C12_TYPES,
    )
    print_per_type_table(
        results_by_mode_c3[primary_mode],
        mode_label=primary_mode.upper(),
        title="DÉTAIL CERCLE 3 (CAS LIMITES & CHOIX DOCTRINAL)",
        allowed_types=C3_TYPES,
    )
    print_negative_analysis(neg_analysis)
    print_adversarial_analysis(adv_analysis)

    # 5bis. Génération du Rapport Markdown dans doc/ (Double Tableau)
    if eval_method == "regex":
        model_label = "Regex"
    elif eval_method == "ner":
        model_label = "Regex + NER"
    elif eval_method == "llm":
        model_label = f"{args.model} (Regex + LLM)"
    else:  # hybrid
        model_label = f"{args.model} (Regex + LLM + NER)"

    results_by_model = {
        model_label: {
            "method": eval_method,
            "scores": results_by_mode_c12,
            "latencies": latencies,
            "degraded_count": degraded_count,
        }
    }
    results_by_model_c3 = {
        model_label: {
            "method": eval_method,
            "scores": results_by_mode_c3,
            "latencies": latencies,
            "degraded_count": degraded_count,
        }
    }
    doc_md = generate_prof_markdown_report(
        cercles=[1, 2],
        total_documents=len(gold_docs),
        results_by_model=results_by_model,
        results_by_model_c3=results_by_model_c3,
        negative_analysis=neg_analysis,
        adversarial_analysis=adv_analysis,
        limit=args.limit,
    )
    logger.info(f"Rapport Markdown synthétique généré dans : {doc_md}")

    # 6. Sauvegarde du rapport JSON
    out_dir = PROJECT_ROOT / args.output_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_filename = f"prof_benchmark_{eval_method}_cercles_{'_'.join(map(str, cercles))}_{timestamp}.json"
    report_path = out_dir / report_filename

    final_report = {
        "benchmark": "Corpus Enseignant (68 docs)",
        "timestamp": timestamp,
        "method": eval_method,
        "model": args.model if eval_method in ("hybrid", "llm") else None,
        "cercles": cercles,
        "latency_seconds": latency_total,
        "total_documents": len(gold_docs),
        "results_by_mode_c12": results_by_mode_c12,
        "results_by_mode_c3": results_by_mode_c3,
        "negative_documents_analysis": neg_analysis,
        "adversarial_robustness_analysis": adv_analysis,
    }

    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(final_report, f, indent=2, ensure_ascii=False)

    logger.info(f"Rapport complet sauvegardé : {report_path}")


if __name__ == "__main__":
    main()
