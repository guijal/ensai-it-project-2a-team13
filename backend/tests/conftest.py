"""Configuration pytest pour les tests de reconnaissance d'Anonymia.

Le module de détection n'existe pas encore : TOUTE l'adaptation au vrai code
se fait ici, dans la fixture `detect`. Les tests, eux, ne changent pas.

Contrat attendu par les tests :
    detect(texte: str) -> list[tuple[str, str]]
    chaque élément = (label, texte_détecté), par exemple ("VILLE", "Rennes")

Labels utilisés : VILLE, POSTE, PSEUDO, ENTREPRISE, NATIONALITE, DATE, ASSOCIATION
"""
import pytest

from utils.env_variables import load_environment_variables

load_environment_variables()


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "llm: test dépendant du LLM (API OpenAI ou Ollama), résultat non déterministe",
    )


@pytest.fixture(scope="session")
def detect():
    import os
    if os.getenv("LLM_LIVE_TESTS") != "1":
        pytest.skip("scénarios sur modèle réel désactivés (LLM_LIVE_TESTS=1 pour les lancer)")
    from src.service.llm import LlmDetector
    detector = LlmDetector()
    if not detector.is_available():
        pytest.skip("modèle de langage injoignable")

    def _detect(texte):
        entities = detector.detect(texte)
        return [(e.pii_type.value, texte[e.start:e.end]) for e in entities]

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
