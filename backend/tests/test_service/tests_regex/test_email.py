from src.service.detecteur_regex import email_regex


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


def test_email_formats_avances():
    """
    Tester les sous-domaines complexes, les alias avec '+' et les tirets.
    """
    # GIVEN : sous-domaine institutionnel
    text_sub = "Courriel étudiant : prenom.nom@eleve.ensai.fr"
    match_sub = email_regex.search(text_sub)
    assert match_sub is not None
    assert match_sub.group() == "prenom.nom@eleve.ensai.fr"

    # GIVEN : alias avec signe '+'
    text_alias = "Boîte de réception : dev+test123_4@service-tech.org"
    match_alias = email_regex.search(text_alias)
    assert match_alias is not None
    assert match_alias.group() == "dev+test123_4@service-tech.org"


def test_email_ponctuation_finale():
    """
    Vérifier que la ponctuation de fin de phrase n'est pas capturée dans l'e-mail.
    """
    # GIVEN : email suivi d'un point et d'une virgule
    text = "Pour toute question, écrivez à contact@ensai.fr. Ou à info@ensai.fr, merci."
    matches = list(email_regex.finditer(text))
    assert len(matches) == 2
    assert matches[0].group() == "contact@ensai.fr"
    assert matches[1].group() == "info@ensai.fr"


def test_email_sans_tld():
    """
    Vérifier qu'une adresse locale sans TLD valide est rejetée.
    """
    # GIVEN : pas de TLD (user@localhost)
    text = "Contact local : root@localhost"
    match = email_regex.search(text)
    assert match is None
