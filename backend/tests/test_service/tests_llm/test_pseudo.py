"""Reconnaissance des pseudos."""

import pytest

pytestmark = pytest.mark.llm

LABEL = "PSEUDO"


@pytest.mark.parametrize(
    "texte, attendus",
    [
        ("Sur Twitch, il streame sous le pseudo DarkWolf42.", ["DarkWolf42"]),
        ("Merci à @pixel_queen pour le partage !", ["@pixel_queen"]),
        ("Son identifiant de jeu est xX_Shadow_Xx.", ["xX_Shadow_Xx"]),
    ],
)
def test_pseudo(verifier, texte, attendus):
    verifier(texte, LABEL, attendus)
