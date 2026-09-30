from src.service.detecteur_regex.py import carte_identite_regex


def test_carte_identite_valide():
    """
    Tester si la regex reconnait bien un numéro de carte d'identité valide
    """
    # GIVEN
    text1 = "Numéro de CNI : 123456789012"
    # WHEN
    match1 = carte_identite_regex.search(text1)
    # THEN
    assert match1 is not None


def test_carte_identite_invalide():
    """
    Tester si la regex ne détecte pas un numéro de carte d'identité invalide
    """
    # GIVEN
    text1 = "Numéro de CNI : 12345"
    # WHEN
    match1 = carte_identite_regex.search(text1)
    # THEN
    assert match1 is None

    # GIVEN
    text2 = "CNI : ABCDEFGHIJK"
    # WHEN
    match2 = carte_identite_regex.search(text2)
    # THEN
    assert match2 is None
