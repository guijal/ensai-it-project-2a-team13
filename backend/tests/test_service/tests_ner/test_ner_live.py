"""
Scénarios de détection sur le vrai modèle spaCy, à partir de courriers administratifs réalistes.

Ils sont désactivés par défaut (fixture live_ner, voir conftest.py). Le modèle étant figé par sa
version (fr_core_news_lg 3.8.0), ses réponses sont reproductibles d'une exécution à l'autre.
"""

from src.business_object.pii_type import PiiType


def found(detector, text: str) -> list[tuple[PiiType, str]]:
    return [(e.pii_type, e.get_text(text)) for e in detector.detect(text)]


def test_courrier_complet(live_ner):
    text = (
        "Madame, Monsieur,\nJe soussigné Jean Dupont, domicilié au 12 rue des Lilas, 35000 Rennes, "
        "sollicite le renouvellement de mon titre de séjour.\nVeuillez agréer, Madame, Monsieur, "
        "l'expression de mes salutations distinguées.\nJean Dupont"
    )
    assert found(live_ner, text) == [
        (PiiType.PRENOM, "Jean"),
        (PiiType.NOM, "Dupont"),
        (PiiType.ADRESSE_POSTALE, "12 rue des Lilas, 35000 Rennes"),
        (PiiType.PRENOM, "Jean"),
        (PiiType.NOM, "Dupont"),
    ]


def test_formules_titres_et_civilites_ecartes(live_ner):
    text = (
        "Objet : réclamation\nMonsieur le Directeur,\nSon professeur principal, M. Martin, m'a "
        "indiqué que le dossier était complet.\nCordialement,\nSophie Le Goff"
    )
    assert found(live_ner, text) == [
        (PiiType.NOM, "Martin"),
        (PiiType.PRENOM, "Sophie"),
        (PiiType.NOM, "Le Goff"),
    ]


def test_en_tete_de_courrier(live_ner):
    text = (
        "DUPONT Jean\n4 avenue Jean Jaurès\n69007 Lyon\n\nJe vous informe de mon changement de "
        "situation : je travaille désormais chez Renault à Boulogne-Billancourt."
    )
    assert found(live_ner, text) == [
        (PiiType.NOM, "DUPONT"),
        (PiiType.PRENOM, "Jean"),
        (PiiType.ADRESSE_POSTALE, "4 avenue Jean Jaurès\n69007 Lyon"),
        (PiiType.ENTREPRISE, "Renault"),
        (PiiType.VILLE, "Boulogne-Billancourt"),
    ]


def test_compte_rendu_avec_association(live_ner):
    text = (
        "Présents : Marie de La Fontaine (présidente de l'association Les Amis du Vieux Rennes), "
        "Pierre-Yves Morvan, trésorier, et Me Lefèvre, avocat."
    )
    assert found(live_ner, text) == [
        (PiiType.PRENOM, "Marie"),
        (PiiType.NOM, "de La Fontaine"),
        (PiiType.ASSOCIATION, "Les Amis du Vieux Rennes"),
        (PiiType.PRENOM, "Pierre-Yves"),
        (PiiType.NOM, "Morvan"),
        (PiiType.NOM, "Lefèvre"),
    ]


def test_attestation_employeur(live_ner):
    text = (
        "La société Durand Conseil SARL, sise 25 place de la République à Nantes, atteste que "
        "M. Thomas Nguyen occupe le poste de développeur."
    )
    assert found(live_ner, text) == [
        (PiiType.ENTREPRISE, "Durand Conseil SARL"),
        (PiiType.ADRESSE_POSTALE, "25 place de la République"),
        (PiiType.VILLE, "Nantes"),
        (PiiType.PRENOM, "Thomas"),
        (PiiType.NOM, "Nguyen"),
    ]


def test_prenom_isole_type_par_le_nom_complet(live_ner):
    text = (
        "Vers 14 h, un usager, Paul, a signalé une fuite d'eau. L'agent d'accueil Paul Girard a "
        "prévenu le service technique de la Ville de Rennes."
    )
    assert found(live_ner, text) == [
        (PiiType.PRENOM, "Paul"),
        (PiiType.PRENOM, "Paul"),
        (PiiType.NOM, "Girard"),
        (PiiType.VILLE, "Rennes"),
    ]


def test_la_france_n_est_pas_caviardee(live_ner):
    text = "Je déclare sur l'honneur résider en France depuis 2015, au 8 boulevard de la Liberté."
    assert (PiiType.VILLE, "France") not in found(live_ner, text)
    assert (PiiType.ADRESSE_POSTALE, "8 boulevard de la Liberté") in found(live_ner, text)
