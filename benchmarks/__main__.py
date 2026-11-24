"""
Point d'entrée unique et simplifié pour la suite de benchmarks Anonymia.

Exemples d'utilisation :
  # Lancement interactif (choix du benchmark, modèle sauvegardé dans .env) :
  uv run --project backend python -m benchmarks

  # Lancement direct du Corpus Enseignant (68 documents courts) :
  uv run --project backend python -m benchmarks --benchmark prof

  # Lancement direct du benchmark REDACT :
  uv run --project backend python -m benchmarks --benchmark redact

  # Changement de modèle (sauvegardé automatiquement dans .env pour les prochains runs) :
  uv run --project backend python -m benchmarks --benchmark prof --model ibm/granite4.2:3b
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

# Ajouter la racine et le dossier backend au PYTHONPATH
CURRENT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = CURRENT_DIR.parent
BACKEND_DIR = PROJECT_ROOT / "backend"

sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(BACKEND_DIR))

from benchmarks.env_helper import get_current_model, save_model_to_env
from benchmarks.run_redact_benchmark import fetch_local_ollama_models

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("benchmarks")


def interactive_selection() -> tuple[str, str, str | None]:
    """Propose un menu interactif simple et convivial en console."""
    print("\n" + "=" * 65)
    print("                 ANONYMIA BENCHMARK SUITE")
    print("=" * 65)

    # 1. Choix du benchmark
    print("\n1. Quel benchmark souhaitez-vous exécuter ?")
    print("  [1] Corpus Enseignant (68 documents courts - Recommandé en local)")
    print("  [2] Benchmark REDACT (FR - Corpus long standard international)")
    print("  [3] Exécuter les deux benchmarks")
    bench_choice = input("Votre choix [1-3] (défaut: 1) : ").strip() or "1"

    if bench_choice == "2":
        selected_bench = "redact"
    elif bench_choice == "3":
        selected_bench = "all"
    else:
        selected_bench = "prof"

    # 2. Choix de la méthode
    print("\n2. Méthode d'évaluation :")
    print("  [1] Regex seul (Déterministe - Haute vitesse)")
    print("  [2] Regex + NER (Modèle spaCy local - Rapide sans LLM)")
    print("  [3] Regex + LLM (Modèle LLM souverain sans NER)")
    print("  [4] Regex + LLM + NER (Hybride complet - LLM souverain + NER local)")
    method_choice = input("Votre choix [1-4] (défaut: 4) : ").strip() or "4"
    method_map = {
        "1": "regex",
        "2": "ner",
        "3": "llm",
        "4": "hybrid",
    }
    selected_method = method_map.get(method_choice, "hybrid")

    selected_model: str | None = None
    if selected_method in ("llm", "hybrid"):
        current_env_model = get_current_model("gemma4:e4b")
        base_url = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1")
        api_key = os.getenv("LLM_API_KEY") or None
        installed_models = fetch_local_ollama_models(base_url, api_key=api_key)

        print(f"\n3. Choix du modèle LLM :")
        print(f"Modèle actuel dans .env : '{current_env_model}'")
        if installed_models:
            provider_label = "Ollama local" if ("localhost" in base_url or "127.0.0.1" in base_url) else "SSPCloud"
            print(f"Modèles disponibles sur {provider_label} ({base_url}) :")
            for i, m in enumerate(installed_models, start=1):
                marker = " (actuel)" if m == current_env_model else ""
                print(f"  [{i}] {m}{marker}")
            custom_idx = len(installed_models) + 1
            print(f"  [{custom_idx}] Saisir manuellement un autre nom de modèle")

            m_choice = input(f"Votre choix [1-{custom_idx}] (défaut: 1) : ").strip() or "1"
            try:
                idx = int(m_choice)
                if 1 <= idx <= len(installed_models):
                    selected_model = installed_models[idx - 1]
                elif idx == custom_idx:
                    selected_model = input("Nom du modèle : ").strip() or current_env_model
            except ValueError:
                selected_model = current_env_model
        else:
            m_input = input(f"Nom du modèle LLM à utiliser (défaut: {current_env_model}) : ").strip()
            selected_model = m_input or current_env_model

        # Persistance dans .env
        save_model_to_env(selected_model)
        print(f"[OK] Modèle '{selected_model}' mémorisé dans votre fichier .env pour les prochains runs.")

    return selected_bench, selected_method, selected_model


def main():
    parser = argparse.ArgumentParser(
        description="Suite unifiée de benchmarks PII pour Anonymia",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument(
        "--benchmark",
        choices=["prof", "redact", "all"],
        default=None,
        help="Choix du benchmark :\n"
             "  'prof'   : Corpus Enseignant (68 documents courts réels - Recommandé local)\n"
             "  'redact' : Benchmark standard REDACT FR\n"
             "  'all'    : Exécute les deux benchmarks à la suite",
    )
    parser.add_argument(
        "--method",
        choices=["regex", "ner", "llm", "hybrid", "regex+ner", "regex+llm", "regex+llm+ner"],
        default=None,
        help="Méthode de détection :\n"
             "  'regex'           : Regex seul\n"
             "  'ner' / 'regex+ner' : Regex + NER spaCy local\n"
             "  'llm' / 'regex+llm' : Regex + LLM souverain (sans NER)\n"
             "  'hybrid' / 'regex+llm+ner' : Regex + LLM + NER local",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Nom du modèle LLM souverain. Sera automatiquement sauvegardé dans .env.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Limiter l'évaluation aux N premiers documents (test rapide)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=None,
        help="Timeout maximal par document en secondes (max 600s)",
    )
    parser.add_argument(
        "--split",
        choices=["sample", "full"],
        default="sample",
        help="Sous-ensemble REDACT ('sample' 40 docs ou 'full' 543 docs)",
    )
    parser.add_argument(
        "--cercles",
        type=str,
        default="1,2",
        help="Cercles de sensibilité pour le corpus enseignant (défaut: '1,2')",
    )

    args, extra_args = parser.parse_known_args()

    # Si l'utilisateur fournit explicitement un modèle en CLI, on le sauvegarde dans .env
    if args.model:
        save_model_to_env(args.model)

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

    # 1. Résolution des choix (CLI ou menu interactif)
    if args.benchmark is None and sys.stdin.isatty():
        chosen_bench, chosen_method, chosen_model = interactive_selection()
        args.benchmark = chosen_bench
        args.method = chosen_method
        if chosen_model:
            args.model = chosen_model
    else:
        # Valeurs par défaut en mode non-interactif
        if args.benchmark is None:
            args.benchmark = "prof"
        if args.method is None:
            args.method = "regex"

    if args.method:
        args.method = method_alias_map.get(args.method.lower(), args.method)

    current_model = args.model or get_current_model("gemma4:e4b")
    timeout = args.timeout or float(os.getenv("LLM_TIMEOUT", "180.0"))

    method_display_names = {
        "regex": "REGEX SEUL",
        "ner": "REGEX + NER",
        "llm": "REGEX + LLM",
        "hybrid": "REGEX + LLM + NER",
    }
    display_method = method_display_names.get(args.method, args.method.upper())

    print("\n" + "=" * 65)
    print(f"Lancement Benchmark : {args.benchmark.upper()} | Méthode : {display_method}")
    if args.method in ("llm", "hybrid"):
        print(f"Modèle configuré (.env) : {current_model} | Timeout max : {timeout}s")
    print("=" * 65 + "\n")

    # 2. Exécution du benchmark Corpus Enseignant (nouveau runner modulaire avec checkpointing)
    if args.benchmark in {"prof", "all"}:
        logger.info("--- Démarrage du Benchmark Corpus Enseignant (68 documents courts) ---")
        from benchmarks.prof.__main__ import main as run_prof_modular

        prof_argv = ["run", "--method", args.method]
        if args.method in ("llm", "hybrid"):
            prof_argv += ["--model", current_model, "--timeout", str(timeout)]
        if args.limit:
            prof_argv += ["--limit", str(args.limit)]

        exit_code = run_prof_modular(prof_argv + extra_args)
        if exit_code != 0:
            sys.exit(exit_code)

    # 3. Exécution du benchmark REDACT (nouveau runner modulaire avec checkpointing)
    if args.benchmark in {"redact", "all"}:
        logger.info("--- Démarrage du Benchmark REDACT (Corpus international) ---")
        from benchmarks.redact.__main__ import main as run_redact_modular

        redact_argv = ["run", "--split", args.split, "--method", args.method]
        if args.method in ("llm", "hybrid"):
            redact_argv += ["--model", current_model, "--timeout", str(timeout)]
        if args.limit:
            redact_argv += ["--limit", str(args.limit)]

        exit_code = run_redact_modular(redact_argv + extra_args)
        if exit_code != 0:
            sys.exit(exit_code)


if __name__ == "__main__":
    main()
