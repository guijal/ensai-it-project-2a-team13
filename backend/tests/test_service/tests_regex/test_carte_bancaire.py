from src.service.detecteur_regex.py import carte_bancaire_regex


def test_carte_bancaire_valide():
    """
    Tester si la regex reconnait bien un numéro de carte bancaire valide
    """
    # GIVEN
    text1 = "4111 1111 1111 1111"
    # WHEN
    match1 = carte_bancaire_regex.search(text1)
    # THEN
    assert match1 is not None

    # GIVEN
    text2 = "Carte bancaire : 4111111111111111"
    # WHEN
    match2 = carte_bancaire_regex.search(text2)
    # THEN
    assert match2 is not None

    # GIVEN
    text3 = "Carte 1 : 4111 1111 1111 1111, carte 2 : 5555 5555 5555 4444"
    # WHEN
    match3 = list(carte_bancaire_regex.finditer(text3))
    # THEN
    assert len(match3) == 2


def test_carte_bancaire_invalide():
    """
    Tester si la regex ne détecte pas un numéro de carte bancaire invalide
    """
    # GIVEN
    text1 = "4111 1111 1111"
    # WHEN
    match1 = carte_bancaire_regex.search(text1)
    # THEN
    assert match1 is None

    # GIVEN
    text2 = "4111 1111 1111 11111"
    # WHEN
    match2 = carte_bancaire_regex.search(text2)
    # THEN
    assert match2 is None
