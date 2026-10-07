from src.service.detecteur_regex import numero_etudiant_regex


def test_numero_etudiant_valide():
    """
    Tester si la regex reconnait correctement des numéros étudiants valides
    """
    # GIVEN
    text1 = "Numéro étudiant : 202612345"
    # WHEN
    match1 = numero_etudiant_regex.search(text1)
    # THEN
    assert match1 is not None
    assert match1.group() == "202612345"

    # GIVEN
    text2 = "Mon numéro étudiant est 202698765."
    # WHEN
    match2 = numero_etudiant_regex.search(text2)
    # THEN
    assert match2 is not None
    assert match2.group() == "202698765"

    # GIVEN
    text3 = "Étudiants : 202612345 et 202698765"
    # WHEN
    matches = list(numero_etudiant_regex.finditer(text3))
    # THEN
    assert len(matches) == 2
    assert matches[0].group() == "202612345"
    assert matches[1].group() == "202698765"


def test_numero_etudiant_invalide():
    """
    Tester si la regex ne détecte pas des numéros étudiants invalides
    """
    # GIVEN
    text1 = "Numéro étudiant : 123"
    # WHEN
    match1 = numero_etudiant_regex.search(text1)
    # THEN
    assert match1 is None

    # GIVEN
    text2 = "Numéro étudiant : ABCDEFGHI"
    # WHEN
    match2 = numero_etudiant_regex.search(text2)
    # THEN
    assert match2 is None

    # GIVEN
    text3 = "Numéro étudiant : 20261234"
    # WHEN
    match3 = numero_etudiant_regex.search(text3)
    # THEN
    assert match3 is None

    # GIVEN
    text4 = "Numéro étudiant : 2026123456"
    # WHEN
    match4 = numero_etudiant_regex.search(text4)
    # THEN
    assert match4 is None


def test_numero_etudiant_ne_detecte_pas_une_sous_chaine():
    """
    Vérifier que la regex ne détecte pas une partie d'un numéro étudiant
    trop long.
    """
    # GIVEN
    text = "Numéro invalide : 999202612345999"

    # WHEN
    matches = list(numero_etudiant_regex.finditer(text))

    # THEN
    assert not matches
