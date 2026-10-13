"""
Scénarios de détection des adresses postales.

Les scénarios sur modèle réel (fixture live_detector) sont désactivés par défaut : voir
conftest.py. Une adresse est relevée d'un seul tenant (numéro, voie, code postal, commune) : le
caviardage la remplace en bloc, il n'a pas besoin de ses composants.
"""

from src.business_object.pii_type import PiiType
from src.service.llm import LlmDetector

from tests.test_service.tests_llm.fakes import FakeLlmClient, llm_answer, spans


def adresses(detector: LlmDetector, text: str, min_confidence: float = 0.5) -> list[str]:
    """Adresses postales détectées dans le texte."""
    entities = detector.detect(text)
    return spans(entities, text, PiiType.ADRESSE_POSTALE, min_confidence=min_confidence)


# Tests de formats différents
def test_adresse_postale_format_complet(live_detector):
    """Tester détection d'une adresse postale complète"""
    result = adresses(live_detector, "Jean habite au 123 rue de Paris, 75008 Paris, France")
    assert any("123" in adresse and "Paris" in adresse for adresse in result)


def test_adresse_postale_format_court(live_detector):
    """Tester détection d'une adresse courte"""
    assert adresses(live_detector, "Adresse : 45 avenue des Champs, Lyon")


def test_adresse_postale_avec_code_postal(live_detector):
    """Tester détection avec code postal"""
    result = adresses(live_detector, "Habite à 78 Boulevard Saint-Germain, 75006 Paris")
    assert any("75006" in adresse for adresse in result)


def test_adresse_postale_anglaise(live_detector):
    """Tester détection format anglais"""
    assert adresses(live_detector, "He lives at 10 Downing Street, London, UK")


def test_adresse_postale_avec_boite_postale(live_detector):
    """Tester détection avec boîte postale"""
    result = adresses(live_detector, "BP 123, 13000 Marseille")
    assert any("BP" in adresse or "boîte" in adresse.lower() for adresse in result)


# Tests de distinction contexte
def test_distinguer_adresse_postale_de_url(live_detector):
    """Tester que le LLM ne confond pas adresse postale et URL"""
    assert adresses(live_detector, "Visitez www.example.com/rue-de-paris") == []
    assert adresses(live_detector, "J'habite 5 rue de Paris à Lyon")


def test_distinguer_adresse_postale_de_localisation(live_detector):
    """Tester que le LLM distingue adresse postale d'une simple localisation"""
    # Une simple localisation ne doit pas être détectée comme adresse
    assert adresses(live_detector, "La tour Eiffel se trouve à Paris") == []
    assert adresses(live_detector, "Mon logement est au 15 avenue Montaigne, Paris")


# Tests avec mocks
def test_adresse_postale_avec_mock():
    """Tester avec un LLM simulé : l'adresse est relevée d'un seul tenant"""
    text = "J'habite au 123 rue de Paris, 75008 Paris"
    client = FakeLlmClient(llm_answer(("ADRESSE_POSTALE", "123 rue de Paris, 75008 Paris", 0.95)))

    entities = LlmDetector(client=client).detect(text)

    assert spans(entities, text, PiiType.ADRESSE_POSTALE) == ["123 rue de Paris, 75008 Paris"]
    assert entities[0].confidence == 0.95


# Tests de conformité
def test_format_sortie_valide(live_detector):
    """Tester que la sortie respecte le format attendu"""
    text = "Adresse : 42 boulevard Saint-Michel, 75005 Paris"
    entities = live_detector.detect(text)

    result = spans(entities, text, PiiType.ADRESSE_POSTALE)
    assert result
    assert all(len(adresse) > 5 for adresse in result)
    for entity in entities:
        assert entity.matches(text)
        assert 0 <= entity.confidence <= 1


def test_adresse_avec_composants(live_detector):
    """Tester extraction des composants d'adresse"""
    result = adresses(live_detector, "Je demeure au 78 place Vendôme, 75001 Paris, France")
    # Au moins certains composants doivent figurer dans l'adresse relevée
    assert any("78" in adresse or "75001" in adresse for adresse in result)


# Tests des cas invalides
def test_pas_dadresse_postale(live_detector):
    """Tester qu'il n'y a pas de faux positifs"""
    textes = [
        "La réunion est au bureau 3, étage 5",
        "Appelez le 01 23 45 67 89",
        "Je vais à la gare, près du parc",
        "Code postal : veuillez saisir votre code",
    ]

    for text in textes:
        assert adresses(live_detector, text) == []


def test_adresse_partielle(live_detector):
    """Tester que les adresses partielles ne sont pas acceptées si trop vagues"""
    textes = [
        "rue de Paris",  # Trop vague
        "75006",  # Juste le code postal
        "France",  # Juste le pays
    ]

    for text in textes:
        # Ces cas peuvent être ambigus
        assert adresses(live_detector, text, min_confidence=0.6) == []


def test_adresse_avec_bruit(live_detector):
    """Tester avec du texte bruyant"""
    result = adresses(live_detector, "Ancienne adresse: 89 rue d'Auteuil, 75016 Par\\xc3\\xads")
    assert any("75016" in adresse or "Auteuil" in adresse for adresse in result)


# Tests contextuels
def test_adresse_multiple(live_detector):
    """Tester extraction quand plusieurs adresses sont présentes"""
    text = """
    Ancienne adresse : 10 rue des Feuillants, 75001 Paris
    Nouvelle adresse : 25 rue de Rivoli, 75004 Paris
    """
    # Doit détecter au moins une adresse
    assert adresses(live_detector, text)


def test_adresse_avec_appartement(live_detector):
    """Tester adresse avec numéro d'appartement"""
    result = adresses(
        live_detector, "Habite à l'adresse 32 avenue Foch, appartement 5B, 75116 Paris"
    )
    assert any("32" in adresse for adresse in result)
    assert any("5B" in adresse or "appartement" in adresse.lower() for adresse in result)
