from src.service.detecteur_regex import iban_regex


def test_iban_valide():
    """
    Tester si la regex reconnait correctement des IBAN valides
    """
    # GIVEN
    text1 = "FR7630006000011234567890189"
    # WHEN
    match1 = iban_regex.search(text1)
    # THEN
    assert match1 is not None
    assert match1.group() == "FR7630006000011234567890189"

    # GIVEN
    text2 = "Mon IBAN est FR76 3000 6000 0112 3456 7890 189."
    # WHEN
    match2 = iban_regex.search(text2)
    # THEN
    assert match2 is not None
    assert match2.group() == "FR76 3000 6000 0112 3456 7890 189"

    # GIVEN
    text3 = "IBAN : FR7630006000011234567890189 ou DE89370400440532013000"
    # WHEN
    matches = list(iban_regex.finditer(text3))
    # THEN
    assert len(matches) == 2
    assert matches[0].group() == "FR7630006000011234567890189"
    assert matches[1].group() == "DE89370400440532013000"


def test_iban_invalide():
    """
    Tester si la regex ne détecte pas des IBAN invalides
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

    # GIVEN
    text3 = "FR763000600001123456789018"
    # WHEN
    match3 = iban_regex.search(text3)
    # THEN
    assert match3 is None

    # GIVEN
    text4 = "FR76300060000112345678901899"
    # WHEN
    match4 = iban_regex.search(text4)
    # THEN
    assert match4 is None

    # GIVEN
    text5 = "FR76 ABCD 3000 6000 0112 3456 7890 189"
    # WHEN
    match5 = iban_regex.search(text5)
    # THEN
    assert match5 is None


def test_iban_ne_detecte_pas_une_sous_chaine():
    """
    Vérifier que la regex ne détecte pas une partie d'un IBAN invalide.
    """
    # GIVEN
    text = "IBAN invalide : XFR7630006000011234567890189X"

    # WHEN
    matches = list(iban_regex.finditer(text))

    # THEN
    assert not matches


def test_iban_allemand_avec_espaces_et_minuscules():
    """
    Vérifier que les IBAN allemands avec espaces et les IBAN français en minuscules sont détectés.
    """
    # GIVEN : IBAN allemand avec blocs d'espaces
    text_de = "IBAN: DE89 3704 0044 0532 0130 00"
    match_de = iban_regex.search(text_de)
    assert match_de is not None
    assert match_de.group() == "DE89 3704 0044 0532 0130 00"

    # GIVEN : IBAN français écrit en minuscules
    text_fr_min = "Virement vers fr76 3000 6000 0112 3456 7890 189"
    match_fr = iban_regex.search(text_fr_min)
    assert match_fr is not None
    assert match_fr.group() == "fr76 3000 6000 0112 3456 7890 189"


def test_iban_pays_non_pris_en_charge():
    """
    Vérifier que les IBAN de pays non pris en charge par le motif FR/DE ne sont pas capturés.
    """
    # GIVEN : IBAN espagnol (ES) valide en Espagne mais non ciblé par la regex FR/DE
    text_es = "IBAN espagnol : ES91 2100 0418 4502 0005 1332"
    match_es = iban_regex.search(text_es)
    assert match_es is None
