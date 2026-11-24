"""
Script d'orchestration pour exécuter le benchmark REDACT sur Anonymia.

Supporte :
- L'évaluation unitaire (Regex seul ou Modèle LLM unique en mode Hybride).
- L'évaluation comparative multi-modèles (--models m1 m2 m3 ou --compare-all-local).
- La sélection interactive de modèle en console si non spécifié.
- Le chargement direct de la configuration utilisateur issue du frontend (--from-ui).
- La libération de la VRAM GPU entre chaque modèle Ollama.
- La génération automatique d'un rapport synthétique Markdown dans doc/rapport_benchmark_redact.md.

Exemples d'utilisation :
  # Évaluation rapide en mode Regex sur le sample officiel FR (40 docs):
  uv run --project backend python -m benchmarks.run_redact_benchmark --split sample --method regex

  # Évaluation interactive en mode hybride (menu automatique des modèles locaux):
  uv run --project backend python -m benchmarks.run_redact_benchmark --split sample --method hybrid

  # Comparaison de plusieurs modèles avec baseline Regex automatique :
  uv run --project backend python -m benchmarks.run_redact_benchmark --split sample --method hybrid --models qwen3.5:2b ibm/granite4.2:3b

  # Utilisation directe de la configuration du frontend Streamlit :
  uv run --project backend python -m benchmarks.run_redact_benchmark --split sample --method hybrid --from-ui
"""
import argparse
import json
import logging
import os
import sys
import time
from pathlib import Path

import dotenv
import requests

# Ajouter la racine et le dossier backend au PYTHONPATH pour importer les modules src.*
CURRENT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = CURRENT_DIR.parent
BACKEND_DIR = PROJECT_ROOT / "backend"

sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(BACKEND_DIR))

# Chargement automatique des variables d'environnement (.env)
dotenv.load_dotenv(PROJECT_ROOT / ".env")

from benchmarks.adapters.base_adapter import BenchmarkDocument, BenchmarkEntity
from benchmarks.adapters.redact_adapter import RedactAdapter
from benchmarks.markdown_reporter import compute_latency_stats, generate_markdown_report
from benchmarks.scorer import BenchmarkScorer

# Imports Anonymia
from src.business_object.pii_type import PiiType
from src.dao.user_llm_config_dao import UserLlmConfigDao
from src.service.detection_service import DetectionService
from src.service.llm.llm_client import LlmClient
from src.service.ner_detector import NerDetector
from src.utils.crypto_utils import mask_secret

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("run_benchmark")


def fetch_local_ollama_models(
    base_url: str = "http://localhost:11434/v1",
    api_key: str | None = None,
) -> list[str]:
    """Interroge l'API LLM (SSPCloud ou Ollama) pour lister les modèles disponibles."""
    try:
        models = LlmClient(base_url=base_url, api_key=api_key).list_models()
        if models:
            return models
    except Exception as exc:
        logger.debug("Impossible de lister les modèles via /models sur %s : %s", base_url, exc)

    try:
        root_url = base_url.rstrip("/")
        if root_url.endswith("/v1"):
            root_url = root_url[:-3]
        resp = requests.get(f"{root_url}/api/tags", timeout=2.0)
        if resp.status_code == 200:
            data = resp.json()
            return [m["name"] for m in data.get("models", []) if "name" in m]
    except Exception as exc:
        logger.debug("Impossible d'interroger les modèles Ollama sur %s : %s", base_url, exc)
    return []


def purge_ollama_vram(base_url: str, model_name: str) -> None:
    """Envoie une requête d'éviction explicite (keep_alive: 0) pour libérer la VRAM GPU."""
    try:
        url = f"{base_url.rstrip('/')}/api/generate"
        requests.post(url, json={"model": model_name, "keep_alive": 0}, timeout=4.0)
        logger.info(f"Mémoire VRAM libérée sur Ollama pour le modèle '{model_name}'.")
    except Exception as exc:
        logger.debug(f"Notification d'éviction VRAM ignorée pour '{model_name}' : {exc}")


