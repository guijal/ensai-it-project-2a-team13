from src.service.detecteur_regex.py import passeport_regex


def test_passeport_valide():
    """
    Tester si la regex reconnait bien un numéro de passeport valide
    """
    # GIVEN
    text1 = "Passeport : 12AB34567"
    # WHEN
    match1 = passeport_regex.search(text1)
    # THEN
    assert match1 is not None

    # GIVEN
    text2 = "Numéro de passeport : 98CD76543"
    # WHEN
    match2 = passeport_regex.search(text2)
    # THEN
    assert match2 is not None


def test_passeport_invalide():
    """
    Tester si la regex ne détecte pas un numéro de passeport invalide
    """
    # GIVEN
    text1 = "Passeport : 12345"
    # WHEN
    match1 = passeport_regex.search(text1)
    # THEN
    assert match1 is None

    # GIVEN
    text2 = "Passeport : ABCDEFGHI"
    # WHEN
    match2 = passeport_regex.search(text2)
    # THEN
    assert match2 is None
