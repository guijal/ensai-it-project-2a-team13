"""Reconnaissance des noms d'association.

On teste la reconnaissance seulement : le remplacement selon la taille de
l'association relève d'une étape ultérieure.
"""

import pytest

pytestmark = pytest.mark.llm

LABEL = "ASSOCIATION"


@pytest.mark.parametrize(
    "texte, attendus",
    [
        # Petites associations locales
        ("Elle préside l'association Les Amis du Vieux Moulin.", ["Les Amis du Vieux Moulin"]),
        ("Il pêche avec l'association Les Goujons de la Vilaine.", ["Les Goujons de la Vilaine"]),
        # Grande association nationale : reconnue aussi
        ("Il fait un don à la Croix-Rouge chaque année.", ["Croix-Rouge"]),
    ],
)
def test_nom_association(verifier, texte, attendus):
    verifier(texte, LABEL, attendus)
