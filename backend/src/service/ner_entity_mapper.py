"""Pure post-processing helpers that map raw spaCy NER spans to application PiiEntity types."""

import unicodedata
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING

from src.business_object.pii_type import PiiType
from src.service.ner_constants import (
    _ADDRESS_GAP,
    _HOUSE_NUMBER_BEFORE,
    _LEADING_ELISION,
    _NUMBERED_STREET_BEFORE,
    _POSTAL_CODE_BEFORE,
    _STREET_BEFORE,
    _WORD,
    _WORD_BEFORE,
    ARTICLES,
    ASSOCIATION_WORDS,
    CIVILITIES,
    COMMON_WORD_STREET_TYPES,
    DEFAULT_LABEL_PRECISION,
    FORMULAS,
    INSTITUTIONS,
    NON_IDENTIFYING_PLACES,
    PARTICLES,
    STREET_TYPES,
    TITLES,
)

if TYPE_CHECKING:
    from spacy.language import Language

# Typed intermediate span before final conversion to PiiEntity: (start, end, type, confidence)
FoundEntity = tuple[int, int, PiiType, float]


def canonical(text: str) -> str:
    """Return a normalized comparison key (no leading elision, no trailing dot, ASCII-folded lowercase)."""
    stripped = _LEADING_ELISION.sub("", text.strip(), count=1).rstrip(".")
    decomposed = unicodedata.normalize("NFKD", stripped)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).casefold()


_STREET_WORDS = frozenset(canonical(word) for word in STREET_TYPES + COMMON_WORD_STREET_TYPES)


@dataclass(frozen=True)
class WordToken:
    """Document token with character offsets."""

    start: int
    end: int
    text: str

    @property
    def canonical(self) -> str:
        """Return the normalized lowercase form of the token."""
        return canonical(self.text)

    @property
    def capitalized(self) -> bool:
        """Return True if the token starts with an uppercase letter."""
        return self.text[:1].isupper()

    @property
    def in_capitals(self) -> bool:
        """Return True for a multi-letter all-uppercase token (e.g. 'DUPONT')."""
        letters = [char for char in self.text if char.isalpha()]
        return len(letters) >= 2 and all(char.isupper() for char in letters)

    @property
    def is_civility(self) -> bool:
        """Return True if the token represents a recognized title or civility."""
        # 'me' is only a civility (Maître) when capitalized; otherwise it is a pronoun.
        norm = self.canonical
        return norm in CIVILITIES and (norm != "me" or self.capitalized)

    def without_elision(self) -> "WordToken":
        """Strip a leading French elision prefix (e.g. \"d'Ille-et-Vilaine\" -> 'Ille-et-Vilaine')."""
        if _LEADING_ELISION.match(self.text):
            return WordToken(self.start + 2, self.end, self.text[2:])
        return self


def label_precision(nlp: "Language | None") -> dict[str, float]:
    """Read per-label precision benchmarks from spaCy model metadata, falling back to defaults."""
    precision = dict(DEFAULT_LABEL_PRECISION)
    meta = getattr(nlp, "meta", None)
    per_type = meta.get("performance", {}).get("ents_per_type") if isinstance(meta, dict) else None
    for label, scores in (per_type or {}).items():
        value = scores.get("p") if isinstance(scores, dict) else None
        if isinstance(value, int | float) and 0 < value <= 1:
            precision[label] = float(value)
    return precision


def iter_lines(text: str, start: int, end: int) -> Iterator[tuple[int, int]]:
    """Split a span at newline boundaries so multi-line NER overruns stay separated."""
    position = start
    for line in text[start:end].split("\n"):
        yield position, position + len(line)
        position += len(line) + 1


def extract_words(text: str, start: int, end: int) -> list[WordToken]:
    """Extract word tokens inside [start, end) without surrounding punctuation."""
    words: list[WordToken] = []
    for match in _WORD.finditer(text, start, end):
        word_start, word_end = match.span()
        # Keep trailing dot only for initials/abbreviations ('J.', 'M.'); strip sentence-ending dots.
        if text[word_end - 1] == "." and word_end - word_start > 2:
            word_end -= 1
        words.append(WordToken(word_start, word_end, text[word_start:word_end]))
    return words


