from src.service.detecteur_regex.py import iban_regex


def test_iban_valide():
    """
    Tester si la regex reconnait bien un IBAN valide
    """
    # GIVEN
    text1 = "FR7630006000011234567890189"
    # WHEN
    match1 = iban_regex.search(text1)
    # THEN
    assert match1 is not None

    # GIVEN
    text2 = "Mon IBAN est FR76 3000 6000 0112 3456 7890 189."
    # WHEN
    match2 = iban_regex.search(text2)
    # THEN
    assert match2 is not None

    # GIVEN
    text3 = "IBAN : FR7630006000011234567890189 ou DE89370400440532013000"
    # WHEN
    match3 = list(iban_regex.finditer(text3))
    # THEN
    assert len(match3) == 2


def test_iban_invalide():
    """
    Tester si la regex ne détecte pas un IBAN invalide
    """
    # GIVEN
    text1 = "FR763000600001123456789"
    # WHEN
    match1 = iban_regex.search(text1)
    # THEN
    assert match1 is None

    # GIVEN
    text2 = "FR76 3000 6000 0112 3456"
    # WHEN
    match2 = iban_regex.search(text2)
    # THEN
    assert match2 is None
