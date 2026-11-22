from src.business_object.pii_type import PiiType
from src.service.regex_detector import RegexDetector, url_profil_regex


def test_url_linkedin_valide():
    """Vérifie la détection de divers formats d'URLs LinkedIn personnelles."""
    urls = [
        "https://www.linkedin.com/in/jean-dupont",
        "http://fr.linkedin.com/in/jean-dupont-12345/",
        "linkedin.com/in/sophie-martin",
        "https://linkedin.com/pub/alexandre-leroy/12/345/678",
    ]
    for url in urls:
        match = url_profil_regex.search(url)
        assert match is not None, f"Échec de détection pour {url}"
        assert match.group().strip() in url


def test_url_profil_autres_plateformes():
    """Vérifie la détection d'autres profils sociaux et de développement."""
    urls = [
        "https://github.com/torvalds",
        "github.com/collaborateur-test",
        "https://twitter.com/mon_compte",
        "https://x.com/mon_compte",
    ]
    for url in urls:
        match = url_profil_regex.search(url)
        assert match is not None, f"Échec de détection pour {url}"


def test_url_ponctuation_environnante():
    """Vérifie que la ponctuation de phrase n'est pas absorbée dans l'URL."""
    phrase = "Mon profil professionnel est https://www.linkedin.com/in/jean-dupont. Merci de me contacter !"
    match = url_profil_regex.search(phrase)
    assert match is not None
    assert match.group() == "https://www.linkedin.com/in/jean-dupont"

    dans_parentheses = "Consultez le profil (linkedin.com/in/sophie-martin) pour en savoir plus."
    match_par = url_profil_regex.search(dans_parentheses)
    assert match_par is not None
    assert match_par.group() == "linkedin.com/in/sophie-martin"


def test_url_neutre_non_detectee():
    """Vérifie que les URLs génériques ne sont pas détectées comme des profils personnels."""
    urls_neutres = [
        "https://www.google.com",
        "https://ensai.fr",
        "https://fr.wikipedia.org/wiki/Informatique",
        "https://linkedin.com/feed",
        "https://github.com",
    ]
    for url in urls_neutres:
        match = url_profil_regex.search(url)
        assert match is None, f"Faux positif inattendu pour {url}"


def test_regex_detector_integration_url_profil():
    """Vérifie que RegexDetector retourne une entité AUTRE_IDENTIFIANT de confiance 1.0."""
    texte = "Le candidat a renseigné https://www.linkedin.com/in/jean-dupont dans son dossier."
    detector = RegexDetector()
    entities = detector.detect(texte)

    urls = [e for e in entities if e.pii_type == PiiType.AUTRE_IDENTIFIANT]
    assert len(urls) == 1
    assert urls[0].confidence == 1.0
    assert urls[0].get_text(texte) == "https://www.linkedin.com/in/jean-dupont"
