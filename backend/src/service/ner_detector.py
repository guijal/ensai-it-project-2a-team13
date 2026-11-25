"""
Détecteur de données personnelles par reconnaissance d'entités nommées (FO1).

Troisième implémentation de PiiDetector, à côté des expressions régulières et du modèle de
langage : un modèle spaCy entraîné à repérer les personnes, les lieux et les organisations
(fr_core_news_lg). Il tourne en local, sans service extérieur, en quelques millisecondes par
document, et donne directement des positions exactes, là où le LLM cite du texte qu'il faut
retrouver. Il sert de point de comparaison avec le LLM, et le relaie quand celui-ci est
indisponible.

Le modèle ne connaît que quatre étiquettes, plus larges que les types de l'application :
- PER (personne) est découpé en PRENOM et NOM, comme le fait le LLM : la pseudonymisation
  remplace un prénom par un prénom. Les civilités, titres de fonction et formules de politesse
  que le modèle prend pour des personnes (« Madame », « Monsieur le Directeur ») sont écartés ;
- LOC (lieu) donne une VILLE, ou une ADRESSE_POSTALE quand le lieu est une voie (« rue des
  Lilas ») ou suit un code postal. Numéro, voie, code postal et commune qui se suivent forment
  une seule adresse, comme le demande le LLM ;
- ORG (organisation) donne une ASSOCIATION quand le texte la désigne comme telle, une ENTREPRISE
  sinon ;
- MISC (œuvres, événements…) n'est retenu que pour le nom d'une association.

Les entités passent ensuite par le même contrôle de cohérence que celles du LLM
(OutputValidator).

Le modèle est chargé au premier appel, pas à la création du détecteur, et seul son composant de
reconnaissance d'entités l'est : environ trois secondes, import de spaCy compris. Si spaCy ou le
modèle manque, is_available() renvoie False et detect() lève une NerUnavailableError, jamais une
liste vide.
"""

import logging
import re
import threading
import time
import unicodedata
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING

from src.business_object.pii_entity import PiiEntity
from src.business_object.pii_type import PiiType
from src.service.base_detector import PiiDetector
from src.service.llm.llm_detector import resolve_overlaps, split_into_chunks
from src.service.llm.output_validator import OutputValidator

if TYPE_CHECKING:
    from spacy.language import Language

logger = logging.getLogger(__name__)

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

# Une entité typée, avant sa conversion en PiiEntity : début, fin, type, confiance.
_Found = tuple[int, int, PiiType, float]


def _canonical(text: str) -> str:
    """Forme de comparaison d'un mot ou d'un passage : sans élision initiale (« l'association »),
    sans point final, sans accents, en minuscules."""
    stripped = _LEADING_ELISION.sub("", text.strip(), count=1).rstrip(".")
    decomposed = unicodedata.normalize("NFKD", stripped)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).casefold()


_STREET_WORDS = frozenset(_canonical(word) for word in STREET_TYPES + COMMON_WORD_STREET_TYPES)


@dataclass(frozen=True)
class _Word:
    """Un mot du document et sa position."""

    start: int
    end: int
    text: str

    @property
    def canonical(self) -> str:
        """Return the normalized lowercase form of the token."""
        return _canonical(self.text)

    @property
    def capitalized(self) -> bool:
        """Return True if the token starts with an uppercase letter."""
        return self.text[:1].isupper()

    @property
    def in_capitals(self) -> bool:
        """Vrai pour un mot d'au moins deux lettres écrit en capitales (« DUPONT »)."""
        letters = [char for char in self.text if char.isalpha()]
        return len(letters) >= 2 and all(char.isupper() for char in letters)

    @property
    def is_civility(self) -> bool:
        """Return True if the token represents a recognized title or civility."""
        # « me » n'est une civilité (Maître) qu'avec sa majuscule : sinon c'est un pronom.
        canonical = self.canonical
        return canonical in CIVILITIES and (canonical != "me" or self.capitalized)

    def without_elision(self) -> "_Word":
        """Le mot sans son élision initiale : « d'Ille-et-Vilaine » donne « Ille-et-Vilaine »."""
        if _LEADING_ELISION.match(self.text):
            return _Word(self.start + 2, self.end, self.text[2:])
        return self


