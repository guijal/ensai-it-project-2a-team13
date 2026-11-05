import pytest
from src.business_object.pii_entity import PiiEntity
from src.business_object.pii_type import PiiType
from src.service.llm.output_validator import OutputValidator

TEXT = "Mme Claire Martin habite 12 rue des Lilas, 35000 Rennes."


def entity(start: int, end: int, pii_type: PiiType = PiiType.NOM, confidence: float = 0.9):
    return PiiEntity(start, end, pii_type, confidence, "LlmDetector")


def test_entites_coherentes_conservees():
    # GIVEN
    raw = [
        entity(4, 10, PiiType.PRENOM),
        entity(11, 17, PiiType.NOM),
        entity(25, 55, PiiType.ADRESSE_POSTALE),
    ]
    # WHEN
    kept = OutputValidator().keep_valid(TEXT, raw)
    # THEN
    assert kept == raw
    assert [e.get_text(TEXT) for e in kept] == [
        "Claire",
        "Martin",
        "12 rue des Lilas, 35000 Rennes",
    ]


@pytest.mark.parametrize(
    "invalid",
    [
        entity(-1, 5),  # avant le début du document
        entity(50, 999),  # au-delà de la fin
        entity(10, 10),  # étendue vide
        entity(17, 18),  # uniquement une espace
        entity(4, 10, PiiType.IBAN),  # type réservé aux expressions régulières
        entity(4, 10, confidence=1.5),  # confiance hors bornes
        entity(55, 56),  # un seul caractère
        entity(0, 56, PiiType.PRENOM),  # trop long pour un prénom
        entity(41, 43, PiiType.ADRESSE_POSTALE),  # ponctuation seule
        entity(0, 3),  # civilité
    ],
)
def test_entite_incoherente_rejetee(invalid):
    # WHEN / THEN
    assert OutputValidator().keep_valid(TEXT, [invalid]) == []


def test_doublons_supprimes():
    # GIVEN
    raw = [entity(11, 17), entity(11, 17, confidence=0.5), entity(11, 17, PiiType.PRENOM)]
    # WHEN
    kept = OutputValidator().keep_valid(TEXT, raw)
    # THEN : même position et même type une seule fois ; un autre type reste à arbitrer
    assert kept == [raw[0], raw[2]]


def test_types_autorises_configurables():
    # GIVEN
    validator = OutputValidator(allowed_types=[PiiType.NOM])
    # WHEN / THEN
    assert validator.keep_valid(TEXT, [entity(4, 10, PiiType.PRENOM)]) == []


def test_rejets_journalises_par_motif_sans_contenu(caplog):
    # WHEN
    with caplog.at_level("INFO"):
        OutputValidator().keep_valid(TEXT, [entity(0, 3), entity(4, 10, PiiType.IBAN)])
    # THEN
    assert "mot_non_identifiant" in caplog.text
    assert "type_non_autorise" in caplog.text
    assert "Claire" not in caplog.text
    assert "Mme" not in caplog.text


def test_inj_1_output_validator_detects_potential_omissions():
    """Le validateur de sortie signale les civilités et noms évidents omis par le modèle (INJ-1)."""
    validator = OutputValidator()
    text = "Le dossier de M. Martin est en cours de traitement."
    warnings = validator.check_potential_omissions(text, [])
    assert len(warnings) == 1
    assert "M. Martin" in warnings[0]
