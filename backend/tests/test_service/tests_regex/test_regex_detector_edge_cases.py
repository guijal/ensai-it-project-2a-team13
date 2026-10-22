"""
Tests unitaires des cas limites (edge cases) et d'arbitrage de collisions
du détecteur d'expressions régulières (RegexDetector).
"""

from src.business_object.pii_type import PiiType
from src.service.detecteur_regex import RegexDetector
from src.service.validators import Validators


def test_detect_texte_vide_ou_sans_pii():
    """
    Vérifier qu'un texte vide, blanc ou dépourvu de toute PII retourne une liste vide.
    """
    # GIVEN
    detector = RegexDetector()

    # WHEN / THEN
    assert detector.detect("") == []
    assert detector.detect("   \n\t   ") == []
    assert detector.detect("Le rapport d'activité annuel a été approuvé à l'unanimité.") == []


def test_detect_filtre_luhn_faux_positif():
    """
    Vérifier qu'une séquence de 16 chiffres échouant au test de Luhn n'est pas détectée comme carte bancaire.
    """
    # GIVEN : 16 chiffres dont le checksum de Luhn est faux
    detector = RegexDetector()
    invalid_cb = "4992 7398 7160 0001"
    assert Validators.is_valid_luhn(invalid_cb) is False

    text = f"Code référence technique : {invalid_cb}."

    # WHEN
    entities = detector.detect(text)

    # THEN : Aucune entité CARTE_BANCAIRE ne doit être retournée
    cb_entities = [e for e in entities if e.pii_type == PiiType.CARTE_BANCAIRE]
    assert len(cb_entities) == 0


def test_detect_filtre_nir_cle_invalide():
    """
    Vérifier qu'un numéro à 15 chiffres avec une clé INSEE invalide est quand même retenu
    comme NIR pour le caviardage préventif (RGPD), avec une confiance assouplie de 0.7 (70%).
    """
    # GIVEN : NIR avec clé délibérément erronée
    detector = RegexDetector()
    invalid_nir = "1 85 05 75 115 123 99"
    assert Validators.is_valid_nir(invalid_nir) is False

    text = f"Numéro d'archive : {invalid_nir}."

    # WHEN
    entities = detector.detect(text)

    # THEN : L'entité SECURITE_SOCIALE doit être détectée avec un score de confiance de 0.7
    nir_entities = [e for e in entities if e.pii_type == PiiType.SECURITE_SOCIALE]
    assert len(nir_entities) == 1
    assert nir_entities[0].confidence == 0.7
    assert nir_entities[0].get_text(text) == invalid_nir


def test_detect_anti_collision_nir_sur_cni():
    """
    Vérifier qu'un numéro de sécurité sociale valide (15 chiffres) ne génère pas
    une fausse détection de carte d'identité (12 chiffres) par collision d'intervalle.
    """
    # GIVEN : NIR valide
    detector = RegexDetector()
    num_13 = 1850575115123
    cle = 97 - (num_13 % 97)
    valid_nir = f"1850575115123{cle:02d}"

    text = f"Le bénéficiaire possède le NIR {valid_nir} dans son dossier."

    # WHEN
    entities = detector.detect(text)

    # THEN : On doit avoir une entité SECURITE_SOCIALE et AUCUNE entité CARTE_IDENTITE
    assert any(e.pii_type == PiiType.SECURITE_SOCIALE for e in entities)
    assert not any(e.pii_type == PiiType.CARTE_IDENTITE for e in entities)


def test_detect_anti_collision_cb_sur_cni():
    """
    Vérifier qu'une carte bancaire valide (16 chiffres continus) n'engendre pas
    de faux positif de carte d'identité (12 chiffres).
    """
    # GIVEN : carte bancaire continue valide au sens de Luhn
    detector = RegexDetector()
    # 49927398716 est Luhn-valide, complétons à 16 chiffres avec Luhn valide
    # 4992739871600010
    valid_cb = "4992739871600002"
    while not Validators.is_valid_luhn(valid_cb):
        valid_cb = str(int(valid_cb) + 1)

    text = f"Règlement effectué par carte numéro {valid_cb} ce matin."

    # WHEN
    entities = detector.detect(text)

    # THEN : La carte est détectée, pas de carte d'identité fantôme
    assert any(e.pii_type == PiiType.CARTE_BANCAIRE for e in entities)
    assert not any(e.pii_type == PiiType.CARTE_IDENTITE for e in entities)


def test_detect_texte_multiligne_complexe():
    """
    Vérifier la détection conjointe et ordonnée de plusieurs PII à travers des sauts de ligne.
    """
    # GIVEN
    detector = RegexDetector()
    text = (
        "Formulaire de contact administratif :\n"
        "Contact : support.it@ensai.fr\n"
        "Tél : +33 2 99 05 32 00\n"
        "Plaque véhicule de service : AB-123-CD\n"
        "Serveur d'accès : 192.168.10.254\n"
    )

    # WHEN
    entities = detector.detect(text)

    # THEN : Toutes les PII sont extraites et ordonnées par position de début
    assert len(entities) == 4
    detected_types = [e.pii_type for e in entities]
    assert detected_types == [
        PiiType.EMAIL,
        PiiType.TELEPHONE,
        PiiType.PLAQUE_IMMATRICULATION,
        PiiType.ADRESSE_IP,
    ]
    # Vérification du tri croissant par offset start
    starts = [e.start for e in entities]
    assert starts == sorted(starts)
