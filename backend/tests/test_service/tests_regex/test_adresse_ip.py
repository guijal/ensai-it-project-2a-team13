from src.service.detecteur_regex import adresse_ip_regex


def test_adresse_ip_valide():
    """
    Tester si la regex reconnait correctement des adresses IP valides
    """
    # GIVEN
    text1 = "192.168.1.1"
    # WHEN
    match1 = adresse_ip_regex.search(text1)
    # THEN
    assert match1 is not None
    assert match1.group() == "192.168.1.1"

    # GIVEN
    text2 = "Adresse IP : 10.0.0.1"
    # WHEN
    match2 = adresse_ip_regex.search(text2)
    # THEN
    assert match2 is not None
    assert match2.group() == "10.0.0.1"

    # GIVEN
    text3 = "Serveur 1 : 192.168.1.1, serveur 2 : 172.16.0.1"
    # WHEN
    match3 = list(adresse_ip_regex.finditer(text3))
    # THEN
    assert len(match3) == 2
    assert match3[0].group() == "192.168.1.1"
    assert match3[1].group() == "172.16.0.1"


def test_adresse_ip_invalide():
    """
    Tester si la regex ne détecte pas des adresses IP invalides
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


def test_adresse_ip_bornes_et_ponctuation():
    """
    Tester les adresses IP aux bornes (0.0.0.0 et 255.255.255.255) et la tolérance à la ponctuation.
    """
    # GIVEN : adresse minimale
    text_min = "Passerelle par défaut : 0.0.0.0"
    match_min = adresse_ip_regex.search(text_min)
    assert match_min is not None
    assert match_min.group() == "0.0.0.0"

    # GIVEN : adresse de diffusion maximale
    text_max = "Diffusion : 255.255.255.255"
    match_max = adresse_ip_regex.search(text_max)
    assert match_max is not None
    assert match_max.group() == "255.255.255.255"

    # GIVEN : IP suivie d'un point final
    text_point = "Le serveur DNS primaire est 8.8.8.8."
    match_point = adresse_ip_regex.search(text_point)
    assert match_point is not None
    assert match_point.group() == "8.8.8.8"
    assert not match_point.group().endswith(".")


def test_adresse_ip_cinq_octets_rejet():
    """
    Vérifier qu'une séquence à 5 octets ou un numéro de version ne match pas comme IP valide.
    """
    # GIVEN : chaîne avec 5 octets
    text = "Version logicielle : 1.2.3.4.5"
    match = adresse_ip_regex.search(text)
    assert match is None
