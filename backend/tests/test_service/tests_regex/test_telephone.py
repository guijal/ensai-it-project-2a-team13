from src.service.detecteur_regex.py import telephone_regex


def test_telephone_valide():
    """
    Tester si la regex reconnait bien un numéro de téléphone valide
    """
    # GIVEN
    text1 = "06 12 34 56 78"
    # WHEN
    match1 = telephone_regex.search(text1)
    # THEN
    assert match1 is not None

    # GIVEN
    text2 = "Mon numéro est +33 6 12 34 56 78."
    # WHEN
    match2 = telephone_regex.search(text2)
    # THEN
    assert match2 is not None

    # GIVEN
    text3 = "Appelez le 06 12 34 56 78 ou le 07 98 76 54 32."
    # WHEN
    match3 = list(telephone_regex.finditer(text3))
    # THEN
    assert len(match3) == 2


def test_telephone_invalide():
    """
    Tester si la regex ne détecte pas un numéro de téléphone invalide
    """
    # GIVEN
    text1 = "06 12 34 56"
    # WHEN
    match1 = telephone_regex.search(text1)
    # THEN
    assert match1 is None

    # GIVEN
    text2 = "06 12 34 56 789"
    # WHEN
    match2 = telephone_regex.search(text2)
    # THEN
    assert match2 is None