class NerUnavailableError(RuntimeError):
    """spaCy ou le modèle de reconnaissance d'entités n'est pas installé."""


class NerDetector(PiiDetector):
    """
    Détecteur de PII fondé sur la reconnaissance d'entités nommées, implémentant PiiDetector.

    Comme les autres détecteurs, detect() est synchrone : la couche service l'exécute dans un fil
    d'exécution. spaCy ne garantit pas qu'un même pipeline puisse servir deux fils à la fois : les
    appels au modèle passent donc un par un, ce qui ne coûte que quelques millisecondes par
    document. Ne pas décorer detect() avec @log, qui journaliserait le document.
    """

    def __init__(
        self,
        model_name: str = DEFAULT_MODEL,
        *,
        nlp: "Language | None" = None,
        validator: OutputValidator | None = None,
        max_chunk_chars: int = DEFAULT_MAX_CHUNK_CHARS,
    ) -> None:
        """
        Args:
            model_name: Nom du modèle spaCy à charger.
            nlp: Pipeline déjà chargé, utilisé tel quel (tests, modèle partagé).
            validator: Contrôle de cohérence des entités.
            max_chunk_chars: Taille maximale d'un morceau de document soumis au modèle.
        """
        super().__init__(name="NerDetector")
        if max_chunk_chars < 100:
            raise ValueError("Un morceau doit pouvoir contenir au moins 100 caractères")
        self._model_name = model_name
        self._nlp = nlp
        self._precision = _label_precision(nlp)
        self._load_error: str | None = None
        self._lock = threading.Lock()
        self._validator = validator if validator is not None else OutputValidator(NER_PII_TYPES)
        self._max_chunk_chars = max_chunk_chars

    @property
    def model_name(self) -> str:
        """Nom du modèle spaCy utilisé."""
        return self._model_name

    def is_available(self) -> bool:
        """
        Indique si le modèle est installé. Le premier appel le charge, en quelques secondes ; un
        échec est retenu, et il faut redémarrer l'application après avoir installé le modèle.
        """
        return self._pipeline() is not None

    def detect(self, text: str) -> list[PiiEntity]:
        """
        Détecte les noms, prénoms, villes, adresses et organisations présents dans le texte.

        Args:
            text: Le document à analyser.

        Returns:
            Les entités détectées, sans chevauchement, triées par position.

        Raises:
            NerUnavailableError: spaCy ou le modèle n'est pas installé.
        """
        if not text.strip():
            return []
        nlp = self._pipeline()
        if nlp is None:
            raise NerUnavailableError(
                f"Modèle NER « {self._model_name} » indisponible : {self._load_error}"
            )
        started = time.perf_counter()
        spans: list[tuple[int, int, str]] = []
        offset = 0
        for chunk in split_into_chunks(text, self._max_chunk_chars):
            if chunk.strip():
                with self._lock:
                    doc = nlp(chunk)
                spans.extend(
                    (offset + ent.start_char, offset + ent.end_char, ent.label_) for ent in doc.ents
                )
            offset += len(chunk)

        entities = resolve_overlaps(
            self._validator.keep_valid(text, self._to_entities(text, spans))
        )
        logger.info(
            "Détection NER : %d entité(s) du modèle, %d retenue(s) en %.0f ms",
            len(spans),
            len(entities),
            (time.perf_counter() - started) * 1000,
        )
        return entities

    def _pipeline(self) -> "Language | None":
        """Le pipeline spaCy, chargé au premier appel ; None si spaCy ou le modèle manque."""
        if self._nlp is None and self._load_error is None:
            with self._lock:
                if self._nlp is None and self._load_error is None:
                    self._load()
        return self._nlp

    def _load(self) -> None:
        """Charge le modèle, ou retient pourquoi il ne peut pas l'être."""
        started = time.perf_counter()
        try:
            # Import différé : spaCy est une dépendance facultative (extra « ner » du backend).
            import spacy

            nlp = spacy.load(self._model_name, exclude=list(EXCLUDED_COMPONENTS))
        except Exception as exc:  # spaCy absent (ImportError), modèle absent (OSError)…
            self._load_error = f"{type(exc).__name__} : {exc}"
            logger.warning("Détecteur NER indisponible : %s", self._load_error)
            return
        self._precision = _label_precision(nlp)
        self._nlp = nlp
        logger.info(
            "Modèle NER %s chargé en %.1f s", self._model_name, time.perf_counter() - started
        )

    def _to_entities(self, text: str, spans: list[tuple[int, int, str]]) -> list[PiiEntity]:
        """Convertit les entités du modèle (position, étiquette) en entités de l'application."""
        found: list[_Found] = []
        isolated: list[_Word] = []
        for start, end, label in spans:
            confidence = self._precision.get(label, 0.0)
            for line_start, line_end in _lines(text, start, end):
                words = _words(text, line_start, line_end)
                if not words:
                    continue
                if label in ("PER", "LOC") and (street := _street(text, words)) is not None:
                    found.append((*street, PiiType.ADRESSE_POSTALE, confidence))
                elif label == "PER":
                    parts, word = _classify_person(text, words)
                    found.extend((s, e, pii_type, confidence) for s, e, pii_type in parts)
                    if word is not None:
                        isolated.append(word)
                elif label == "LOC":
                    if (place := _classify_place(text, words)) is not None:
                        found.append((*place, confidence))
                elif (organisation := _classify_organisation(text, words, label)) is not None:
                    found.append((*organisation, confidence))

        found.extend(self._resolve_isolated(text, isolated, found))
        return [
            PiiEntity(start, end, pii_type, round(confidence, 4), self.name)
            for start, end, pii_type, confidence in _merge_addresses(text, found)
        ]

    def _resolve_isolated(
        self, text: str, isolated: list[_Word], found: list[_Found]
    ) -> list[_Found]:
        """
        Type de chaque prénom ou nom isolé : celui que lui donnent les autres mentions du
        document (« Paul Girard » puis « Paul » : un prénom), prénom à défaut.
        """
        known: dict[str, set[PiiType]] = defaultdict(set)
        for start, end, pii_type, _ in found:
            if pii_type in (PiiType.PRENOM, PiiType.NOM):
                known[_canonical(text[start:end])].add(pii_type)
                for word in _words(text, start, end):
                    if word.canonical not in PARTICLES:
                        known[word.canonical].add(pii_type)

        confidence = self._precision.get("PER", 0.0)
        resolved: list[_Found] = []
        for word in isolated:
            types = known.get(word.canonical, set())
            if len(types) == 1:
                resolved.append((word.start, word.end, next(iter(types)), confidence))
            else:
                resolved.append(
                    (word.start, word.end, PiiType.PRENOM, confidence * GUESSED_TYPE_FACTOR)
                )
        return resolved


