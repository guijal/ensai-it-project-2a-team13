from src.service.detecteur_regex.py import email_regex


def test_email_valide():
    """
    Tester si la regex reconnait bien un email valide
    """
    # GIVEN
    text1 = "maxime@gmail.com"
    # WHEN
    match1 = email_regex.search(text1)
    # THEN
    assert match1 is not None
    assert match1.group() == "maxime@gmail.com"

    # GIVEN
    text2 = "123@orange.fr"
    # WHEN
    match2 = email_regex.search(text2)
    # THEN
    assert match2 is not None
    assert match2.group() == "123@orange.fr"

    # GIVEN
    text3 = "maxime@gmail.com ou lise@orange.fr"
    # WHEN
    match3 = list(email_regex.finditer(text3))
    # THEN
    assert len(match3) == 2
    assert match3[0].group() == "maxime@gmail.com"
    assert match3[1].group() == "lise@orange.fr"


def test_email_invalide():
    """
    Tester si la regex ne détecte pas un email invalide
    """
    # GIVEN
    text4 = "maxime @gmail.com"
    # WHEN
    match4 = email_regex.search(text4)
    # THEN
    assert match4 is None
    # GIVEN
    text5 = "maxime@gmail.com.lise@orange.fr"
    # WHEN
    match5 = email_regex.fullmatch(text5)
    # THEN
    assert match5 is None
