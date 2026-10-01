from src.service.detecteur_regex.py import plaque_immatriculation_regex


def test_plaque_immatriculation_valide():
    """
    Tester si la regex reconnait bien une plaque d'immatriculation française valide
    """
    # GIVEN
    text1 = "AB-123-CD"
    # WHEN
    match1 = plaque_immatriculation_regex.search(text1)
    # THEN
    assert match1 is not None

    # GIVEN
    text2 = "Plaque : AA-999-ZZ"
    # WHEN
    match2 = plaque_immatriculation_regex.search(text2)
    # THEN
    assert match2 is not None

    # GIVEN
    text3 = "Véhicule 1 : AB-123-CD, véhicule 2 : XY-456-UV"
    # WHEN
    match3 = list(plaque_immatriculation_regex.finditer(text3))
    # THEN
    assert len(match3) == 2


def test_plaque_immatriculation_invalide():
    """
    Tester si la regex ne détecte pas une plaque d'immatriculation française invalide
    """
    # GIVEN
    text1 = "AB-123-C"
    # WHEN
    match1 = plaque_immatriculation_regex.search(text1)
    # THEN
    assert match1 is None

    # GIVEN
    text2 = "A-123-CD"
    # WHEN
    match2 = plaque_immatriculation_regex.search(text2)
    # THEN
    assert match2 is None

    # GIVEN
    text3 = "AB-1234-CD"
    # WHEN
    match3 = plaque_immatriculation_regex.search(text3)
    # THEN
    assert match3 is None
