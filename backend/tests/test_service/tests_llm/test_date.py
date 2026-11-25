"""Reconnaissance des dates (hors date de naissance)."""

import pytest

pytestmark = pytest.mark.llm

LABEL = "DATE"


@pytest.mark.parametrize(
    "texte, attendus",
    [
        ("La réunion aura lieu le 14 mars 2026.", ["14 mars 2026"]),
        ("Facture émise le 03/04/2025.", ["03/04/2025"]),
        ("Il a signé le contrat en septembre 2024.", ["septembre 2024"]),
        ("Rendez-vous le 2026-11-20 à 14h.", ["2026-11-20"]),
        # Une date de naissance relève d'un autre label (« toujours anonymiser »)
        ("Il est né le 12 mai 2001.", []),
    ],
)
def test_dates_hors_naissance(verifier, texte, attendus):
    verifier(texte, LABEL, attendus)