def _label_precision(nlp: "Language | None") -> dict[str, float]:
    """Précision mesurée du modèle sur chaque étiquette, lue dans ses métadonnées."""
    precision = dict(DEFAULT_LABEL_PRECISION)
    meta = getattr(nlp, "meta", None)
    per_type = meta.get("performance", {}).get("ents_per_type") if isinstance(meta, dict) else None
    for label, scores in (per_type or {}).items():
        value = scores.get("p") if isinstance(scores, dict) else None
        if isinstance(value, int | float) and 0 < value <= 1:
            precision[label] = float(value)
    return precision


def _lines(text: str, start: int, end: int) -> Iterator[tuple[int, int]]:
    """Découpe un passage aux sauts de ligne : le modèle déborde parfois d'une ligne sur la
    suivante (« DUPONT Jean » suivi du numéro de rue de la ligne d'après)."""
    position = start
    for line in text[start:end].split("\n"):
        yield position, position + len(line)
        position += len(line) + 1


def _words(text: str, start: int, end: int) -> list[_Word]:
    """Mots d'un passage, sans la ponctuation qui les entoure."""
    words: list[_Word] = []
    for match in _WORD.finditer(text, start, end):
        word_start, word_end = match.span()
        # Le point ne fait partie que d'une initiale ou d'une abréviation (« J. », « M. ») : après
        # un mot plus long, il termine la phrase.
        if text[word_end - 1] == "." and word_end - word_start > 2:
            word_end -= 1
        words.append(_Word(word_start, word_end, text[word_start:word_end]))
    return words


