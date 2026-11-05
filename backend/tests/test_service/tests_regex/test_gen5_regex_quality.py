"""Tests de vérification pour la qualité de détection regex et la priorisation du rappel (GEN-5)."""

from src.business_object.pii_type import PiiType
from src.service.regex_detector import RegexDetector
from src.service.validators import Validators


def test_gen5_permis_conduire_distinct_from_cni():
    """Vérifie que le permis de conduire produit bien le type PERMIS_CONDUIRE (GEN-5)."""
    detector = RegexDetector()
    text = "Voici mon permis de conduire : 123456789012 pour mon dossier."
    entities = detector.detect(text)

    permis = [e for e in entities if e.pii_type == PiiType.PERMIS_CONDUIRE]
    assert len(permis) == 1
    assert permis[0].get_text(text) == "123456789012"
    assert permis[0].confidence == 0.95


def test_gen5_card_and_iban_recall_on_typo():
    """Vérifie qu'un IBAN ou une carte avec faute de frappe n'est pas ignoré mais caviardé (GEN-5)."""
    detector = RegexDetector()

    # 1. IBAN avec mauvaise clé modulo 97 -> doit être détecté avec confiance assouplie 0.75
    bad_key_iban = "FR7630006000011234567890199"
    assert Validators.is_valid_iban(bad_key_iban) is False
    assert Validators.validate_iban_confidence(bad_key_iban) == 0.75

    iban_text = f"Mon compte bancaire IBAN : {bad_key_iban}."
    iban_entities = detector.detect(iban_text)
    assert any(e.pii_type == PiiType.IBAN for e in iban_entities)

    # 2. Carte avec faute de frappe dans un contexte carte bancaire -> caviardée pour éviter la fuite
    bad_luhn_cb = "4992 7398 7160 0001"
    assert Validators.is_valid_luhn(bad_luhn_cb) is False
    cb_text = f"Paiement par carte bancaire : {bad_luhn_cb} effectué."
    cb_entities = detector.detect(cb_text)
    assert any(e.pii_type == PiiType.CARTE_BANCAIRE for e in cb_entities)


def test_gen5_numero_etudiant_tightening():
    """Vérifie qu'un nombre à 9 chiffres arbitraire n'est pas pris pour un numéro étudiant (GEN-5)."""
    detector = RegexDetector()

    # Nombre quelconque à 9 chiffres sans contexte ni préfixe 20XX
    random_digits = "Montant facturé : 987654321 euros pour la commande."
    entities = detector.detect(random_digits)
    assert not any(e.pii_type == PiiType.NUMERO_ETUDIANT for e in entities)

    # Vrai numéro étudiant ENSAI (format 20XX)
    student_text = "Étudiant inscrit : 202612345."
    student_entities = detector.detect(student_text)
    assert any(e.pii_type == PiiType.NUMERO_ETUDIANT for e in student_entities)
