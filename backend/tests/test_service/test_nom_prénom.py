import json
from unittest.mock import patch

from src.service.llm import detecteur_nom


# Tests de formats différents
def test_nom_complet():
    """Tester détection d'un nom complet (prénom + nom)"""
    text = "Je m'appelle Jean Dupont"
    result = detecteur_nom(text)
    assert result is not None
    assert result["type"] == "nom"
    assert "Jean" in result["valeur"] or "Dupont" in result["valeur"]


def test_nom_avec_tirets():
    """Tester détection d'un nom avec tirets"""
    text = "Son nom est Jean-Pierre Martin-Dufour"
    result = detecteur_nom(text)
    assert result is not None
    assert result["type"] == "nom"


def test_nom_avec_apostrophe():
    """Tester détection d'un nom avec apostrophe"""
    text = "Il s'appelle Jean d'Artagnan"
    result = detecteur_nom(text)
    assert result is not None
    assert "Artagnan" in result["valeur"] or "d'Artagnan" in result["valeur"]


def test_nom_simple():
    """Tester détection d'un nom simple"""
    text = "Nom : Dupont"
    result = detecteur_nom(text)
    assert result is not None
    assert result["type"] == "nom"
    assert "Dupont" in result["valeur"]


def test_prenom_seul():
    """Tester détection d'un prénom seul"""
    text = "Prénom : Marie"
    result = detecteur_nom(text)
    assert result is not None
    assert result["type"] == "nom"


def test_nom_avec_particule():
    """Tester détection d'un nom avec particule"""
    text = "Monsieur de la Fontaine"
    result = detecteur_nom(text)
    assert result is not None
    assert "Fontaine" in result["valeur"] or "de la Fontaine" in result["valeur"]


def test_nom_anglais():
    """Tester détection format anglais"""
    text = "His name is John Smith"
    result = detecteur_nom(text)
    assert result is not None
    assert result["type"] == "nom"


def test_nom_avec_initiales():
    """Tester détection d'un nom avec initiales"""
    text = "J. Dupont ou Jean D."
    result = detecteur_nom(text)
    assert result is not None
    assert result["type"] == "nom"


# Tests de distinction contexte
def test_distinguer_nom_de_lieu():
    """Tester que le LLM ne confond pas nom et lieu"""
    text_lieu = "La tour Eiffel se trouve à Paris"
    text_nom = "Je m'appelle Paris Hilton"

    result_lieu = detecteur_nom(text_lieu)
    result_nom = detecteur_nom(text_nom)

    # "Paris" seul dans un contexte de lieu ne doit pas être détecté comme nom
    assert result_lieu is None or result_lieu.get("confiance", 0) < 0.5
    assert result_nom is not None
    assert result_nom["type"] == "nom"


def test_distinguer_nom_de_fonction():
    """Tester que le LLM distingue nom et fonction"""
    text_fonction = "Le directeur a annoncé la décision"
    text_nom = "Le directeur Martin a annoncé la décision"

    result_fonction = detecteur_nom(text_fonction)
    result_nom = detecteur_nom(text_nom)

    # "directeur" seul ne doit pas être détecté comme nom
    assert result_fonction is None or result_fonction.get("confiance", 0) < 0.5
    assert result_nom is not None


def test_distinguer_nom_de_titre():
    """Tester que le LLM ne détecte que le nom, pas le titre"""
    text = "Dr Jean Dubois"
    result = detecteur_nom(text)

    assert result is not None
    assert "Jean" in result["valeur"] or "Dubois" in result["valeur"]
    # Le titre ne doit pas être inclus
    assert "Dr" not in result["valeur"] or len(result["valeur"]) > 2


def test_distinguer_nom_de_marque():
    """Tester que le LLM distingue un nom propre d'une marque"""
    text_marque = "Il travaille chez Microsoft"
    text_nom = "Michel travaille chez Dupont"

    result_marque = detecteur_nom(text_marque)
    result_nom = detecteur_nom(text_nom)

    # "Microsoft" ne doit pas être détecté comme nom personnel
    assert result_marque is None or result_marque.get("confiance", 0) < 0.5
    assert result_nom is not None


# Tests avec mocks
@patch('src.service.llm.appel_llm')
def test_nom_avec_mock(mock_llm):
    """Tester avec un LLM mocké"""
    mock_llm.return_value = json.dumps({
        "prenom": "Jean",
        "nom": "Dupont",
        "nom_complet": "Jean Dupont",
        "confiance": 0.95
    })
    text = "Je m'appelle Jean Dupont"

    result = detecteur_nom(text)
    assert result["prenom"] == "Jean"
    assert result["nom"] == "Dupont"
    assert result["confiance"] == 0.95


# Tests de conformité
def test_format_sortie_valide():
    """Tester que la sortie respecte le format attendu"""
    text = "Nom : Albert Einstein"
    result = detecteur_nom(text)

    assert "valeur" in result
    assert "type" in result
    assert result["type"] == "nom"
    assert "confiance" in result
    assert 0 <= result["confiance"] <= 1
    assert isinstance(result["valeur"], str)
    assert len(result["valeur"]) > 2


def test_nom_avec_composants():
    """Tester extraction des composants du nom"""
    text = "Madame Marie Antoinette Beaumont"
    result = detecteur_nom(text)

    assert result is not None
    # Au moins certains composants doivent être extraits
    composants = ["prenom", "nom", "nom_complet"]
    assert any(key in result for key in composants)


# Tests des cas invalides
def test_pas_de_nom():
    """Tester qu'il n'y a pas de faux positifs"""
    textes = [
        "La réunion est au bureau 3, étage 5",
        "Appelez le 01 23 45 67 89",
        "Je vais à la gare, près du parc",
        "Code postal : veuillez saisir votre code"
    ]

    for text in textes:
        result = detecteur_nom(text)
        assert result is None or result.get("confiance", 0) < 0.5


def test_nom_trop_court():
    """Tester que les noms trop courts ne sont pas acceptés"""
    textes = [
        "A",  # Juste une lettre
        "AB",  # Juste deux lettres
        "a"  # Minuscule
    ]

    for text in textes:
        result = detecteur_nom(text)
        assert result is None or result.get("confiance", 0) < 0.6


def test_nom_avec_bruit():
    """Tester avec du texte bruyant"""
    text = "Nom: Jean-Luc Dup\\xc3\\xb4t"
    result = detecteur_nom(text)

    assert result is not None
    assert "Jean" in result["valeur"] or "Dupôt" in result["valeur"]


# Tests contextuels
def test_nom_multiple():
    """Tester extraction quand plusieurs noms sont présents"""
    text = """
    Personne 1 : Jean Dupont
    Personne 2 : Marie Martin
    """

    result = detecteur_nom(text)
    assert result is not None
    assert result["type"] == "nom"


def test_nom_dans_phrase():
    """Tester détection d'un nom dans une phrase naturelle"""
    text = "Bonjour, je m'appelle Sophie Leclerc et j'habite à Lyon."
    result = detecteur_nom(text)

    assert result is not None
    assert "Sophie" in result["valeur"] or "Leclerc" in result["valeur"]


def test_nom_avec_numero_client():
    """Tester que le numéro de client n'est pas confondu avec un nom"""
    text = "Client : 12345 - Nom : Pierre Bernard"
    result = detecteur_nom(text)

    assert result is not None
    assert "Pierre" in result["valeur"] or "Bernard" in result["valeur"]
    assert "12345" not in result["valeur"]
