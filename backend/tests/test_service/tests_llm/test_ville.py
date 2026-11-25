"""Reconnaissance des villes (hors villages)."""

import pytest

pytestmark = pytest.mark.llm

LABEL = "VILLE"


@pytest.mark.parametrize(
    "texte, attendus",
    [
        ("Nous avons déménagé à Rennes en 2019.", ["Rennes"]),
        ("Le siège est à Lyon et l'usine près de Toulouse.", ["Lyon", "Toulouse"]),
        # Un village ne doit PAS être reconnu comme ville à anonymiser
        ("Plounéour-Ménez est un village de 900 habitants où il a grandi.", []),
    ],
)
def test_ville_hors_village(verifier, texte, attendus):
    verifier(texte, LABEL, attendus)
