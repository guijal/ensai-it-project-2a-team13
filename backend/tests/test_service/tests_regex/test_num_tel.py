from src.service.detecteur_regex import numero_telephone_regex


def test_numero_telephone_valide():
    """
    Tester si la regex reconnait correctement des numéros de téléphone valides
    """
    # GIVEN
    text1 = "Numéro de téléphone : 0622222222"
    # WHEN
    match1 = numero_telephone_regex.search(text1)
    # THEN
    assert match1 is not None
    assert match1.group() == "0622222222"

    # GIVEN
    text2 = "Mon numéro est 0612345678."
    # WHEN
    match2 = numero_telephone_regex.search(text2)
    # THEN
    assert match2 is not None
    assert match2.group() == "0612345678"

    # GIVEN
    text3 = "Numéros de téléphone : 0622222222 et 0622222244"
    # WHEN
    matches = list(numero_telephone_regex.finditer(text3))
    # THEN
    assert len(matches) == 2
    assert matches[0].group() == "0622222222"
    assert matches[1].group() == "0622222244"


def test_numero_telephone_invalide():
    """
    Tester si la regex ne détecte pas des numéros de téléphone invalides
    """
    # GIVEN
    text1 = "Numéro de téléphone : 123"
    # WHEN
    match1 = numero_telephone_regex.search(text1)
    # THEN
    assert match1 is None

    # GIVEN
    text2 = "Numéro de téléphone : ABCDEFGHI"
    # WHEN
    match2 = numero_telephone_regex.search(text2)
    # THEN
    assert match2 is None

    # GIVEN
    text3 = "Numéro de téléphone : 06551252637"
    # WHEN
    match3 = numero_telephone_regex.search(text3)
    # THEN
    assert match3 is None

    # GIVEN
    text4 = "Numéro de téléphone : 062222222"
    # WHEN
    match4 = numero_telephone_regex.search(text4)
    # THEN
    assert match4 is None

    # GIVEN
    text5 = "Numéro de téléphone : 06222222222"
    # WHEN
    match5 = numero_telephone_regex.search(text5)
    # THEN
    assert match5 is None


def test_numero_telephone_ne_detecte_pas_une_sous_chaine():
    """
    Vérifier que la regex ne détecte pas une partie d'un numéro
    de téléphone trop long.
    """
    # GIVEN
    text = "Numéro invalide : 336222222222"

    # WHEN
    matches = list(numero_telephone_regex.finditer(text))

    # THEN
    assert not matches
