from src.service.detecteur_regex import permis_conduire_regex


def test_permis_conduire_valide():
    """
    Tester si la regex reconnait correctement des numéros
    de permis de conduire valides
    """
    # GIVEN
    text1 = "Permis de conduire : 123456789012"
    # WHEN
    match1 = permis_conduire_regex.search(text1)
    # THEN
    assert match1 is not None
    assert match1.group() == "123456789012"

    # GIVEN
    text2 = "Mon permis de conduire porte le numéro 987654321098."
    # WHEN
    match2 = permis_conduire_regex.search(text2)
    # THEN
    assert match2 is not None
    assert match2.group() == "987654321098"

    # GIVEN
    text3 = "Permis 1 : 123456789012, permis 2 : 987654321098"
    # WHEN
    matches = list(permis_conduire_regex.finditer(text3))
    # THEN
    assert len(matches) == 2
    assert matches[0].group() == "123456789012"
    assert matches[1].group() == "987654321098"


def test_permis_conduire_invalide():
    """
    Tester si la regex ne détecte pas des numéros de permis
    de conduire invalides
    """
    # GIVEN
    text1 = "Permis : 123456"
    # WHEN
    match1 = permis_conduire_regex.search(text1)
    # THEN
    assert match1 is None

    # GIVEN
    text2 = "Permis : 12345678901"
    # WHEN
    match2 = permis_conduire_regex.search(text2)
    # THEN
    assert match2 is None

    # GIVEN
    text3 = "Permis : 1234567890123"
    # WHEN
    match3 = permis_conduire_regex.search(text3)
    # THEN
    assert match3 is None

    # GIVEN
    text4 = "Permis : ABCDEFGHIJKL"
    # WHEN
    match4 = permis_conduire_regex.search(text4)
    # THEN
    assert match4 is None


def test_permis_conduire_ne_detecte_pas_une_sous_chaine():
    """
    Vérifier que la regex ne détecte pas une partie d'un numéro
    de permis trop long.
    """
    # GIVEN
    text = "Permis invalide : 999123456789012999"

    # WHEN
    matches = list(permis_conduire_regex.finditer(text))

    # THEN
    assert not matches
