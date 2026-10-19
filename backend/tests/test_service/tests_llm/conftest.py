import os

import pytest
from src.service.llm import LlmDetector


@pytest.fixture(scope="session")
def live_detector() -> LlmDetector:
    """
    Détecteur branché sur le vrai modèle, pour les scénarios de bout en bout.

    Ces scénarios sont désactivés par défaut : la CI n'a pas de modèle, et un modèle de langage
    n'est pas déterministe. Pour les lancer, avec Ollama ou SSPCloud configuré dans .env :

        LLM_LIVE_TESTS=1 uv run --project backend pytest backend/tests/test_service/tests_llm
    """
    if os.getenv("LLM_LIVE_TESTS") != "1":
        pytest.skip("scénarios sur modèle réel désactivés (LLM_LIVE_TESTS=1 pour les lancer)")
    detector = LlmDetector()
    if not detector.is_available():
        pytest.skip("modèle de langage injoignable")
    return detector
