import sys
import threading

import pytest
from src.business_object.pii_entity import PiiEntity
from src.business_object.pii_type import PiiType
from src.service.base_detector import PiiDetector
from src.service.ner_detector import (
    DEFAULT_LABEL_PRECISION,
    GUESSED_TYPE_FACTOR,
    NerDetector,
    NerUnavailableError,
)

from tests.test_service.tests_ner.fakes import FakeNlp, FakeSpacyModule

PER = DEFAULT_LABEL_PRECISION["PER"]


def found(entities: list[PiiEntity], text: str) -> list[tuple[PiiType, str]]:
    """Couples (type, passage) détectés, pour des assertions lisibles."""
    return [(e.pii_type, e.get_text(text)) for e in entities]


def detect(text: str, *entities: tuple[str, str]) -> list[tuple[PiiType, str]]:
    """Détection sur un texte que le faux modèle annote avec les couples (passage, étiquette)."""
    return found(NerDetector(nlp=FakeNlp(*entities)).detect(text), text)


# Interface et chargement du modèle


def test_respecte_l_interface_pii_detector():
    # GIVEN
    detector = NerDetector(nlp=FakeNlp())
    # THEN
    assert isinstance(detector, PiiDetector)
    assert detector.name == "NerDetector"
    assert detector.is_available() is True


def test_modele_absent_indisponible_sans_lever_d_erreur():
    # GIVEN : un modèle qui n'existe pas (ou spaCy absent, comme dans la CI)
    detector = NerDetector(model_name="modele_inexistant")
    # WHEN / THEN
    assert detector.is_available() is False
    with pytest.raises(NerUnavailableError, match="modele_inexistant"):
        detector.detect("Jean Dupont")


def test_charge_seulement_le_composant_ner_et_une_seule_fois(monkeypatch):
    # GIVEN
    spacy = FakeSpacyModule(nlp=FakeNlp(("Jean Dupont", "PER")))
    monkeypatch.setitem(sys.modules, "spacy", spacy)
    detector = NerDetector()
    assert spacy.loads == []  # rien n'est chargé à la création
    # WHEN
    detector.is_available()
    detector.detect("Jean Dupont")
    detector.detect("Jean Dupont")
    # THEN
    assert len(spacy.loads) == 1
    assert spacy.loads[0]["name"] == "fr_core_news_lg"
    assert {"parser", "lemmatizer", "tok2vec"} <= set(spacy.loads[0]["exclude"])


def test_echec_du_chargement_retenu(monkeypatch):
    # GIVEN
    spacy = FakeSpacyModule(error=OSError("[E050] Can't find model"))
    monkeypatch.setitem(sys.modules, "spacy", spacy)
    detector = NerDetector()
    # WHEN
    available = [detector.is_available(), detector.is_available()]
    # THEN
    assert available == [False, False]
    assert len(spacy.loads) == 1


def test_morceau_trop_petit_refuse():
    with pytest.raises(ValueError):
        NerDetector(nlp=FakeNlp(), max_chunk_chars=50)


def test_texte_vide_sans_appel_au_modele():
    # GIVEN
    nlp = FakeNlp()
    # WHEN
    entities = NerDetector(nlp=nlp).detect("  \n ")
    # THEN
    assert entities == []
    assert nlp.calls == []


def test_confiance_lue_dans_les_metadonnees_du_modele():
    # GIVEN
    meta = {"performance": {"ents_per_type": {"PER": {"p": 0.9067, "r": 0.92, "f": 0.91}}}}
    detector = NerDetector(nlp=FakeNlp(("Jean Dupont", "PER"), meta=meta))
    # WHEN
    entities = detector.detect("Jean Dupont")
    # THEN
    assert [e.confidence for e in entities] == [0.9067, 0.9067]
    assert all(e.detector == "NerDetector" for e in entities)


# Personnes


def test_decoupe_prenom_et_nom():
    # GIVEN
    text = "Je m'appelle Jean Dupont."
    # WHEN
    entities = NerDetector(nlp=FakeNlp(("Jean Dupont", "PER"))).detect(text)
    # THEN
    assert found(entities, text) == [(PiiType.PRENOM, "Jean"), (PiiType.NOM, "Dupont")]
    assert [(e.start, e.end) for e in entities] == [(13, 17), (18, 24)]
    assert all(e.matches(text) and e.confidence == PER for e in entities)


