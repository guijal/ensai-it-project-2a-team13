"""Configuration pytest pour les tests d'Anonymia.

Garantit l'étanchéité des tests :
- Utilisation d'une base de données SQLite temporaire et isolée pour chaque session de test.
- Protection stricte de la base de données locale (data/anonymia.db) contre toute pollution.
"""

import os

import pytest

from utils.env_variables import load_environment_variables

load_environment_variables()


@pytest.fixture(autouse=True, scope="function")
def isolate_test_database(tmp_path, monkeypatch, request):
    """Garantit qu'aucun test n'écrit dans la vraie base de données de dev data/anonymia.db (GEN-4)."""
    if "postgres" in request.keywords:
        yield
        return

    from src.dao.db_connection import DBConnection

    test_db = tmp_path / "test_anonymia.db"
    monkeypatch.setenv("SQLITE_DB_PATH", str(test_db))
    monkeypatch.setenv("POSTGRES_HOST", "")
    monkeypatch.setenv("SEED_DEMO_DATA", "true")

    from pathlib import Path

    # Réinitialisation de l'instance singleton
    DBConnection.reset_instance()
    yield
    DBConnection.reset_instance()
    data_dir = Path(__file__).resolve().parents[1] / "data"
    for pattern in ["target_*.db", "test_*.db"]:
        for p in data_dir.glob(pattern):
            try:
                p.unlink(missing_ok=True)
            except Exception:
                pass


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "llm: test dépendant du LLM (API OpenAI ou Ollama), résultat non déterministe",
    )
    config.addinivalue_line(
        "markers",
        "postgres: test d'intégration sur PostgreSQL réel",
    )


@pytest.fixture(scope="session")
def detect():
    if os.getenv("LLM_LIVE_TESTS") != "1":
        pytest.skip("scénarios sur modèle réel désactivés (LLM_LIVE_TESTS=1 pour les lancer)")
    from src.service.llm import LlmDetector

    detector = LlmDetector()
    if not detector.is_available():
        pytest.skip("modèle de langage injoignable")

    def _detect(texte):
        entities = detector.detect(texte)
        return [(e.pii_type.value, texte[e.start : e.end]) for e in entities]

    return _detect


def _norm(s):
    return s.lower().strip(" .,;:!?\"'«»@")


@pytest.fixture
def verifier(detect):
    """verifier(texte, label, attendus)

    - `attendus` non vide : chaque valeur doit être reconnue avec ce label ;
    - `attendus` vide     : rien ne doit être reconnu avec ce label.
    Comparaison tolérante : le LLM peut inclure ou omettre un article ou un préfixe.
    """

    def _verifier(texte, label, attendus):
        trouves = [_norm(surface) for lab, surface in detect(texte) if lab == label]

        if not attendus:
            assert not trouves, f"Aucun {label} attendu dans {texte!r}, trouvé : {trouves}"
            return

        for attendu in attendus:
            a = _norm(attendu)
            assert any(a in t or t in a for t in trouves if t), (
                f"{attendu!r} non reconnu comme {label} dans {texte!r} (trouvé : {trouves})"
            )

    return _verifier