def run_anonymia_detection(
    docs: list[BenchmarkDocument],
    method: str = "regex",
    detection_service: DetectionService | None = None,
) -> tuple[list[BenchmarkDocument], list[float], int]:
    """
    Exécute Anonymia sur chaque document et convertit ses sorties au format pivot.
    Mesure la latence par document et comptabilise les passages en mode dégradé.
    """
    if detection_service is None:
        detection_service = DetectionService()

    pred_docs = []
    latencies: list[float] = []
    degraded_count = 0
    total_start = time.time()

    for idx, doc in enumerate(docs):
        doc_start = time.time()
        outcome = detection_service.detect(doc.text, method=method)
        doc_elapsed = time.time() - doc_start
        latencies.append(doc_elapsed)

        if outcome.is_degraded:
            degraded_count += 1
            logger.warning(
                f"Document {doc.doc_id} ({idx + 1}/{len(docs)}) : bascule en mode dégradé "
                f"après {doc_elapsed:.1f}s. Le document est probablement trop volumineux "
                f"pour la capacité de ce modèle local (limite 8k tokens ou timeout atteint)."
            )

        pred_entities = []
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

        pred_docs.append(
            BenchmarkDocument(
                doc_id=doc.doc_id,
                text=doc.text,
                entities=pred_entities,
                metadata={
                    "method": method,
                    "is_degraded": outcome.is_degraded,
                    "detectors_used": outcome.detectors_used,
                    "latency_sec": doc_elapsed,
                },
            )
        )

        if (idx + 1) % 50 == 0 or (idx + 1) == len(docs):
            elapsed = time.time() - total_start
            logger.info(f"Progression : {idx + 1}/{len(docs)} documents traités ({elapsed:.1f}s)")

    return pred_docs, latencies, degraded_count


def print_comparison_table(results_by_model: dict):
    """Affiche un tableau comparatif multi-modèles clair en console (Mode Partial)."""
    print("\n" + "=" * 105)
    print("                     TABLEAU COMPARATIF DU BENCHMARK REDACT (FR)")
    print("=" * 105)
    print(
        f"{'Modèle / Approche':<24} | {'Précision':<10} | {'Rappel':<10} | {'F1-score':<10} | "
        f"{'F2-score':<10} | {'Lat. Méd.':<10} | {'Dégradé':<10}"
    )
    print("-" * 105)

    for label, data in results_by_model.items():
        g = data["scores"]["partial"]["global"]
        med_lat, mean_lat = compute_latency_stats(data.get("latencies", []))
        deg = data.get("degraded_count", 0)
        tot = len(data.get("latencies", []))
        deg_str = f"{deg}/{tot}" if tot > 0 else "0"

        print(
            f"{label:<24} | {g['precision']:<10.4f} | {g['recall']:<10.4f} | "
            f"{g['f1']:<10.4f} | {g['f2']:<10.4f} | {med_lat:<8.2f}s | {deg_str:<10}"
        )
    print("=" * 105)


def print_per_type_table(res_partial: dict, label: str = "Défaut"):
    """Affiche les détails par type d'entité pour le mode partial."""
    print(f"\n--- Détail par type de PII ({label} - Mode Partial) ---")
    print(f"{'Type':<22} | {'Précision':<10} | {'Rappel':<10} | {'F1-score':<10} | {'TP':<5} | {'FP':<5} | {'FN':<5}")
    print("-" * 78)

    for pii_type, m in res_partial["per_type"].items():
        print(
            f"{pii_type:<22} | {m['precision']:<10.4f} | {m['recall']:<10.4f} | "
            f"{m['f1']:<10.4f} | {m['tp']:<5} | {m['fp']:<5} | {m['fn']:<5}"
        )