@pytest.mark.parametrize(
    "text, person, expected",
    [
        ("M. Dupont ignore la procédure.", "M. Dupont", "Dupont"),
        ("Courrier de Mme Durand.", "Durand", "Durand"),  # civilité hors de l'entité
        ("Présents : Me Lefèvre, avocat.", "Me Lefèvre", "Lefèvre"),
        ("Signé : Monsieur Martin", "Monsieur Martin", "Martin"),
    ],
)
def test_civilite_ecartee_et_mot_seul_compte_comme_nom(text, person, expected):
    assert detect(text, (person, "PER")) == [(PiiType.NOM, expected)]


@pytest.mark.parametrize(
    "text, person",
    [
        ("Madame, Monsieur,", "Madame"),
        ("Monsieur le Directeur,", "Monsieur le Directeur"),
        ("Le Directeur vous répondra.", "Le Directeur"),
        ("Cordialement,", "Cordialement"),
        ("Bonjour,", "Bonjour"),
    ],
)
def test_formules_et_titres_ne_sont_pas_des_personnes(text, person):
    assert detect(text, (person, "PER")) == []


def test_civilite_titre_puis_nom():
    text = "Le maire Jean Dupont a signé."
    assert detect(text, ("maire Jean Dupont", "PER")) == [
        (PiiType.PRENOM, "Jean"),
        (PiiType.NOM, "Dupont"),
    ]


@pytest.mark.parametrize(
    "person, expected",
    [
        ("DUPONT Jean", [(PiiType.NOM, "DUPONT"), (PiiType.PRENOM, "Jean")]),
        ("Jean DUPONT", [(PiiType.PRENOM, "Jean"), (PiiType.NOM, "DUPONT")]),
        (
            "Jean-Pierre DE LA FONTAINE",
            [(PiiType.PRENOM, "Jean-Pierre"), (PiiType.NOM, "DE LA FONTAINE")],
        ),
    ],
)
def test_nom_en_capitales(person, expected):
    assert detect(f"{person}\n", (person, "PER")) == expected


@pytest.mark.parametrize(
    "person, first_names, surname",
    [
        ("Marie de La Fontaine", "Marie", "de La Fontaine"),
        ("Sophie Le Goff", "Sophie", "Le Goff"),
        ("Fatima Zahra El Amrani", "Fatima Zahra", "El Amrani"),
        ("Jean-Pierre Martin-Dufour", "Jean-Pierre", "Martin-Dufour"),
        ("Jean d'Ormesson", "Jean", "d'Ormesson"),
    ],
)
def test_particules_et_noms_composes(person, first_names, surname):
    assert detect(f"Présent : {person}.", (person, "PER")) == [
        (PiiType.PRENOM, first_names),
        (PiiType.NOM, surname),
    ]


def test_nom_avec_particule_sans_prenom():
    assert detect("Selon de Gaulle,", ("de Gaulle", "PER")) == [(PiiType.NOM, "de Gaulle")]


def test_mot_isole_type_par_les_autres_mentions_du_document():
    # GIVEN
    text = "Paul est arrivé. Paul Girard a prévenu Dupont, puis Jean Dupont."
    entities = [("Paul Girard", "PER"), ("Jean Dupont", "PER"), ("Paul", "PER"), ("Dupont", "PER")]
    # WHEN
    result = NerDetector(nlp=FakeNlp(*entities)).detect(text)
    # THEN
    assert found(result, text) == [
        (PiiType.PRENOM, "Paul"),
        (PiiType.PRENOM, "Paul"),
        (PiiType.NOM, "Girard"),
        (PiiType.NOM, "Dupont"),
        (PiiType.PRENOM, "Jean"),
        (PiiType.NOM, "Dupont"),
    ]
    assert all(e.confidence == PER for e in result)


def test_mot_isole_sans_indice_compte_comme_prenom_avec_confiance_reduite():
    # GIVEN
    text = "Ma fille Emma est inscrite."
    # WHEN
    entities = NerDetector(nlp=FakeNlp(("Emma", "PER"))).detect(text)
    # THEN
    assert found(entities, text) == [(PiiType.PRENOM, "Emma")]
    assert entities[0].confidence == round(PER * GUESSED_TYPE_FACTOR, 4)


