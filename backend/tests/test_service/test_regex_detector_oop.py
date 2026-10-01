from src.business_object.pii_entity import PiiEntity
from src.business_object.pii_type import PiiCategory, PiiType
from src.service.detecteur_regex import RegexDetector
from src.service.validators import Validators


def test_pii_type_category():
    """Vérifier que les PiiType renvoient la bonne catégorie selon le rapport intermédiaire."""
    assert PiiType.IBAN.category() == PiiCategory.DIRECT
    assert PiiType.SECURITE_SOCIALE.category() == PiiCategory.DIRECT
    assert PiiType.EMAIL.category() == PiiCategory.DIRECT
    assert PiiType.NOM.category() == PiiCategory.QUASI
    assert PiiType.VILLE.category() == PiiCategory.QUASI


def test_pii_entity_overlaps_and_matches():
    """Vérifier le comportement de détection de chevauchement et de validité de PiiEntity."""
    text = "Contact: jean.dupont@test.com"
    entity1 = PiiEntity(start=9, end=29, pii_type=PiiType.EMAIL, confidence=1.0)
    entity2 = PiiEntity(start=14, end=20, pii_type=PiiType.NOM, confidence=0.8)
    entity3 = PiiEntity(start=0, end=7, pii_type=PiiType.NOM, confidence=0.8)

    assert entity1.overlaps(entity2) is True
    assert entity1.overlaps(entity3) is False
    assert entity1.matches(text) is True
    assert entity1.get_text(text) == "jean.dupont@test.com"


def test_validators_nir():
    """Tester le validateur de numéro de sécurité sociale avec clé INSEE."""
    # NIR valide (homme né en mai 1985 à Paris 15e)
    # 1 85 05 75 115 123
    num_13 = 1850575115123
    cle = 97 - (num_13 % 97)
    valid_nir = f"1 85 05 75 115 123 {cle:02d}"
    assert Validators.is_valid_nir(valid_nir) is True

    # NIR avec mauvaise clé
    invalid_nir = f"1 85 05 75 115 123 {(cle + 1) % 97:02d}"
    assert Validators.is_valid_nir(invalid_nir) is False

    # NIR Corse (2A)
    num_corse_str = "1850519115123"
    cle_corse = 97 - (int(num_corse_str) % 97)
    nir_corse = f"185052A115123{cle_corse:02d}"
    assert Validators.is_valid_nir(nir_corse) is True


def test_validators_iban():
    """Tester le validateur IBAN selon ISO 7064 Modulo 97."""
    valid_iban = "FR7630006000011234567890189"
    assert Validators.is_valid_iban(valid_iban) is True
    assert Validators.is_valid_iban("FR76 3000 6000 0112 3456 7890 189") is True

    # Faux IBAN (mauvaise clé)
    invalid_iban = "FR7630006000011234567890199"
    assert Validators.is_valid_iban(invalid_iban) is False


def test_validators_luhn():
    """Tester le validateur d'algorithme de Luhn pour cartes bancaires."""
    # Carte test standard valide (49927398716)
    assert Validators.is_valid_luhn("49927398716") is True
    # Carte invalide
    assert Validators.is_valid_luhn("49927398717") is False


def test_regex_detector_detect():
    """Tester la détection complète via l'instance RegexDetector sur un texte complet."""
    detector = RegexDetector()
    assert detector.is_available() is True
    assert detector.name == "RegexDetector"

    # IBAN valide et NIR valide
    num_13 = 1850575115123
    cle = 97 - (num_13 % 97)
    nir = f"1 85 05 75 115 123 {cle:02d}"
    iban = "FR76 3000 6000 0112 3456 7890 189"

    doc_text = (
        f"L'employé avec le NIR {nir} a pour adresse email contact@societe.fr "
        f"et son téléphone est le 06 12 34 56 78. Coordonnées: 48.8566, 2.3522. "
        f"Son IBAN est {iban} et sa plaque d'immatriculation est AB-123-CD."
    )

    entities = detector.detect(doc_text)

    detected_types = {e.pii_type for e in entities}
    assert PiiType.SECURITE_SOCIALE in detected_types
    assert PiiType.EMAIL in detected_types
    assert PiiType.TELEPHONE in detected_types
    assert PiiType.COORDONNEES_GPS in detected_types
    assert PiiType.IBAN in detected_types
    assert PiiType.PLAQUE_IMMATRICULATION in detected_types

    # Vérification que tous les offsets matchent bien le texte d'origine
    for entity in entities:
        assert entity.matches(doc_text) is True
        assert entity.detector == "RegexDetector"