def _is_form_of_address(word: WordToken) -> bool:
    """Return True if the token is a civility, job title, or courtesy formula."""
    return word.is_civility or word.canonical in TITLES or word.canonical in FORMULAS


def _preceded_by_civility(text: str, start: int) -> bool:
    """Return True if the immediately preceding word on the same line is a civility."""
    match = _WORD_BEFORE.search(text, max(0, start - 20), start)
    return (
        match is not None and WordToken(match.start(1), match.end(1), match.group(1)).is_civility
    )


def classify_person(
    text: str, words: list[WordToken]
) -> tuple[list[tuple[int, int, PiiType]], WordToken | None]:
    """Split a PER span into PRENOM/NOM parts, returning any ambiguous single token."""
    civility = _preceded_by_civility(text, words[0].start)
    # Strip leading civilities, titles, courtesy formulas, and their attached articles
    # (while preserving nobiliary particles followed by a surname, e.g. 'Le Goff').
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

    first_names, surname = split_name(words)
    parts: list[tuple[int, int, PiiType]] = []
    if first_names:
        parts.append((first_names[0].start, first_names[-1].end, PiiType.PRENOM))
    if surname:
        parts.append((surname[0].start, surname[-1].end, PiiType.NOM))
    return parts, None


def split_name(words: list[WordToken]) -> tuple[list[WordToken], list[WordToken]]:
    """Separate given names from family name in a multi-word person span."""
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
    """Count leading True values in a boolean list."""
    return next((index for index, flag in enumerate(flags) if not flag), len(flags))


def extract_street(text: str, words: list[WordToken]) -> tuple[int, int] | None:
    """Return full street span including house number when the span denotes a thoroughfare."""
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
    """Extend a street span backward to include a preceding house number (e.g. '12 bis')."""
    match = _HOUSE_NUMBER_BEFORE.search(text, max(0, start - 16), start)
    return match.start() if match is not None else start


def classify_place(text: str, words: list[WordToken]) -> tuple[int, int, PiiType] | None:
    """Map a LOC span to VILLE or ADRESSE_POSTALE (when preceded by a postal code)."""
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
    if canonical(text[start:end]) in NON_IDENTIFYING_PLACES:
        return None
    return start, end, PiiType.VILLE


def classify_organisation(
    text: str, words: list[WordToken], label: str
) -> tuple[int, int, PiiType] | None:
    """Map an ORG/MISC span to ASSOCIATION or ENTREPRISE (None for non-association MISC)."""
    while words and words[0].canonical in ARTICLES and not words[0].capitalized:
        words = words[1:]
    if words:
        words = [words[0].without_elision(), *words[1:]]
    if not any(word.capitalized for word in words):
        return None
    start, end = words[0].start, words[-1].end
    line_start = text.rfind("\n", 0, start) + 1
    preceding = extract_words(text, max(line_start, start - 40), start)[-3:]
    if any(word.canonical in ASSOCIATION_WORDS for word in words + preceding):
        return start, end, PiiType.ASSOCIATION
    if label == "ORG":
        return start, end, PiiType.ENTREPRISE
    return None


def merge_addresses(text: str, found: list[FoundEntity]) -> list[FoundEntity]:
    """Merge contiguous street, postal code, and city spans into a single ADRESSE_POSTALE."""
    merged: list[FoundEntity] = []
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


def build_known_name_map(text: str, found: list[FoundEntity]) -> dict[str, set[PiiType]]:
    """Index unambiguous first/last name tokens already found in the document."""
    known: dict[str, set[PiiType]] = defaultdict(set)
    for start, end, pii_type, _ in found:
        if pii_type in (PiiType.PRENOM, PiiType.NOM):
            known[canonical(text[start:end])].add(pii_type)
            for word in extract_words(text, start, end):
                if word.canonical not in PARTICLES:
                    known[word.canonical].add(pii_type)
    return known
