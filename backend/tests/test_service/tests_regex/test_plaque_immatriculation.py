from src.service.detecteur_regex import plaque_immatriculation_regex


def test_plaque_immatriculation_valide():
    """
    Tester si la regex reconnait correctement des plaques
    d'immatriculation françaises valides
    """
    # GIVEN
    text1 = "AB-123-CD"
    # WHEN
    match1 = plaque_immatriculation_regex.search(text1)
    # THEN
    assert match1 is not None
    assert match1.group() == "AB-123-CD"

    # GIVEN
    text2 = "Plaque : AA-999-ZZ"
    # WHEN
    match2 = plaque_immatriculation_regex.search(text2)
    # THEN
    assert match2 is not None
    assert match2.group() == "AA-999-ZZ"

    # GIVEN
    text3 = "Véhicule 1 : AB-123-CD, véhicule 2 : XY-456-UV"
    # WHEN
    matches = list(plaque_immatriculation_regex.finditer(text3))
    # THEN
    assert len(matches) == 2
    assert matches[0].group() == "AB-123-CD"
    assert matches[1].group() == "XY-456-UV"

    # GIVEN
    text4 = "Plaque : ab-123-cd"
    # WHEN
    match4 = plaque_immatriculation_regex.search(text4)
    # THEN
    assert match4 is not None
    assert match4.group() == "ab-123-cd"


def test_plaque_immatriculation_invalide():
    """
    Tester si la regex ne détecte pas des plaques
    d'immatriculation françaises invalides
    """
    # GIVEN
    text1 = "AB-123-C"
    # WHEN
    match1 = plaque_immatriculation_regex.search(text1)
    # THEN
    assert match1 is None

    # GIVEN
    text2 = "A-123-CD"
    # WHEN
    match2 = plaque_immatriculation_regex.search(text2)
    # THEN
    assert match2 is None

    # GIVEN
    text3 = "AB-1234-CD"
    # WHEN
    match3 = plaque_immatriculation_regex.search(text3)
    # THEN
    assert match3 is None

    # GIVEN
    text4 = "123-AB-CD"
    # WHEN
    match4 = plaque_immatriculation_regex.search(text4)
    # THEN
    assert match4 is None

    # GIVEN
    text5 = "AB-ABC-CD"
    # WHEN
    match5 = plaque_immatriculation_regex.search(text5)
    # THEN
    assert match5 is None


def test_plaque_immatriculation_ne_detecte_pas_une_sous_chaine():
    """
    Vérifier que la regex ne détecte pas une plaque valide
    à l'intérieur d'une chaîne plus longue.
    """
    # GIVEN
    text = "Plaque invalide : XAB-123-CDY"

    # WHEN
    matches = list(plaque_immatriculation_regex.finditer(text))

    # THEN
    assert not matches


def test_plaque_immatriculation_minuscules():
    """
    Vérifier que les plaques au format SIV saisies en minuscules sont correctement détectées.
    """
    # GIVEN : plaque en minuscules
    text = "Véhicule immatriculé ab-123-cd garé sur place."
    match = plaque_immatriculation_regex.search(text)
    assert match is not None
    assert match.group() == "ab-123-cd"


def test_plaque_immatriculation_anciens_formats_rejet():
    """
    Vérifier que les anciens formats FNI français (sans tirets SIV) sont ignorés.
    """
    # GIVEN : ancien format FNI (ex: 1234 AB 35)
    text_fni = "Ancienne plaque : 1234 AB 35"
    match_fni = plaque_immatriculation_regex.search(text_fni)
    assert match_fni is None

    # GIVEN : format avec espaces au lieu de tirets
    text_espaces = "Immatriculation : AA 123 AA"
    match_espaces = plaque_immatriculation_regex.search(text_espaces)
    assert match_espaces is None
