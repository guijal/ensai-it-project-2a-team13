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
import threading
import time
from typing import TYPE_CHECKING

from src.business_object.pii_entity import PiiEntity
from src.business_object.pii_type import PiiType
from src.service.base_detector import PiiDetector
from src.service.llm.llm_detector import resolve_overlaps, split_into_chunks
from src.service.llm.output_validator import OutputValidator
from src.service.ner_constants import (
    DEFAULT_LABEL_PRECISION,  # noqa: F401
    DEFAULT_MAX_CHUNK_CHARS,
    DEFAULT_MODEL,
    EXCLUDED_COMPONENTS,
    GUESSED_TYPE_FACTOR,
    NER_PII_TYPES,
)
from src.service.ner_entity_mapper import (
    FoundEntity,
    WordToken,
    build_known_name_map,
    classify_organisation,
    classify_person,
    classify_place,
    extract_street,
    extract_words,
    iter_lines,
    label_precision,
    merge_addresses,
)

if TYPE_CHECKING:
    from spacy.language import Language

logger = logging.getLogger(__name__)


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
        self._precision = label_precision(nlp)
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
        self._precision = label_precision(nlp)
        self._nlp = nlp
        logger.info(
            "Modèle NER %s chargé en %.1f s", self._model_name, time.perf_counter() - started
        )

    def _to_entities(self, text: str, spans: list[tuple[int, int, str]]) -> list[PiiEntity]:
        """Convert raw spaCy spans (start, end, label) into application PiiEntity objects."""
        found: list[FoundEntity] = []
        isolated: list[WordToken] = []
        for start, end, label in spans:
            confidence = self._precision.get(label, 0.0)
            for line_start, line_end in iter_lines(text, start, end):
                words = extract_words(text, line_start, line_end)
                if not words:
                    continue
                if label in ("PER", "LOC") and (street := extract_street(text, words)) is not None:
                    found.append((*street, PiiType.ADRESSE_POSTALE, confidence))
                elif label == "PER":
                    parts, word = classify_person(text, words)
                    found.extend((s, e, pii_type, confidence) for s, e, pii_type in parts)
                    if word is not None:
                        isolated.append(word)
                elif label == "LOC":
                    if (place := classify_place(text, words)) is not None:
                        found.append((*place, confidence))
                elif (organisation := classify_organisation(text, words, label)) is not None:
                    found.append((*organisation, confidence))

        found.extend(self._resolve_isolated(text, isolated, found))
        return [
            PiiEntity(start, end, pii_type, round(confidence, 4), self.name)
            for start, end, pii_type, confidence in merge_addresses(text, found)
        ]

    def _resolve_isolated(
        self, text: str, isolated: list[WordToken], found: list[FoundEntity]
    ) -> list[FoundEntity]:
        """Resolve single-word person mentions using unambiguous mentions elsewhere in the text."""
        known = build_known_name_map(text, found)
        confidence = self._precision.get("PER", 0.0)
        resolved: list[FoundEntity] = []
        for word in isolated:
            types = known.get(word.canonical, set())
            if len(types) == 1:
                resolved.append((word.start, word.end, next(iter(types)), confidence))
            else:
                resolved.append(
                    (word.start, word.end, PiiType.PRENOM, confidence * GUESSED_TYPE_FACTOR)
                )
        return resolved