def _is_form_of_address(word: _Word) -> bool:
    """Civilité, titre de fonction ou formule de politesse."""
    return word.is_civility or word.canonical in TITLES or word.canonical in FORMULAS


def _preceded_by_civility(text: str, start: int) -> bool:
    """Vrai si le mot qui précède le passage, sur la même ligne, est une civilité (« M. Dupont »)."""
    match = _WORD_BEFORE.search(text, max(0, start - 20), start)
    return match is not None and _Word(match.start(1), match.end(1), match.group(1)).is_civility


def _classify_person(
    text: str, words: list[_Word]
) -> tuple[list[tuple[int, int, PiiType]], _Word | None]:
    """
    Découpe une personne en prénom et nom.

    Returns:
        Les parties dont le type est établi, et le mot isolé dont le type reste à déduire des
        autres mentions du document (None s'il n'y en a pas).
    """
    civility = _preceded_by_civility(text, words[0].start)
    # En tête, civilités, titres et formules ne sont pas des noms, pas plus que l'article qui les
    # accompagne (« Monsieur le Directeur ») ; un article suivi d'un nom est une particule
    # (« Le Goff »).
    while words:
        head = words[0]
        if head.is_civility:
            civility = True
        elif not (
            head.canonical in TITLES
            or head.canonical in FORMULAS
            or (
                head.canonical in ARTICLES
                and (not head.capitalized or len(words) == 1 or _is_form_of_address(words[1]))
            )
        ):
            break
        words = words[1:]

    if not any(word.capitalized for word in words):
        return [], None
    if len(words) == 1:
        word = words[0]
        if civility or word.in_capitals or _LEADING_ELISION.match(word.text):
            return [(word.start, word.end, PiiType.NOM)], None
        return [], word

    first_names, surname = _split_name(words)
    parts: list[tuple[int, int, PiiType]] = []
    if first_names:
        parts.append((first_names[0].start, first_names[-1].end, PiiType.PRENOM))
    if surname:
        parts.append((surname[0].start, surname[-1].end, PiiType.NOM))
    return parts, None


def _split_name(words: list[_Word]) -> tuple[list[_Word], list[_Word]]:
    """
    Sépare les prénoms du nom de famille, dans un nom d'au moins deux mots.

    Le nom écrit en capitales est reconnu en tête comme en fin (« DUPONT Jean », « Jean
    DUPONT »). Sinon, l'ordre usuel s'applique : prénoms puis nom, les particules qui précèdent
    le dernier mot faisant partie du nom (« Marie de La Fontaine », « Sophie Le Goff »).

    Returns:
        Les mots du ou des prénoms, puis ceux du nom.
    """
    capitals = [word.in_capitals for word in words]
    if any(capitals) and not all(capitals):
        leading = _count_leading(capitals)
        if leading and not any(capitals[leading:]):
            return words[leading:], words[:leading]
        trailing = _count_leading(capitals[::-1])
        if trailing and not any(capitals[:-trailing]):
            return words[:-trailing], words[-trailing:]
    surname_start = len(words) - 1
    while surname_start > 0 and words[surname_start - 1].canonical in PARTICLES:
        surname_start -= 1
    return words[:surname_start], words[surname_start:]


