"""
Scénarios de détection des dates de naissance.

Les scénarios sur modèle réel (fixture live_detector) sont désactivés par défaut : voir
conftest.py. La date est relevée telle qu'elle est écrite (« 15 juillet 1990 ») et non convertie
au format ISO : le caviardage remplace un passage du document, il a besoin de sa position, pas de
sa valeur. Une date que le modèle reformulerait (« 1990-07-15 ») ne figure d'ailleurs pas dans le
document : elle serait rejetée comme une invention.
"""

from src.business_object.pii_type import PiiType
from src.service.llm import LlmDetector

from tests.test_service.tests_llm.fakes import FakeLlmClient, llm_answer, spans


def dates_naissance(detector: LlmDetector, text: str, min_confidence: float = 0.5) -> list[str]:
    """Dates de naissance détectées dans le texte."""
    entities = detector.detect(text)
    return spans(entities, text, PiiType.DATE_NAISSANCE, min_confidence=min_confidence)


# Tests de formats différents
def test_date_naissance_format_francais(live_detector):
    """Tester détection en format français"""
    result = dates_naissance(live_detector, "Jean est né le 15 juillet 1990 à Paris")
    assert any("15 juillet 1990" in date for date in result)


def test_date_naissance_format_numerique(live_detector):
    """Tester détection format DD/MM/YYYY"""
    result = dates_naissance(live_detector, "Date de naissance : 25/12/1992")
    assert any("25/12/1992" in date for date in result)


def test_date_naissance_format_anglais(live_detector):
    """Tester détection format anglais"""
    result = dates_naissance(live_detector, "Born on March 22, 1985 in London")
    assert any("March 22, 1985" in date for date in result)


# Tests de distinction contexte
def test_distinguer_date_naissance_de_date_reunion(live_detector):
    """Tester que le LLM ne confond pas naissance et réunion"""
    assert dates_naissance(live_detector, "La réunion est prévue le 15 mars 2024") == []
    assert dates_naissance(live_detector, "Jean est né le 15 mars 1990")


# Tests avec mocks
def test_date_naissance_avec_mock():
    """Tester avec un LLM simulé : la date est relevée telle qu'elle est écrite"""
    text = "Jean est né le 15 juillet 1990"
    client = FakeLlmClient(llm_answer(("DATE_NAISSANCE", "15 juillet 1990", 0.95)))

    entities = LlmDetector(client=client).detect(text)

    assert spans(entities, text, PiiType.DATE_NAISSANCE) == ["15 juillet 1990"]
    assert entities[0].confidence == 0.95


def test_date_reformulee_par_le_modele_rejetee():
    """Une date convertie au format ISO ne figure pas dans le document : c'est une invention"""
    text = "Jean est né le 15 juillet 1990"
    client = FakeLlmClient(llm_answer(("DATE_NAISSANCE", "1990-07-15", 0.95)))

    assert LlmDetector(client=client).detect(text) == []


# Tests de conformité
def test_format_sortie_valide(live_detector):
    """Tester que la sortie respecte le format attendu"""
    text = "Nathalie née le 23 novembre 1988"
    entities = live_detector.detect(text)

    result = spans(entities, text, PiiType.DATE_NAISSANCE)
    assert any("1988" in date for date in result)
    for entity in entities:
        assert entity.matches(text)
        assert 0 <= entity.confidence <= 1


def test_date_plausible(live_detector):
    """Tester que la date relevée est bien celle du texte"""
    result = dates_naissance(live_detector, "Marie est née le 5 juin 1995")
    assert any("5 juin 1995" in date for date in result)


# Tests des cas invalides
def test_pas_de_date_naissance(live_detector):
    """Tester que pas de faux positifs"""
    textes = [
        "La Révolution française a eu lieu en 1789",
        "Le film sort le 25 décembre 2024",
        "Réunion le 15 janvier à 14h",
    ]

    for text in textes:
        assert dates_naissance(live_detector, text) == []


def test_date_ambigue(live_detector):
    """Tester que le LLM gère les dates ambiguës"""
    # Ambigu : 3 avril ou 4 mars ? Et rien n'indique une naissance
    assert dates_naissance(live_detector, "Rendez-vous le 03/04/2023", min_confidence=0.6) == []
