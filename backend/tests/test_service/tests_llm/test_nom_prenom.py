"""
Scénarios de détection des noms et prénoms.

Les scénarios sur modèle réel (fixture live_detector) sont désactivés par défaut : voir
conftest.py. Un nom complet est relevé en deux entités, PRENOM et NOM, comme le demande la
pseudonymisation (un prénom est remplacé par un prénom).
"""

from src.business_object.pii_type import PiiType
from src.service.llm import LlmDetector

from tests.test_service.tests_llm.fakes import FakeLlmClient, llm_answer, spans

NOMS = (PiiType.NOM, PiiType.PRENOM)


def noms(detector: LlmDetector, text: str, min_confidence: float = 0.5) -> list[str]:
    """Noms et prénoms détectés dans le texte."""
    return spans(detector.detect(text), text, *NOMS, min_confidence=min_confidence)


# Tests de formats différents
def test_nom_complet(live_detector):
    """Tester détection d'un nom complet (prénom + nom)"""
    result = noms(live_detector, "Je m'appelle Jean Dupont")
    assert result
    assert any("Jean" in nom or "Dupont" in nom for nom in result)


def test_nom_avec_tirets(live_detector):
    """Tester détection d'un nom avec tirets"""
    assert noms(live_detector, "Son nom est Jean-Pierre Martin-Dufour")


def test_nom_avec_apostrophe(live_detector):
    """Tester détection d'un nom avec apostrophe"""
    result = noms(live_detector, "Il s'appelle Jean d'Artagnan")
    assert any("Artagnan" in nom for nom in result)


def test_nom_simple(live_detector):
    """Tester détection d'un nom simple"""
    result = noms(live_detector, "Nom : Dupont")
    assert any("Dupont" in nom for nom in result)


def test_prenom_seul(live_detector):
    """Tester détection d'un prénom seul"""
    assert noms(live_detector, "Prénom : Marie")


def test_nom_avec_particule(live_detector):
    """Tester détection d'un nom avec particule"""
    result = noms(live_detector, "Monsieur de la Fontaine")
    assert any("Fontaine" in nom for nom in result)


def test_nom_anglais(live_detector):
    """Tester détection format anglais"""
    assert noms(live_detector, "His name is John Smith")


def test_nom_avec_initiales(live_detector):
    """Tester détection d'un nom avec initiales"""
    assert noms(live_detector, "J. Dupont ou Jean D.")


# Tests de distinction contexte
def test_distinguer_nom_de_lieu(live_detector):
    """Tester que le LLM ne confond pas nom et lieu"""
    # "Paris" seul dans un contexte de lieu ne doit pas être détecté comme nom
    assert noms(live_detector, "La tour Eiffel se trouve à Paris") == []
    assert noms(live_detector, "Je m'appelle Paris Hilton")


def test_distinguer_nom_de_fonction(live_detector):
    """Tester que le LLM distingue nom et fonction"""
    # "directeur" seul ne doit pas être détecté comme nom
    assert noms(live_detector, "Le directeur a annoncé la décision") == []
    assert noms(live_detector, "Le directeur Martin a annoncé la décision")


def test_distinguer_nom_de_titre(live_detector):
    """Tester que le LLM ne détecte que le nom, pas le titre"""
    result = noms(live_detector, "Dr Jean Dubois")
    assert any("Jean" in nom or "Dubois" in nom for nom in result)
    # Le titre ne doit pas être inclus
    assert not any(nom.startswith("Dr") for nom in result)


def test_distinguer_nom_de_marque(live_detector):
    """Tester que le LLM distingue un nom propre d'une marque"""
    # "Microsoft" ne doit pas être détecté comme nom personnel (c'est une ENTREPRISE)
    assert noms(live_detector, "Il travaille chez Microsoft") == []
    assert noms(live_detector, "Michel travaille chez Dupont")


# Tests avec mocks
def test_nom_avec_mock():
    """Tester avec un LLM simulé : le nom complet est découpé en prénom et nom"""
    text = "Je m'appelle Jean Dupont"
    client = FakeLlmClient(llm_answer(("PRENOM", "Jean", 0.95), ("NOM", "Dupont", 0.95)))

    entities = LlmDetector(client=client).detect(text)

    assert spans(entities, text, PiiType.PRENOM) == ["Jean"]
    assert spans(entities, text, PiiType.NOM) == ["Dupont"]
    assert all(entity.confidence == 0.95 for entity in entities)


# Tests de conformité
def test_format_sortie_valide(live_detector):
    """Tester que la sortie respecte le format attendu"""
    text = "Nom : Albert Einstein"
    entities = live_detector.detect(text)

    result = spans(entities, text, *NOMS)
    assert result
    assert all(len(nom) > 2 for nom in result)
    for entity in entities:
        assert entity.matches(text)
        assert entity.detector == "LlmDetector"
        assert 0 <= entity.confidence <= 1


def test_nom_avec_composants(live_detector):
    """Tester extraction des composants du nom"""
    text = "Madame Marie Antoinette Beaumont"
    types = {entity.pii_type for entity in live_detector.detect(text)}
    # Au moins certains composants doivent être extraits
    assert types & set(NOMS)


# Tests des cas invalides
def test_pas_de_nom(live_detector):
    """Tester qu'il n'y a pas de faux positifs"""
    textes = [
        "La réunion est au bureau 3, étage 5",
        "Appelez le 01 23 45 67 89",
        "Je vais à la gare, près du parc",
        "Code postal : veuillez saisir votre code",
    ]

    for text in textes:
        assert noms(live_detector, text) == []


def test_nom_trop_court(live_detector):
    """Tester que les noms trop courts ne sont pas acceptés"""
    textes = [
        "A",  # Juste une lettre
        "AB",  # Juste deux lettres
        "a",  # Minuscule
    ]

    for text in textes:
        assert noms(live_detector, text, min_confidence=0.6) == []


def test_nom_avec_bruit(live_detector):
    """Tester avec du texte bruyant"""
    result = noms(live_detector, "Nom: Jean-Luc Dup\\xc3\\xb4t")
    assert any("Jean" in nom or "Dup" in nom for nom in result)


# Tests contextuels
def test_nom_multiple(live_detector):
    """Tester extraction quand plusieurs noms sont présents"""
    text = """
    Personne 1 : Jean Dupont
    Personne 2 : Marie Martin
    """
    assert noms(live_detector, text)


def test_nom_dans_phrase(live_detector):
    """Tester détection d'un nom dans une phrase naturelle"""
    result = noms(live_detector, "Bonjour, je m'appelle Sophie Leclerc et j'habite à Lyon.")
    assert any("Sophie" in nom or "Leclerc" in nom for nom in result)


def test_nom_avec_numero_client(live_detector):
    """Tester que le numéro de client n'est pas confondu avec un nom"""
    result = noms(live_detector, "Client : 12345 - Nom : Pierre Bernard")
    assert any("Pierre" in nom or "Bernard" in nom for nom in result)
    assert not any("12345" in nom for nom in result)
