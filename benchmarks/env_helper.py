"""
Utilitaire de gestion et de persistance des variables LLM dans le fichier .env
pour la suite de benchmarks d'Anonymia.
"""
from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path

import dotenv

logger = logging.getLogger("benchmarks.env_helper")
PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"
ENV_EXAMPLE = PROJECT_ROOT / ".env.example"


def ensure_env_file_exists() -> Path:
    """Vérifie que le fichier .env existe, sinon le crée depuis .env.example."""
    if not ENV_FILE.exists():
        if ENV_EXAMPLE.exists():
            shutil.copy(ENV_EXAMPLE, ENV_FILE)
            logger.info("Fichier .env initialisé à partir de .env.example.")
        else:
            ENV_FILE.write_text("# Configuration Anonymia\n", encoding="utf-8")
            logger.info("Nouveau fichier .env créé à la racine du projet.")
    return ENV_FILE


def get_current_model(default: str = "qwen3.5:2b") -> str:
    """Récupère le modèle actuellement configuré dans l'environnement ou .env."""
    ensure_env_file_exists()
    dotenv.load_dotenv(ENV_FILE, override=False)
    return os.getenv("LLM_MODEL") or default


def save_model_to_env(
    model_name: str,
    base_url: str | None = None,
    timeout: float | None = None,
) -> None:
    """
    Persiste le modèle sélectionné (et optionnellement base_url et timeout)
    dans le fichier .env à la racine du projet.
    """
    env_path = ensure_env_file_exists()

    dotenv.set_key(str(env_path), "LLM_MODEL", model_name, quote_mode="never")
    os.environ["LLM_MODEL"] = model_name

    if base_url:
        dotenv.set_key(str(env_path), "LLM_BASE_URL", base_url, quote_mode="never")
        os.environ["LLM_BASE_URL"] = base_url

    if timeout is not None:
        dotenv.set_key(str(env_path), "LLM_TIMEOUT", str(timeout), quote_mode="never")
        os.environ["LLM_TIMEOUT"] = str(timeout)

    logger.info("Modèle '%s' sauvegardé dans le fichier .env.", model_name)
