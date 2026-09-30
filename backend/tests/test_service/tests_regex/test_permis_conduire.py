from src.service.detecteur_regex.py import permis_conduire_regex


def test_permis_conduire_valide():
    """
    Tester si la regex reconnait bien un numéro de permis de conduire valide
    """
    # GIVEN
    text1 = "Permis de conduire : 123456789012"
    # WHEN
    match1 = permis_conduire_regex.search(text1)
    # THEN
    assert match1 is not None


def test_permis_conduire_invalide():
    """
    Tester si la regex ne détecte pas un numéro de permis de conduire invalide
    """
    # GIVEN
    text1 = "Permis : 123456"
    # WHEN
    match1 = permis_conduire_regex.search(text1)
    # THEN
    assert match1 is None
