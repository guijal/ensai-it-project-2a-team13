from src.service.detecteur_regex.py import adresse_ip_regex


def test_adresse_ip_valide():
    """
    Tester si la regex reconnait bien une adresse IP valide
    """
    # GIVEN
    text1 = "192.168.1.1"
    # WHEN
    match1 = adresse_ip_regex.search(text1)
    # THEN
    assert match1 is not None

    # GIVEN
    text2 = "Adresse IP : 10.0.0.1"
    # WHEN
    match2 = adresse_ip_regex.search(text2)
    # THEN
    assert match2 is not None

    # GIVEN
    text3 = "Serveur 1 : 192.168.1.1, serveur 2 : 172.16.0.1"
    # WHEN
    match3 = list(adresse_ip_regex.finditer(text3))
    # THEN
    assert len(match3) == 2


def test_adresse_ip_invalide():
    """
    Tester si la regex ne détecte pas une adresse IP invalide
    """
    # GIVEN
    text1 = "192.168.1"
    # WHEN
    match1 = adresse_ip_regex.search(text1)
    # THEN
    assert match1 is None

    # GIVEN
    text2 = "192.168.1.256"
    # WHEN
    match2 = adresse_ip_regex.search(text2)
    # THEN
    assert match2 is None

    # GIVEN
    text3 = "256.256.256.256"
    # WHEN
    match3 = adresse_ip_regex.search(text3)
    # THEN
    assert match3 is None
