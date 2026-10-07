from src.service.detecteur_regex import carte_identite_regex


def test_carte_identite_valide():
    """
    Tester si la regex reconnait correctement des numéros de carte
    d'identité valides
    """
    # GIVEN
    text1 = "Numéro de CNI : 123456789012"
    # WHEN
    match1 = carte_identite_regex.search(text1)
    # THEN
    assert match1 is not None
    assert match1.group() == "123456789012"

    # GIVEN
    text2 = "Ma CNI porte le numéro 987654321098."
    # WHEN
    match2 = carte_identite_regex.search(text2)
    # THEN
    assert match2 is not None
    assert match2.group() == "987654321098"

    # GIVEN
    text3 = "CNI 1 : 123456789012, CNI 2 : 987654321098"
    # WHEN
    matches = list(carte_identite_regex.finditer(text3))
    # THEN
    assert len(matches) == 2
    assert matches[0].group() == "123456789012"
    assert matches[1].group() == "987654321098"


def test_carte_identite_invalide():
    """
    Tester si la regex ne détecte pas des numéros de carte
    d'identité invalides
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

    # GIVEN
    text3 = "CNI : 12345678901"
    # WHEN
    match3 = carte_identite_regex.search(text3)
    # THEN
    assert match3 is None

    # GIVEN
    text4 = "CNI : 1234567890123"
    # WHEN
    match4 = carte_identite_regex.search(text4)
    # THEN
    assert match4 is None


def test_carte_identite_ne_detecte_pas_une_sous_chaine():
    """
    Vérifier que la regex ne détecte pas seulement une partie
    d'un numéro de CNI trop long.
    """
    # GIVEN
    text = "Numéro invalide : 9999123456789012"

    # WHEN
    matches = list(carte_identite_regex.finditer(text))

    # THEN
    assert not matches
