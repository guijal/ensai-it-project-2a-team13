import json
from datetime import datetime
from unittest.mock import patch

from src.service.llm import detecteur_date_naissance


# Tests de formats différents
def test_date_naissance_format_francais():
    """Tester détection en format français"""
    text = "Jean est né le 15 juillet 1990 à Paris"
    result = detecteur_date_naissance(text)
    assert result is not None
    assert result["type"] == "date_naissance"
    assert result["valeur"] == "1990-07-15"


def test_date_naissance_format_numerique():
    """Tester détection format DD/MM/YYYY"""
    text = "Date de naissance : 25/12/1992"
    result = detecteur_date_naissance(text)
    assert result is not None
    assert result["valeur"] == "1992-12-25"


def test_date_naissance_format_anglais():
    """Tester détection format anglais"""
    text = "Born on March 22, 1985 in London"
    result = detecteur_date_naissance(text)
    assert result is not None
    assert result["valeur"] == "1985-03-22"


# Tests de distinction contexte
def test_distinguer_date_naissance_de_date_reunion():
    """Tester que le LLM ne confond pas naissance et réunion"""
    text_reunion = "La réunion est prévue le 15 mars 2024"
    text_naissance = "Jean est né le 15 mars 1990"

    result_reunion = detecteur_date_naissance(text_reunion)
    result_naissance = detecteur_date_naissance(text_naissance)

    assert result_reunion is None or result_reunion.get("confiance", 0) < 0.5
    assert result_naissance is not None
    assert result_naissance["type"] == "date_naissance"


# Tests avec mocks
@patch('src.service.llm.appel_llm')
def test_date_naissance_avec_mock(mock_llm):
    """Tester avec un LLM mocké"""
    mock_llm.return_value = json.dumps({
        "date": "1990-07-15",
        "confiance": 0.95
    })
    text = "Jean est né le 15 juillet 1990"

    result = detecteur_date_naissance(text)
    assert result["valeur"] == "1990-07-15"
    assert result["confiance"] == 0.95


# Tests de conformité
def test_format_sortie_valide():
    """Tester que la sortie respecte le format attendu"""
    text = "Nathalie née le 23 novembre 1988"
    result = detecteur_date_naissance(text)

    assert "valeur" in result
    assert "type" in result
    assert result["type"] == "date_naissance"
    assert "confiance" in result
    assert 0 <= result["confiance"] <= 1

    # Valider format ISO
    datetime.fromisoformat(result["valeur"])


def test_date_plausible():
    """Tester que la date est valide (pas futur, pas avant 1900)"""
    text = "Marie est née le 5 juin 1995"
    result = detecteur_date_naissance(text)

    date_obj = datetime.fromisoformat(result["valeur"])
    assert 1900 <= date_obj.year <= datetime.now().year
    assert date_obj <= datetime.now()


# Tests des cas invalides
def test_pas_de_date_naissance():
    """Tester que pas de faux positifs"""
    textes = [
        "La Révolution française a eu lieu en 1789",
        "Le film sort le 25 décembre 2024",
        "Réunion le 15 janvier à 14h"
    ]

    for text in textes:
        result = detecteur_date_naissance(text)
        assert result is None or result.get("confiance", 0) < 0.5


def test_date_ambigue():
    """Tester que le LLM gère les dates ambiguës"""
    text = "Rendez-vous le 03/04/2023"  # Ambigu : 3 avril ou 4 mars ?
    result = detecteur_date_naissance(text)

    assert result is None or result.get("confiance", 0) < 0.6