def test_mot_isole_en_capitales_compte_comme_nom():
    assert detect("Signé : DUPONT", ("DUPONT", "PER")) == [(PiiType.NOM, "DUPONT")]


def test_entite_a_cheval_sur_deux_lignes():
    # Le modèle rattache parfois le numéro de rue de la ligne suivante à la personne
    text = "DUPONT Jean\n4 impasse des Lilas"
    assert detect(text, ("DUPONT Jean\n4", "PER")) == [
        (PiiType.NOM, "DUPONT"),
        (PiiType.PRENOM, "Jean"),
    ]


def test_le_point_final_n_appartient_pas_au_nom():
    assert detect("Signé : J. Dupont.", ("J. Dupont.", "PER")) == [
        (PiiType.PRENOM, "J."),
        (PiiType.NOM, "Dupont"),
    ]


# Lieux et adresses


def test_ville():
    assert detect("Il habite à Rennes.", ("Rennes", "LOC")) == [(PiiType.VILLE, "Rennes")]


def test_lieu_qui_n_identifie_personne():
    assert detect("Je réside en France.", ("France", "LOC")) == []


@pytest.mark.parametrize(
    "text, place, expected",
    [
        ("À la Préfecture d'Ille-et-Vilaine.", "Préfecture d'Ille-et-Vilaine", "Ille-et-Vilaine"),
        ("Le service de la Région Bretagne.", "Région Bretagne", "Bretagne"),
    ],
)
def test_organisme_devant_le_lieu(text, place, expected):
    assert detect(text, (place, "LOC")) == [(PiiType.VILLE, expected)]


def test_organisme_sans_lieu():
    assert detect("le service de la Ville de Rennes", ("Ville de", "LOC")) == []


def test_adresse_reunie_d_un_seul_tenant():
    # GIVEN
    text = "domicilié au 12 rue des Lilas, 35000 Rennes, depuis 2020"
    # WHEN
    result = detect(text, ("rue des Lilas", "LOC"), ("Rennes", "LOC"))
    # THEN
    assert result == [(PiiType.ADRESSE_POSTALE, "12 rue des Lilas, 35000 Rennes")]


def test_adresse_d_en_tete_sur_deux_lignes():
    # Le modèle prend le nom de la voie pour une personne
    text = "DUPONT Jean\n4 avenue Jean Jaurès\n69007 Lyon\n\nObjet : changement de situation"
    result = detect(text, ("DUPONT Jean", "PER"), ("Jean Jaurès", "PER"), ("Lyon", "LOC"))
    assert result == [
        (PiiType.NOM, "DUPONT"),
        (PiiType.PRENOM, "Jean"),
        (PiiType.ADRESSE_POSTALE, "4 avenue Jean Jaurès\n69007 Lyon"),
    ]


def test_voie_dont_le_modele_ne_releve_que_le_nom():
    text = "Il habite rue des Lilas depuis peu."
    assert detect(text, ("Lilas", "LOC")) == [(PiiType.ADRESSE_POSTALE, "rue des Lilas")]


def test_voie_au_nom_de_mot_courant_numerotee():
    text = "Rendez-vous au 3 bis place de la Mairie."
    assert detect(text, ("Mairie", "LOC")) == [
        (PiiType.ADRESSE_POSTALE, "3 bis place de la Mairie")
    ]


def test_mot_courant_sans_numero_n_est_pas_une_voie():
    # « place » est ici un nom commun
    assert detect("Il viendra à la place de Jean.", ("Jean", "PER")) == [(PiiType.PRENOM, "Jean")]


def test_ville_rattachee_a_l_adresse_qui_la_precede():
    text = "La société, sise 25 place de la République, Nantes, recrute."
    result = detect(text, ("place de la République", "LOC"), ("Nantes", "LOC"))
    assert result == [(PiiType.ADRESSE_POSTALE, "25 place de la République, Nantes")]


