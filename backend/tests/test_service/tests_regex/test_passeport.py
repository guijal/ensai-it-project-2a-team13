from src.service.detecteur_regex import passeport_regex


def test_passeport_valide():
    """
    Tester si la regex reconnait correctement des numéros de passeport valides
    """
    # GIVEN
    text1 = "Passeport : 12AB34567"
    # WHEN
    match1 = passeport_regex.search(text1)
    # THEN
    assert match1 is not None
    assert match1.group() == "12AB34567"

    # GIVEN
    text2 = "Numéro de passeport : 98CD76543"
    # WHEN
    match2 = passeport_regex.search(text2)
    # THEN
    assert match2 is not None
    assert match2.group() == "98CD76543"

    # GIVEN
    text3 = "Passeports : 12AB34567 et 98CD76543"
    # WHEN
    matches = list(passeport_regex.finditer(text3))
    # THEN
    assert len(matches) == 2
    assert matches[0].group() == "12AB34567"
    assert matches[1].group() == "98CD76543"


def test_passeport_invalide():
    """
    Tester si la regex ne détecte pas des numéros de passeport invalides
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

    # GIVEN
    text3 = "Passeport : 12ABC34567"
    # WHEN
    match3 = passeport_regex.search(text3)
    # THEN
    assert match3 is None

    # GIVEN
    text4 = "Passeport : 12AB3456"
    # WHEN
    match4 = passeport_regex.search(text4)
    # THEN
    assert match4 is None

    # GIVEN
    text5 = "Passeport : 12AB345678"
    # WHEN
    match5 = passeport_regex.search(text5)
    # THEN
    assert match5 is None


def test_passeport_ne_detecte_pas_une_sous_chaine():
    """
    Vérifier que la regex ne détecte pas une partie d'un numéro
    de passeport invalide.
    """
    # GIVEN
    text = "Passeport invalide : 9912AB3456799"

    # WHEN
    matches = list(passeport_regex.finditer(text))

    # THEN
    assert not matches
