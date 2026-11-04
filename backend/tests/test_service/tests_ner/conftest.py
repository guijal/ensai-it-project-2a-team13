import os

import pytest
from src.service.ner_detector import NerDetector


@pytest.fixture(scope="session")
def live_ner() -> NerDetector:
    """
    Détecteur branché sur le vrai modèle spaCy, pour les scénarios de bout en bout.

    Ces scénarios sont désactivés par défaut : la CI n'installe pas le modèle (570 Mo). Pour les
    lancer, une fois le modèle installé (uv sync --project backend --extra ner) :

        NER_LIVE_TESTS=1 uv run --project backend pytest backend/tests/test_service/tests_ner
    """
    if os.getenv("NER_LIVE_TESTS") != "1":
        pytest.skip("scénarios sur modèle réel désactivés (NER_LIVE_TESTS=1 pour les lancer)")
    detector = NerDetector()
    if not detector.is_available():
        pytest.skip("modèle NER non installé")
    return detector
