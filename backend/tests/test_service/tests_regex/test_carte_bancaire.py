from src.service.detecteur_regex import carte_bancaire_regex


def test_carte_bancaire_valide():
    """
    Tester si la regex reconnait correctement des numéros de carte bancaire valides
    """
    # GIVEN
    text1 = "4111 1111 1111 1111"
    # WHEN
    match1 = carte_bancaire_regex.search(text1)
    # THEN
    assert match1 is not None
    assert match1.group() == "4111 1111 1111 1111"

    # GIVEN
    text2 = "Carte bancaire : 4111111111111111"
    # WHEN
    match2 = carte_bancaire_regex.search(text2)
    # THEN
    assert match2 is not None
    assert match2.group() == "4111111111111111"

    # GIVEN
    text3 = "Carte 1 : 4111 1111 1111 1111, carte 2 : 5555 5555 5555 4444"
    # WHEN
    match3 = list(carte_bancaire_regex.finditer(text3))
    # THEN
    assert len(match3) == 2
    assert match3[0].group() == "4111 1111 1111 1111"
    assert match3[1].group() == "5555 5555 5555 4444"

    # GIVEN
    text4 = "Numéro : 4111-1111-1111-1111"
    # WHEN
    match4 = carte_bancaire_regex.search(text4)
    # THEN
    assert match4 is not None
    assert match4.group() == "4111-1111-1111-1111"


def test_carte_bancaire_invalide():
    """
    Tester si la regex ne détecte pas des numéros de carte bancaire invalides
    """
    # GIVEN
    text1 = "4111 1111 1111"
    # WHEN
    match1 = carte_bancaire_regex.search(text1)
    # THEN
    assert match1 is None

    # GIVEN
    text2 = "4111 1111 1111 11111"
    # WHEN
    match2 = carte_bancaire_regex.search(text2)
    # THEN
    assert match2 is None

    # GIVEN
    text3 = "4111 1111 1111 111"
    # WHEN
    match3 = carte_bancaire_regex.search(text3)
    # THEN
    assert match3 is None

    # GIVEN
    text4 = "4111 1111 1111 11111"
    # WHEN
    match4 = carte_bancaire_regex.search(text4)
    # THEN
    assert match4 is None


def test_carte_bancaire_dans_texte():
    """
    Tester que la regex détecte correctement une carte bancaire
    lorsqu'elle est intégrée dans une phrase.
    """
    # GIVEN
    text = "Le numéro de carte du client est 4111 1111 1111 1111."

    # WHEN
    match = carte_bancaire_regex.search(text)

    # THEN
    assert match is not None
    assert match.group() == "4111 1111 1111 1111"


def test_carte_bancaire_multiples():
    """
    Tester la détection de plusieurs cartes bancaires dans un même texte.
    """
    # GIVEN
    text = (
        "Carte principale : 4111 1111 1111 1111, "
        "carte secondaire : 5555 5555 5555 4444."
    )

    # WHEN
    matches = list(carte_bancaire_regex.finditer(text))

    # THEN
    assert len(matches) == 2
    assert matches[0].group() == "4111 1111 1111 1111"
    assert matches[1].group() == "5555 5555 5555 4444"


def test_carte_bancaire_ne_detecte_pas_une_sous_chaine():
    """
    Vérifier que la regex ne détecte pas une partie d'un numéro
    comportant trop de chiffres.
    """
    # GIVEN
    text = "Numéro invalide : 1234 4111 1111 1111 1111 5678"

    # WHEN
    matches = list(carte_bancaire_regex.finditer(text))

    # THEN
    assert len(matches) == 0


def test_carte_bancaire_avec_tirets():
    """
    Vérifier que les cartes bancaires séparées par des tirets sont reconnues.
    """
    # GIVEN : carte bancaire séparée par des tirets
    text = "Paiement CB : 4970-1234-5678-9012 validé."
    match = carte_bancaire_regex.search(text)
    assert match is not None
    assert match.group() == "4970-1234-5678-9012"
