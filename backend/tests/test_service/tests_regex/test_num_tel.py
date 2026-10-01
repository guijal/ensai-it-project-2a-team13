from src.service.detecteur_regex.py import numero_telephone_regex


def test_numero_telephone_valide():
    """
    Tester si la regex reconnait bien un numéro de téléphone valide
    """
    # GIVEN
    text1 = "Numéro de téléphone : 0622222222"
    # WHEN
    match1 = numero_telephone_regex.search(text1)
    # THEN
    assert match1 is not None

    # GIVEN
    text2 = "Numéros de téléphone : 0622222222 et 0622222244"
    # WHEN
    match2 = list(numero_telephone_regex.finditer(text2))
    # THEN
    assert len(match2) == 2


def test_numero_telephone_invalide():
    """
    Tester si la regex ne détecte pas un numéro de téléphone invalide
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
