from src.service.detecteur_regex import telephone_regex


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
    assert match1.group() == "06 12 34 56 78"

    # GIVEN
    text2 = "Mon numéro est +33 6 12 34 56 78."
    # WHEN
    match2 = telephone_regex.search(text2)
    # THEN
    assert match2 is not None
    assert match2.group() == "+33 6 12 34 56 78"

    # GIVEN
    text3 = "Appelez le 06 12 34 56 78 ou le 07 98 76 54 32."
    # WHEN
    match3 = list(telephone_regex.finditer(text3))
    # THEN
    assert len(match3) == 2
    assert match3[0].group() == "06 12 34 56 78"
    assert match3[1].group() == "07 98 76 54 32"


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

    # GIVEN
    text3 = "06 12 34 56 7A"
    # WHEN
    match3 = telephone_regex.search(text3)
    # THEN
    assert match3 is None


def test_telephone_ne_detecte_pas_une_sous_chaine():
    """
    Vérifier que la regex ne détecte pas seulement une partie
    d'un numéro de téléphone trop long.
    """
    # GIVEN
    text = "Numéro invalide : 006 12 34 56 78"
    # WHEN
    matches = list(telephone_regex.finditer(text))
    # THEN
    assert not matches


def test_telephone_formats_points_tirets_et_fixes():
    """
    Tester les séparateurs points, tirets, les indicatifs internationaux et les lignes fixes.
    """
    # GIVEN : Ligne fixe avec séparateurs points
    text_point = "Téléphone fixe : 01.23.45.67.89"
    match_point = telephone_regex.search(text_point)
    assert match_point is not None
    assert match_point.group() == "01.23.45.67.89"

    # GIVEN : Fixe breton avec tirets
    text_tiret = "Standard ENSAI : 02-99-05-32-00"
    match_tiret = telephone_regex.search(text_tiret)
    assert match_tiret is not None
    assert match_tiret.group() == "02-99-05-32-00"

    # GIVEN : Indicatif 0033
    text_int = "Numéro international : 0033 6 12 34 56 78"
    match_int = telephone_regex.search(text_int)
    assert match_int is not None
    assert match_int.group() == "0033 6 12 34 56 78"


def test_telephone_fin_de_phrase_sans_ponctuation():
    """
    Vérifier que le point final en fin de phrase n'est pas inclus dans le numéro.
    """
    # GIVEN : numéro suivi d'un point final
    text = "Joignable au 06 12 34 56 78."
    match = telephone_regex.search(text)
    assert match is not None
    assert match.group() == "06 12 34 56 78"
    assert not match.group().endswith(".")
