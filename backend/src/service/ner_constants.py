"""Constants, lexical lists, and compiled regex patterns for the spaCy NER detector."""

import re

from src.business_object.pii_type import PiiType

DEFAULT_MODEL = "fr_core_news_lg"

# Seul le composant « ner » du modèle sert ici, et il a son propre encodeur. Les autres (analyse
# syntaxique, lemmes…) triplent le temps de chargement et sextuplent celui du traitement, sans
# rendre les entités plus justes sur nos courriers d'essai.
EXCLUDED_COMPONENTS = ("tok2vec", "morphologizer", "parser", "attribute_ruler", "lemmatizer")

# Le modèle consomme une mémoire proportionnelle à la longueur du texte : au-delà, le document
# est traité par morceaux, coupés de préférence entre deux paragraphes.
DEFAULT_MAX_CHUNK_CHARS = 100_000

# Types que ce détecteur peut produire.
NER_PII_TYPES: tuple[PiiType, ...] = (
    PiiType.PRENOM,
    PiiType.NOM,
    PiiType.VILLE,
    PiiType.ADRESSE_POSTALE,
    PiiType.ENTREPRISE,
    PiiType.ASSOCIATION,
)

# Le modèle ne donne pas de probabilité par entité. La confiance d'une entité est la précision
# mesurée du modèle sur son étiquette, lue dans ses métadonnées. Ces valeurs, celles de
# fr_core_news_lg 3.8, ne servent que pour un modèle qui n'en publie pas.
DEFAULT_LABEL_PRECISION = {"PER": 0.91, "LOC": 0.84, "ORG": 0.79, "MISC": 0.73}

# Un mot isolé ne dit pas s'il est un prénom ou un nom. Quand ni une civilité, ni des capitales,
# ni une autre mention dans le document ne tranchent, il est compté comme prénom (un nom de
# famille isolé suit d'ordinaire une civilité), et la confiance est réduite d'autant.
GUESSED_TYPE_FACTOR = 0.8

# Les listes de mots qui suivent sont écrites sans accents ni majuscules : c'est sous cette forme
# que les mots du document leur sont comparés.
CIVILITIES = frozenset(
    {
        "m", "mr", "mme", "mmes", "mlle", "mlles", "monsieur", "madame", "mademoiselle",
        "messieurs", "mesdames", "dr", "docteur", "pr", "professeur", "me", "maitre", "mgr",
    }
)  # fmt: skip

# Titres de fonction : ils désignent un poste (relevé comme POSTE par le LLM), pas une personne.
TITLES = frozenset(
    {
        "directeur", "directrice", "president", "presidente", "maire", "prefet", "prefete",
        "ministre", "procureur", "procureure", "juge", "recteur", "rectrice", "proviseur",
        "proviseure", "principal", "principale", "doyen", "doyenne", "chef", "responsable",
        "inspecteur", "inspectrice", "commissaire", "secretaire", "conseiller", "conseillere",
        "depute", "deputee", "senateur", "senatrice", "adjoint", "adjointe", "gerant", "gerante",
    }
)  # fmt: skip

# Formules d'appel et de politesse que le modèle prend parfois pour des personnes.
FORMULAS = frozenset(
    {
        "bonjour", "bonsoir", "salut", "cher", "chere", "chers", "cheres", "cordialement",
        "amicalement", "sincerement", "respectueusement", "merci", "salutations", "objet",
    }
)  # fmt: skip

ARTICLES = frozenset({"le", "la", "les"})

# Particules : elles font partie du nom de famille (« de La Fontaine », « Le Goff », « El Amrani »).
PARTICLES = frozenset(
    {
        "de", "du", "des", "d", "le", "la", "les", "van", "von", "der", "den", "di", "da",
        "del", "della", "dos", "das", "ben", "ibn", "bin", "al", "el", "ter", "ten",
    }
)  # fmt: skip

# Organismes que le modèle range parmi les lieux : seul le lieu qui les suit est relevé
# (« Préfecture d'Ille-et-Vilaine », « Ville de Rennes »).
INSTITUTIONS = frozenset(
    {
        "prefecture", "sous-prefecture", "region", "departement", "ville", "commune", "mairie",
        "metropole", "agglomeration", "academie", "rectorat", "conseil", "communaute",
    }
)  # fmt: skip

ASSOCIATION_WORDS = frozenset(
    {
        "association", "asso", "amicale", "federation", "club", "comite", "collectif",
        "fondation", "ligue", "cercle", "ong",
    }
)  # fmt: skip

# Cadre commun de tous les documents traités : ces lieux n'identifient personne.
NON_IDENTIFYING_PLACES = frozenset({"france", "europe", "union europeenne"})

# Types de voie, tels qu'ils s'écrivent. Ceux du second groupe sont aussi des mots courants
# (« à la place de Jean ») : devant un nom, ils ne désignent une voie que précédés d'un numéro.
STREET_TYPES = (
    "rue", "avenue", "av", "boulevard", "bd", "impasse", "allée", "allee", "quai", "square",
    "faubourg", "résidence", "residence", "lotissement", "lieu-dit", "rond-point",
)  # fmt: skip
COMMON_WORD_STREET_TYPES = (
    "place", "chemin", "route", "passage", "voie", "cours", "cité", "cite", "sentier", "hameau",
    "esplanade", "parvis", "promenade", "villa", "ruelle", "venelle",
)  # fmt: skip

_STREET_LINK = r"(?:(?:de[ \t]+la|de|du|des)[ \t]+|[dl]['’])?"
_HOUSE_NUMBER = r"\d{1,4}(?:[ \t]?(?:bis|ter|quater|[a-d]))?"

# Un mot : commence par une lettre, garde ses tirets et apostrophes internes (« Jean-Pierre »,
# « d'Ormesson ») et le point d'une initiale (« J. »).
_WORD = re.compile(r"[^\W\d_](?:[\w'’-]*[^\W_])?\.?")
_LEADING_ELISION = re.compile(r"[dDlL]['’](?=[^\W\d_])")
_WORD_BEFORE = re.compile(r"([^\W\d_][\w'’-]*\.?)[ \t]*\Z")
_HOUSE_NUMBER_BEFORE = re.compile(rf"(?<![\w-]){_HOUSE_NUMBER},?[ \t]+\Z", re.IGNORECASE)
_POSTAL_CODE_BEFORE = re.compile(r"(?<![\w-])\d{2} ?\d{3}[ \t]+\Z")
_STREET_BEFORE = re.compile(
    rf"(?<![\w-])(?:{'|'.join(map(re.escape, STREET_TYPES))})\.?[ \t]+{_STREET_LINK}\Z",
    re.IGNORECASE,
)
_NUMBERED_STREET_BEFORE = re.compile(
    rf"(?<![\w-]){_HOUSE_NUMBER},?[ \t]+"
    rf"(?:{'|'.join(map(re.escape, STREET_TYPES + COMMON_WORD_STREET_TYPES))})\.?[ \t]+"
    rf"{_STREET_LINK}\Z",
    re.IGNORECASE,
)
# Ce qui peut séparer deux morceaux d'une même adresse : une virgule, des espaces, un saut de
# ligne (adresse d'en-tête de courrier), jamais une ligne vide.
_ADDRESS_GAP = re.compile(r"[ \t]*,?[ \t]*(?:\r?\n[ \t]*)?")
