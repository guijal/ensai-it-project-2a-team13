import json
from unittest.mock import patch

from src.service.llm import detecteur_adresse_postale


# Tests de formats différents
def test_adresse_postale_format_complet():
    """Tester détection d'une adresse postale complète"""
    text = "Jean habite au 123 rue de Paris, 75008 Paris, France"
    result = detecteur_adresse_postale(text)
    assert result is not None
    assert result["type"] == "adresse_postale"
    assert "123" in result["valeur"]
    assert "Paris" in result["valeur"]


def test_adresse_postale_format_court():
    """Tester détection d'une adresse courte"""
    text = "Adresse : 45 avenue des Champs, Lyon"
    result = detecteur_adresse_postale(text)
    assert result is not None
    assert result["type"] == "adresse_postale"


def test_adresse_postale_avec_code_postal():
    """Tester détection avec code postal"""
    text = "Habite à 78 Boulevard Saint-Germain, 75006 Paris"
    result = detecteur_adresse_postale(text)
    assert result is not None
    assert "75006" in result["valeur"] or "6" in result["valeur"]


def test_adresse_postale_anglaise():
    """Tester détection format anglais"""
    text = "He lives at 10 Downing Street, London, UK"
    result = detecteur_adresse_postale(text)
    assert result is not None
    assert result["type"] == "adresse_postale"


def test_adresse_postale_avec_boite_postale():
    """Tester détection avec boîte postale"""
    text = "BP 123, 13000 Marseille"
    result = detecteur_adresse_postale(text)
    assert result is not None
    assert "BP" in result["valeur"] or "boîte" in result["valeur"].lower()


# Tests de distinction contexte
def test_distinguer_adresse_postale_de_url():
    """Tester que le LLM ne confond pas adresse postale et URL"""
    text_url = "Visitez www.example.com/rue-de-paris"
    text_adresse = "J'habite 5 rue de Paris à Lyon"

    result_url = detecteur_adresse_postale(text_url)
    result_adresse = detecteur_adresse_postale(text_adresse)

    assert result_url is None or result_url.get("confiance", 0) < 0.5
    assert result_adresse is not None
    assert result_adresse["type"] == "adresse_postale"


def test_distinguer_adresse_postale_de_localisation():
    """Tester que le LLM distingue adresse postale d'une simple localisation"""
    text_lieu = "La tour Eiffel se trouve à Paris"
    text_adresse = "Mon logement est au 15 avenue Montaigne, Paris"

    result_lieu = detecteur_adresse_postale(text_lieu)
    result_adresse = detecteur_adresse_postale(text_adresse)

    # Une simple localisation ne doit pas être détectée comme adresse
    assert result_lieu is None or result_lieu.get("confiance", 0) < 0.5
    assert result_adresse is not None


# Tests avec mocks
@patch('src.service.llm.appel_llm')
def test_adresse_postale_avec_mock(mock_llm):
    """Tester avec un LLM mocké"""
    mock_llm.return_value = json.dumps({
        "adresse": "123 rue de Paris, 75008 Paris",
        "numero": "123",
        "rue": "rue de Paris",
        "code_postal": "75008",
        "ville": "Paris",
        "confiance": 0.95
    })
    text = "J'habite au 123 rue de Paris, 75008 Paris"

    result = detecteur_adresse_postale(text)
    assert result["ville"] == "Paris"
    assert result["code_postal"] == "75008"
    assert result["confiance"] == 0.95


# Tests de conformité
def test_format_sortie_valide():
    """Tester que la sortie respecte le format attendu"""
    text = "Adresse : 42 boulevard Saint-Michel, 75005 Paris"
    result = detecteur_adresse_postale(text)

    assert "valeur" in result
    assert "type" in result
    assert result["type"] == "adresse_postale"
    assert "confiance" in result
    assert 0 <= result["confiance"] <= 1
    assert isinstance(result["valeur"], str)
    assert len(result["valeur"]) > 5


def test_adresse_avec_composants():
    """Tester extraction des composants d'adresse"""
    text = "Je demeure au 78 place Vendôme, 75001 Paris, France"
    result = detecteur_adresse_postale(text)

    assert result is not None
    # Au moins certains composants doivent être extraits
    composants = ["numero", "rue", "code_postal", "ville"]
    assert any(key in result for key in composants)


# Tests des cas invalides
def test_pas_dadresse_postale():
    """Tester qu'il n'y a pas de faux positifs"""
    textes = [
        "La réunion est au bureau 3, étage 5",
        "Appelez le 01 23 45 67 89",
        "Je vais à la gare, près du parc",
        "Code postal : veuillez saisir votre code"
    ]

    for text in textes:
        result = detecteur_adresse_postale(text)
        assert result is None or result.get("confiance", 0) < 0.5


def test_adresse_partielle():
    """Tester que les adresses partielles ne sont pas acceptées si trop vagues"""
    textes = [
        "rue de Paris",  # Trop vague
        "75006",  # Juste le code postal
        "France"  # Juste le pays
    ]

    for text in textes:
        result = detecteur_adresse_postale(text)
        # Ces cas peuvent être ambigus
        assert result is None or result.get("confiance", 0) < 0.6


def test_adresse_avec_bruit():
    """Tester avec du texte bruyant"""
    text = "Ancienne adresse: 89 rue d'Auteuil, 75016 Par\\xc3\\xads"
    result = detecteur_adresse_postale(text)

    assert result is not None
    assert "75016" in result["valeur"] or "16" in result["valeur"]


# Tests contextuels
def test_adresse_multiple():
    """Tester extraction quand plusieurs adresses sont présentes"""
    text = """
    Ancienne adresse : 10 rue des Feuillants, 75001 Paris
    Nouvelle adresse : 25 rue de Rivoli, 75004 Paris
    """

    result = detecteur_adresse_postale(text)
    # Doit détecter au moins une adresse
    assert result is not None
    assert result["type"] == "adresse_postale"


def test_adresse_avec_appartement():
    """Tester adresse avec numéro d'appartement"""
    text = "Habite à l'adresse 32 avenue Foch, appartement 5B, 75116 Paris"
    result = detecteur_adresse_postale(text)

    assert result is not None
    assert "32" in result["valeur"]
    assert "5B" in result["valeur"] or "appartement" in result["valeur"].lower()
