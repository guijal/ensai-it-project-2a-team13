from src.service.detecteur_regex.py import securite_sociale_regex


def test_securite_sociale_valide():
    """
    Tester si la regex reconnait bien un numéro de sécurité sociale valide
    """
    # GIVEN
    text1 = "1 85 12 75 108 123 45"
    # WHEN
    match1 = securite_sociale_regex.search(text1)
    # THEN
    assert match1 is not None

    # GIVEN
    text2 = "NIR : 185127510812345"
    # WHEN
    match2 = securite_sociale_regex.search(text2)
    # THEN
    assert match2 is not None


def test_securite_sociale_invalide():
    """
    Tester si la regex ne détecte pas un numéro de sécurité sociale invalide
    """
    # GIVEN
    text1 = "1 85 12 75 108 123"
    # WHEN
    match1 = securite_sociale_regex.search(text1)
    # THEN
    assert match1 is None

    # GIVEN
    text2 = "185127510812345678"
    # WHEN
    match2 = securite_sociale_regex.search(text2)
    # THEN
    assert match2 is None
