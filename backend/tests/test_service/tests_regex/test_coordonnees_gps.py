from src.service.detecteur_regex.py import coordonnees_gps_regex


def test_coordonnees_gps_valide():
    """
    Tester si la regex reconnait bien une coordonnée GPS valide
    """
    # GIVEN
    text1 = "48.8566, 2.3522"
    # WHEN
    match1 = coordonnees_gps_regex.search(text1)
    # THEN
    assert match1 is not None

    # GIVEN
    text2 = "Localisation : 40.7128, -74.0060"
    # WHEN
    match2 = coordonnees_gps_regex.search(text2)
    # THEN
    assert match2 is not None

    # GIVEN
    text3 = "Lieu 1 : 48.8566, 2.3522, lieu 2 : 51.5074, -0.1278"
    # WHEN
    match3 = list(coordonnees_gps_regex.finditer(text3))
    # THEN
    assert len(match3) == 2


def test_coordonnees_gps_invalide():
    """
    Tester si la regex ne détecte pas une coordonnée GPS invalide
    """
    # GIVEN
    text1 = "48.8566"
    # WHEN
    match1 = coordonnees_gps_regex.search(text1)
    # THEN
    assert match1 is None

    # GIVEN
    text2 = "91.5000, 2.3522"
    # WHEN
    match2 = coordonnees_gps_regex.search(text2)
    # THEN
    assert match2 is None

    # GIVEN
    text3 = "48.8566, 181.0000"
    # WHEN
    match3 = coordonnees_gps_regex.search(text3)
    # THEN
    assert match3 is None
