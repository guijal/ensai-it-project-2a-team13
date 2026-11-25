"""Reconnaissance des postes occupés en entreprise."""

import pytest

pytestmark = pytest.mark.llm

LABEL = "POSTE"


@pytest.mark.parametrize(
    "texte, attendus",
    [
        (
            "Marie est responsable des ressources humaines chez Decathlon.",
            ["responsable des ressources humaines"],
        ),
        ("Il a été recruté comme ingénieur logiciel senior.", ["ingénieur logiciel senior"]),
        ("Elle passe ses week-ends à faire de la photographie.", []),
    ],
)
def test_poste_en_entreprise(verifier, texte, attendus):
    verifier(texte, LABEL, attendus)
