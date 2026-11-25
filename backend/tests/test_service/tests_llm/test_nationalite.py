"""Reconnaissance des nationalités."""

import pytest

pytestmark = pytest.mark.llm

LABEL = "NATIONALITE"


@pytest.mark.parametrize(
    "texte, attendus",
    [
        ("C'est un ingénieur allemand installé en France.", ["allemand"]),
        ("Elle est de nationalité brésilienne.", ["brésilienne"]),
        # Adjectif qui ne désigne pas la nationalité d'une personne
        ("Le fromage français est réputé dans le monde entier.", []),
    ],
)
def test_nationalite(verifier, texte, attendus):
    verifier(texte, LABEL, attendus)