def resolve_models_to_test(
    args: argparse.Namespace,
    default_model: str,
    eval_method: str = "hybrid",
) -> tuple[list[str], str, float, str | None]:
    """
    Détermine la liste des modèles à évaluer, l'URL, le timeout et la clé API
    selon les arguments CLI, la config BDD (--from-ui), ou le menu interactif.
    """
    base_url = args.base_url
    timeout = args.timeout
    api_key = args.api_key

    # 1. Mode --from-ui
    if args.from_ui:
        logger.info(f"Chargement de la configuration utilisateur (user_id={args.user_id})...")
        user_config = UserLlmConfigDao().get_by_user_id(args.user_id)
        if user_config:
            base_url = user_config.base_url
            timeout = user_config.timeout
            api_key = user_config.api_key
            model_to_use = user_config.model
            masked_key = mask_secret(api_key) if api_key else "Aucune"
            logger.info(
                f"Configuration utilisateur chargée : Modèle='{model_to_use}', "
                f"Fournisseur='{user_config.provider}', Clé={masked_key}, Timeout={timeout}s"
            )
            return [model_to_use], base_url, timeout, api_key
        else:
            logger.warning(
                f"Aucune configuration trouvée pour l'utilisateur {args.user_id}. "
                "Utilisation des valeurs par défaut."
            )

    # 2. Modèles explicites via CLI
    if args.models:
        return args.models, base_url, timeout, api_key

    if args.compare_all_local:
        installed = fetch_local_ollama_models(base_url, api_key=api_key)
        if installed:
            logger.info(f"Mode comparaison de tous les modèles disponibles : {', '.join(installed)}")
            return installed, base_url, timeout, api_key
        logger.warning("Aucun modèle détecté pour --compare-all-local. Utilisation du modèle par défaut.")
        return [default_model], base_url, timeout, api_key

    # Si l'utilisateur a passé explicitement --model en CLI
    if args.model_explicitly_set:
        return [args.model], base_url, timeout, api_key

    # 3. Menu interactif en console si TTY
    if eval_method in ("hybrid", "llm") and sys.stdin.isatty():
        installed = fetch_local_ollama_models(base_url, api_key=api_key)
        provider_label = "Ollama (local)" if ("localhost" in base_url or "127.0.0.1" in base_url) else "SSPCloud (vLLM)"
        print("\n" + "=" * 65)
        print("          SÉLECTION DU MODÈLE LLM POUR LE BENCHMARK")
        print("=" * 65)
        print(f"Fournisseur détecté : {provider_label} ({base_url})")
        if installed:
            print("Modèles disponibles :")
            for i, m in enumerate(installed, start=1):
                print(f"  [{i}] {m}")
            compare_opt = len(installed) + 1
            from_ui_opt = len(installed) + 2
            custom_opt = len(installed) + 3
            print(f"  [{compare_opt}] Comparer TOUS ces modèles (Multi-modèles)")
            print(f"  [{from_ui_opt}] Utiliser ma configuration du frontend (--from-ui)")
            print(f"  [{custom_opt}] Saisie manuelle d'un autre modèle")
            print("-" * 65)
            choice = input(f"Votre choix [1-{custom_opt}] (défaut: 1) : ").strip()

            if not choice or choice == "1":
                return [installed[0]], base_url, timeout, api_key
            try:
                c_idx = int(choice)
                if 1 <= c_idx <= len(installed):
                    return [installed[c_idx - 1]], base_url, timeout, api_key
                elif c_idx == compare_opt:
                    return installed, base_url, timeout, api_key
                elif c_idx == from_ui_opt:
                    args.from_ui = True
                    return resolve_models_to_test(args, default_model, eval_method=eval_method)
                elif c_idx == custom_opt:
                    name = input("Entrez le nom du modèle : ").strip()
                    return [name or default_model], base_url, timeout, api_key
            except ValueError:
                pass
        else:
            print(f"Aucun modèle détecté sur {provider_label}.")
            custom_name = input(f"Nom du modèle à évaluer (défaut: {default_model}) : ").strip()
            return [custom_name or default_model], base_url, timeout, api_key

    return [args.model], base_url, timeout, api_key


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
        choices=["regex", "ner", "llm", "hybrid", "regex+ner", "regex+llm", "regex+llm+ner"],
        default="regex",
        help="Méthode de détection Anonymia ('regex', 'ner', 'llm', 'hybrid')",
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
        "--models",
        nargs="+",
        default=None,
        help="Liste de modèles à comparer en une seule commande (ex: --models qwen3.5:2b ibm/granite4.2:3b)",
    )
    parser.add_argument(
        "--compare-all-local",
        action="store_true",
        help="Compare automatiquement tous les modèles installés sur l'Ollama local",
    )
    parser.add_argument(
        "--from-ui",
        action="store_true",
        help="Réutiliser directement la configuration LLM active de l'utilisateur enregistrée dans l'UI",
    )
    parser.add_argument(
        "--user-id",
        type=int,
        default=1,
        help="ID utilisateur pour --from-ui (défaut: 1)",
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
        type=Path,
        default=PROJECT_ROOT / "benchmarks" / "reports",
        help="Dossier où sauvegarder les rapports d'évaluation bruts",
    )

    # Détection si --model a été explicitement spécifié en argument CLI
    args = parser.parse_args()
    args.model_explicitly_set = any(arg.startswith("--model") and not arg.startswith("--models") for arg in sys.argv[1:])

    # 1. Résolution du fichier de données REDACT
    data_filename = (
        "pii_benchmark_sample1000.json"
        if args.split == "sample"
        else "pii_benchmark_full.json"
    )
    redact_file = PROJECT_ROOT / "data" / "external" / "redact" / data_filename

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
        languages=["FR"],
        only_disclosed=args.only_disclosed,
    )

    if args.limit:
        gold_docs = gold_docs[: args.limit]
        logger.info(f"Évaluation limitée aux {args.limit} premiers documents.")

    scorer = BenchmarkScorer(equivalence_groups=adapter.equivalence_groups)
    results_by_model: dict = {}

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

    # 3. Exécution selon la méthode
    if eval_method == "regex":
        logger.info(f"Lancement de la détection Anonymia (Mode Regex) sur {len(gold_docs)} documents...")
        pred_docs, latencies, degraded = run_anonymia_detection(gold_docs, method="regex")

        scores = {}
        for mode in ["exact", "partial", "fuzzy"]:
            scores[mode] = scorer.evaluate(gold_docs, pred_docs, mode=mode)

        results_by_model["Regex Baseline"] = {
            "method": "regex",
            "scores": scores,
            "latencies": latencies,
            "degraded_count": degraded,
        }
        print_comparison_table(results_by_model)
        print_per_type_table(scores["partial"], label="Regex Baseline")

    elif eval_method == "ner":
        logger.info(f"Lancement de la détection Anonymia (Mode Regex + NER) sur {len(gold_docs)} documents...")
        ds_ner = DetectionService(ner_detector=NerDetector())
        pred_docs, latencies, degraded = run_anonymia_detection(
            gold_docs, method="ner", detection_service=ds_ner
        )

        scores = {}
        for mode in ["exact", "partial", "fuzzy"]:
            scores[mode] = scorer.evaluate(gold_docs, pred_docs, mode=mode)

        results_by_model["Regex + NER"] = {
            "method": "ner",
            "scores": scores,
            "latencies": latencies,
            "degraded_count": degraded,
        }
        print_comparison_table(results_by_model)
        print_per_type_table(scores["partial"], label="Regex + NER")

    else:
        # Résolution des modèles à tester
        models_to_test, base_url, timeout, api_key = resolve_models_to_test(
            args, default_model, eval_method=eval_method
        )

        # Baseline Regex systématique pour la comparaison
        logger.info("Exécution de la Baseline Regex comme référence...")
        pred_regex, lat_regex, deg_regex = run_anonymia_detection(gold_docs, method="regex")
        regex_scores = {
            m: scorer.evaluate(gold_docs, pred_regex, mode=m)
            for m in ["exact", "partial", "fuzzy"]
        }
        results_by_model["Regex Baseline"] = {
            "method": "regex",
            "scores": regex_scores,
            "latencies": lat_regex,
            "degraded_count": deg_regex,
        }

        # Boucle étanche sur chaque modèle LLM
        for idx_m, model_name in enumerate(models_to_test, start=1):
            mode_desc = "Regex + LLM + NER" if eval_method == "hybrid" else "Regex + LLM"
            logger.info(
                f"\n{'=' * 78}\n"
                f"[{idx_m}/{len(models_to_test)}] Évaluation du modèle LLM ({mode_desc}) : '{model_name}'\n"
                f"{'=' * 78}"
            )

            # Instanciation isolée d'un nouveau DetectionService avec NER
            detection_service = DetectionService(ner_detector=NerDetector())
            llm_cfg = detection_service.configure_llm(
                base_url=base_url,
                model=model_name,
                timeout=min(timeout, 600.0),
                api_key=api_key,
            )

            if not llm_cfg.get("is_available"):
                installed = llm_cfg.get("installed_models", [])
                logger.warning(
                    f"[ATTENTION] Le modèle '{model_name}' n'est pas joignable ou absent sur {base_url}.\n"
                    f"Modèles détectés : {', '.join(installed) if installed else 'Aucun'}.\n"
                    "Bascule en mode dégradé (Regex seul) prévisible pour ce run."
                )

            pred_docs, latencies, degraded = run_anonymia_detection(
                docs=gold_docs,
                method=eval_method,
                detection_service=detection_service,
            )

            model_scores = {
                m: scorer.evaluate(gold_docs, pred_docs, mode=m)
                for m in ["exact", "partial", "fuzzy"]
            }

            label_prefix = f"{model_name} (LLM)" if eval_method == "llm" else f"{model_name} (Hybrid)"
            results_by_model[label_prefix] = {
                "method": eval_method,
                "model_name": model_name,
                "base_url": base_url,
                "timeout": timeout,
                "scores": model_scores,
                "latencies": latencies,
                "degraded_count": degraded,
            }

            # Purge VRAM Ollama
            if "localhost" in base_url or "127.0.0.1" in base_url:
                purge_ollama_vram(base_url, model_name)

        # Affichage comparatif en console
        print_comparison_table(results_by_model)
        for name, data in results_by_model.items():
            if data["method"] in ("hybrid", "llm"):
                print_per_type_table(data["scores"]["partial"], label=name)

    # 4. Génération du Rapport Markdown dans doc/
    doc_report_path = generate_markdown_report(
        split=args.split,
        total_documents=len(gold_docs),
        results_by_model=results_by_model,
        only_disclosed=args.only_disclosed,
        limit=args.limit,
    )
    logger.info(f"Rapport Markdown synthétique généré dans : {doc_report_path}")

    # 5. Sauvegarde du rapport JSON complet
    args.output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    report_file = args.output_dir / f"redact_{args.split}_{args.method}_{timestamp}.json"

    # Sérialisation avec masquage des secrets
    full_report = {
        "benchmark": "REDACT",
        "split": args.split,
        "method": args.method,
        "only_disclosed": args.only_disclosed,
        "total_documents": len(gold_docs),
        "results": {
            label: {
                "method": d["method"],
                "model_name": d.get("model_name"),
                "degraded_count": d.get("degraded_count", 0),
                "latencies": d.get("latencies", []),
                "scores": d["scores"],
            }
            for label, d in results_by_model.items()
        },
    }

    with open(report_file, "w", encoding="utf-8") as f:
        json.dump(full_report, f, indent=2, ensure_ascii=False)

    logger.info(f"Rapport JSON complet sauvegardé dans : {report_file}")


if __name__ == "__main__":
    main()