def test_ville_distincte_de_l_adresse():
    text = "au 8 boulevard de la Liberté à Lille"
    result = detect(text, ("boulevard de la Liberté", "LOC"), ("Lille", "LOC"))
    assert result == [
        (PiiType.ADRESSE_POSTALE, "8 boulevard de la Liberté"),
        (PiiType.VILLE, "Lille"),
    ]


def test_ligne_vide_entre_deux_adresses():
    text = "12 rue des Lilas\n\n35000 Rennes"
    result = detect(text, ("rue des Lilas", "LOC"), ("Rennes", "LOC"))
    assert result == [
        (PiiType.ADRESSE_POSTALE, "12 rue des Lilas"),
        (PiiType.ADRESSE_POSTALE, "35000 Rennes"),
    ]


# Organisations


def test_entreprise():
    text = "Je travaille chez Renault."
    assert detect(text, ("Renault", "ORG")) == [(PiiType.ENTREPRISE, "Renault")]


@pytest.mark.parametrize(
    "text, organisation",
    [
        ("Présidente de l'association Les Amis du Vieux Rennes.", "Les Amis du Vieux Rennes"),
        ("Le club de football US Saint-Malo organise un tournoi.", "US Saint-Malo"),
        ("Un don à l'Association Solidarité Bruz.", "Association Solidarité Bruz"),
    ],
)
def test_association(text, organisation):
    assert detect(text, (organisation, "ORG")) == [(PiiType.ASSOCIATION, organisation)]


@pytest.mark.parametrize(
    "text, organisation, expected",
    [
        ("Un courrier de la CAF.", "la CAF", [(PiiType.ENTREPRISE, "CAF")]),
        ("Étudiante à l'ENSAI.", "l'ENSAI", [(PiiType.ENTREPRISE, "ENSAI")]),
        ("Voir la société.", "la société", []),
    ],
)
def test_article_et_elision_devant_une_organisation(text, organisation, expected):
    assert detect(text, (organisation, "ORG")) == expected


def test_misc_retenu_seulement_pour_une_association():
    text = "Au profit de l'association Rêves d'enfants. Bonjour Pierre,"
    result = detect(text, ("Rêves d'enfants", "MISC"), ("Pierre", "MISC"))
    assert result == [(PiiType.ASSOCIATION, "Rêves d'enfants")]


# Contrôle de sortie et robustesse


def test_controle_de_sortie_applique():
    # Une « organisation » de 150 caractères ne peut pas être un seul nom d'entreprise
    name = "Société " + "Durand " * 20
    assert detect(f"{name}.", (name.strip(), "ORG")) == []


def test_long_document_traite_par_morceaux():
    # GIVEN
    text = ("Courrier sans nom. " * 8 + "\n\n") + "Jean Dupont habite à Rennes.\n\n" + "Fin. " * 30
    nlp = FakeNlp(("Jean Dupont", "PER"), ("Rennes", "LOC"))
    # WHEN
    entities = NerDetector(nlp=nlp, max_chunk_chars=150).detect(text)
    # THEN
    assert len(nlp.calls) > 1
    assert found(entities, text) == [
        (PiiType.PRENOM, "Jean"),
        (PiiType.NOM, "Dupont"),
        (PiiType.VILLE, "Rennes"),
    ]


def test_un_seul_appel_au_modele_a_la_fois():
    # GIVEN
    nlp = FakeNlp(("Jean Dupont", "PER"), delay=0.02)
    detector = NerDetector(nlp=nlp)
    threads = [threading.Thread(target=detector.detect, args=("Jean Dupont",)) for _ in range(4)]
    # WHEN
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    # THEN
    assert len(nlp.calls) == 4
    assert nlp.max_concurrent_calls == 1


def test_entites_disjointes_et_triees():
    # GIVEN
    text = "Jean Dupont, 12 rue des Lilas, 35000 Rennes. Renault à Rennes."
    nlp = FakeNlp(
        ("Jean Dupont", "PER"), ("rue des Lilas", "LOC"), ("Rennes", "LOC"), ("Renault", "ORG")
    )
    # WHEN
    entities = NerDetector(nlp=nlp).detect(text)
    # THEN
    assert entities == sorted(entities, key=lambda e: (e.start, e.end))
    assert not any(a.overlaps(b) for i, a in enumerate(entities) for b in entities[i + 1 :])
