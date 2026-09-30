from src.service.detecteur_regex.py import numero_etudiant_regex


def test_numero_etudiant_valide():
    """
    Tester si la regex reconnait bien un numéro étudiant valide
    """
    # GIVEN
    text1 = "Numéro étudiant : 202612345"
    # WHEN
    match1 = numero_etudiant_regex.search(text1)
    # THEN
    assert match1 is not None

    # GIVEN
    text2 = "Étudiants : 202612345 et 202698765"
    # WHEN
    match2 = list(numero_etudiant_regex.finditer(text2))
    # THEN
    assert len(match2) == 2


def test_numero_etudiant_invalide():
    """
    Tester si la regex ne détecte pas un numéro étudiant invalide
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