def _count_leading(flags: list[bool]) -> int:
    """Nombre de valeurs vraies en tête de liste."""
    return next((index for index, flag in enumerate(flags) if not flag), len(flags))


def _street(text: str, words: list[_Word]) -> tuple[int, int] | None:
    """
    Étendue de la voie, numéro compris, quand le passage en est une (« rue des Lilas ») ou en
    est le nom (« avenue Jean Jaurès », dont le modèle ne relève que « Jean Jaurès ») ; None sinon.
    """
    if words[0].canonical in _STREET_WORDS:
        return _with_house_number(text, words[0].start), words[-1].end
    window_start = max(0, words[0].start - 60)
    match = _NUMBERED_STREET_BEFORE.search(text, window_start, words[0].start)
    if match is not None:
        return match.start(), words[-1].end
    match = _STREET_BEFORE.search(text, window_start, words[0].start)
    if match is not None:
        return _with_house_number(text, match.start()), words[-1].end
    return None


def _with_house_number(text: str, start: int) -> int:
    """Recule le début d'une voie jusqu'au numéro qui la précède (« 12 », « 12 bis »)."""
    match = _HOUSE_NUMBER_BEFORE.search(text, max(0, start - 16), start)
    return match.start() if match is not None else start


def _classify_place(text: str, words: list[_Word]) -> tuple[int, int, PiiType] | None:
    """Ville, ou adresse quand le lieu suit un code postal ; None pour un lieu qui n'identifie
    personne ou un organisme sans lieu."""
    if words[0].canonical in INSTITUTIONS:
        words = words[1:]
        if words and words[0].canonical in ("de", "du", "des", "d"):
            words = words[1:]
    if words:
        words = [words[0].without_elision(), *words[1:]]
    if not any(word.capitalized for word in words):
        return None
    start, end = words[0].start, words[-1].end
    postal_code = _POSTAL_CODE_BEFORE.search(text, max(0, start - 12), start)
    if postal_code is not None:
        return postal_code.start(), end, PiiType.ADRESSE_POSTALE
    if _canonical(text[start:end]) in NON_IDENTIFYING_PLACES:
        return None
    return start, end, PiiType.VILLE


def _classify_organisation(
    text: str, words: list[_Word], label: str
) -> tuple[int, int, PiiType] | None:
    """Association quand le texte la désigne comme telle, entreprise sinon ; None pour une
    entité MISC qui n'est pas une association."""
    while words and words[0].canonical in ARTICLES and not words[0].capitalized:
        words = words[1:]
    if words:
        words = [words[0].without_elision(), *words[1:]]
    if not any(word.capitalized for word in words):
        return None
    start, end = words[0].start, words[-1].end
    line_start = text.rfind("\n", 0, start) + 1
    preceding = _words(text, max(line_start, start - 40), start)[-3:]
    if any(word.canonical in ASSOCIATION_WORDS for word in words + preceding):
        return start, end, PiiType.ASSOCIATION
    if label == "ORG":
        return start, end, PiiType.ENTREPRISE
    return None


def _merge_addresses(text: str, found: list[_Found]) -> list[_Found]:
    """
    Réunit en une seule adresse les morceaux qui se suivent : la voie, puis le code postal et la
    commune, sur la même ligne ou la suivante (« 12 rue des Lilas, 35000 Rennes »).
    """
    merged: list[_Found] = []
    for item in sorted(found, key=lambda f: (f[0], f[1])):
        if merged:
            start, end, pii_type, confidence = merged[-1]
            if (
                pii_type is PiiType.ADRESSE_POSTALE
                and item[2] in (PiiType.ADRESSE_POSTALE, PiiType.VILLE)
                and end <= item[0]
                and _ADDRESS_GAP.fullmatch(text, end, item[0])
            ):
                merged[-1] = (start, item[1], pii_type, min(confidence, item[3]))
                continue
        merged.append(item)
    return merged
