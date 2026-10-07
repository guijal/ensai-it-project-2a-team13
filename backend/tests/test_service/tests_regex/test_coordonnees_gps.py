from src.service.detecteur_regex import coordonnees_gps_regex


def test_coordonnees_gps_valide():
    """
    Tester si la regex reconnait correctement des coordonnées GPS valides
    """
    # GIVEN
    text1 = "48.8566, 2.3522"
    # WHEN
    match1 = coordonnees_gps_regex.search(text1)
    # THEN
    assert match1 is not None
    assert match1.group() == "48.8566, 2.3522"

    # GIVEN
    text2 = "Localisation : 40.7128, -74.0060"
    # WHEN
    match2 = coordonnees_gps_regex.search(text2)
    # THEN
    assert match2 is not None
    assert match2.group() == "40.7128, -74.0060"

    # GIVEN
    text3 = "Lieu 1 : 48.8566, 2.3522, lieu 2 : 51.5074, -0.1278"
    # WHEN
    matches = list(coordonnees_gps_regex.finditer(text3))
    # THEN
    assert len(matches) == 2
    assert matches[0].group() == "48.8566, 2.3522"
    assert matches[1].group() == "51.5074, -0.1278"


def test_coordonnees_gps_invalide():
    """
    Tester si la regex ne détecte pas des coordonnées GPS invalides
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

    # GIVEN
    text4 = "-91.0000, 2.3522"
    # WHEN
    match4 = coordonnees_gps_regex.search(text4)
    # THEN
    assert match4 is None

    # GIVEN
    text5 = "48.8566, -181.0000"
    # WHEN
    match5 = coordonnees_gps_regex.search(text5)
    # THEN
    assert match5 is None


def test_coordonnees_gps_ne_detecte_pas_une_sous_chaine():
    """
    Vérifier que la regex ne détecte pas une partie d'une
    coordonnée GPS invalide.
    """
    # GIVEN
    text = "Coordonnée invalide : 148.8566, 2.3522"

    # WHEN
    matches = list(coordonnees_gps_regex.finditer(text))

    # THEN
    assert not matches
