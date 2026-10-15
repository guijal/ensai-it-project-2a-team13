from utils.env_variables import load_environment_variables

load_environment_variables()

"""Configuration pytest pour les tests de reconnaissance d'Anonymia.

Le module de détection n'existe pas encore : TOUTE l'adaptation au vrai code
se fait ici, dans la fixture `detect`. Les tests, eux, ne changent pas.

Contrat attendu par les tests :
    detect(texte: str) -> list[tuple[str, str]]
    chaque élément = (label, texte_détecté), par exemple ("VILLE", "Rennes")

Labels utilisés : VILLE, POSTE, PSEUDO, ENTREPRISE, NATIONALITE, DATE, ASSOCIATION
"""
import pytest


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "llm: test dépendant du LLM (API OpenAI ou Ollama), résultat non déterministe",
    )


@pytest.fixture(scope="session")
def detect():
    # TODO : adapter l'import au vrai chemin du module (nom actuel = hypothèse
    # issue du diagramme de séquence : LLM NER Adapter).
    from anonymia.detectors.llm import detect_contextual_pii_online

    def _detect(texte):
        spans = detect_contextual_pii_online(texte)
        # TODO : adapter les noms d'attributs de vos spans (label, start, end)
        return [(s.label, texte[s.start:s.end]) for s in spans]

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