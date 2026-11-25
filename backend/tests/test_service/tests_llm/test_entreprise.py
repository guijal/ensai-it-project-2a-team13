"""Reconnaissance des noms d'entreprise.

On teste la reconnaissance seulement : le remplacement selon la taille
de l'entreprise (PME vs grand groupe) relève d'une étape ultérieure.
"""

import pytest

pytestmark = pytest.mark.llm

LABEL = "ENTREPRISE"


@pytest.mark.parametrize(
    "texte, attendus",
    [
        ("Elle travaille chez Capgemini depuis trois ans.", ["Capgemini"]),
        ("Le contrat a été signé avec la société Dupont & Fils SARL.", ["Dupont & Fils SARL"]),
        ("Il a quitté Airbus pour rejoindre Thales.", ["Airbus", "Thales"]),
        ("Il travaille dans une grande entreprise du secteur bancaire.", []),
    ],
)
def test_nom_entreprise(verifier, texte, attendus):
    verifier(texte, LABEL, attendus)
