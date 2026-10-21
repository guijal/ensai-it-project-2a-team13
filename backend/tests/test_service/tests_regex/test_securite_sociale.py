from src.service.detecteur_regex import securite_sociale_regex


def test_securite_sociale_valide():
    """
    Tester si la regex reconnait correctement
    des numéros de sécurité sociale valides
    """
    # GIVEN
    text1 = "1 85 12 75 108 123 45"
    # WHEN
    match1 = securite_sociale_regex.search(text1)
    # THEN
    assert match1 is not None
    assert match1.group() == "1 85 12 75 108 123 45"

    # GIVEN
    text2 = "NIR : 185127510812345"
    # WHEN
    match2 = securite_sociale_regex.search(text2)
    # THEN
    assert match2 is not None
    assert match2.group() == "185127510812345"

    # GIVEN
    text3 = "NIR 1 : 185127510812345, NIR 2 : 285127510812345"
    # WHEN
    matches = list(securite_sociale_regex.finditer(text3))
    # THEN
    assert len(matches) == 2
    assert matches[0].group() == "185127510812345"
    assert matches[1].group() == "285127510812345"


def test_securite_sociale_invalide():
    """
    Tester si la regex ne détecte pas des numéros
    de sécurité sociale invalides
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

    # GIVEN
    text3 = "18512751081234"
    # WHEN
    match3 = securite_sociale_regex.search(text3)
    # THEN
    assert match3 is None

    # GIVEN
    text4 = "ABC127510812345"
    # WHEN
    match4 = securite_sociale_regex.search(text4)
    # THEN
    assert match4 is None


def test_securite_sociale_ne_detecte_pas_une_sous_chaine():
    """
    Vérifier que la regex ne détecte pas un numéro de sécurité sociale
    valide à l'intérieur d'une chaîne plus longue.
    """
    # GIVEN
    text = "Numéro invalide : 91851275108123459"
    # WHEN
    matches = list(securite_sociale_regex.finditer(text))
    # THEN
    assert not matches


def test_securite_sociale_corse_et_separateurs_tirets():
    """
    Vérifier la détection des départements corses (2A, 2B) et des séparateurs par tirets.
    """
    # GIVEN : NIR Corse 2A avec espaces
    text_corse_2a = "Dossier NIR : 1 85 05 2A 115 123 45"
    match_2a = securite_sociale_regex.search(text_corse_2a)
    assert match_2a is not None
    assert match_2a.group() == "1 85 05 2A 115 123 45"

    # GIVEN : NIR Corse 2B avec tirets
    text_corse_2b = "Dossier NIR : 2-90-08-2B-004-567-89"
    match_2b = securite_sociale_regex.search(text_corse_2b)
    assert match_2b is not None
    assert match_2b.group() == "2-90-08-2B-004-567-89"

    # GIVEN : NIR continental avec séparateurs tirets
    text_tirets = "NIR : 1-85-12-75-108-123-45"
    match_tirets = securite_sociale_regex.search(text_tirets)
    assert match_tirets is not None
    assert match_tirets.group() == "1-85-12-75-108-123-45"


def test_securite_sociale_premier_chiffre_invalide():
    """
    Vérifier qu'un NIR commençant par un chiffre autre que 1 ou 2 est rejeté.
    """
    # GIVEN : commence par 3 (sexe non valide en France)
    text_invalide = "NIR non valide : 3 85 12 75 108 123 45"
    match = securite_sociale_regex.search(text_invalide)
    assert match is None
