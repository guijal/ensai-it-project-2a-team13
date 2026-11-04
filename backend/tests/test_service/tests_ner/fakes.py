"""
Doublures de test du détecteur NER : aucun test unitaire n'a besoin de spaCy ni de son modèle,
que la CI n'installe pas.
"""

import re
import threading
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class FakeEnt:
    """Entité au sens de spacy.tokens.Span : seules ses positions et son étiquette servent."""

    start_char: int
    end_char: int
    label_: str


@dataclass(frozen=True)
class FakeDoc:
    """Document annoté au sens de spacy.tokens.Doc."""

    ents: tuple[FakeEnt, ...]


class FakeNlp:
    """
    Faux pipeline spaCy : annote chaque occurrence des passages prévus avec leur étiquette.

    Comme spaCy, il ne rend jamais deux entités qui se chevauchent : à position égale, le passage
    le plus long l'emporte. Il garde trace des textes reçus et du plus grand nombre d'appels
    simultanés observé.
    """

    def __init__(
        self,
        *entities: tuple[str, str],
        meta: dict | None = None,
        error: Exception | None = None,
        delay: float = 0.0,
    ) -> None:
        self._entities = entities
        self.meta = meta if meta is not None else {}
        self._error = error
        self._delay = delay
        self.calls: list[str] = []
        self.max_concurrent_calls = 0
        self._running = 0
        self._counter_lock = threading.Lock()

    def __call__(self, text: str) -> FakeDoc:
        with self._counter_lock:
            self.calls.append(text)
            self._running += 1
            self.max_concurrent_calls = max(self.max_concurrent_calls, self._running)
        try:
            time.sleep(self._delay)
            if self._error is not None:
                raise self._error
            return FakeDoc(self._annotate(text))
        finally:
            with self._counter_lock:
                self._running -= 1

    def _annotate(self, text: str) -> tuple[FakeEnt, ...]:
        candidates = sorted(
            (
                FakeEnt(match.start(), match.end(), label)
                for value, label in self._entities
                for match in re.finditer(re.escape(value), text)
            ),
            key=lambda ent: (ent.start_char, -ent.end_char),
        )
        kept: list[FakeEnt] = []
        for ent in candidates:
            if not kept or ent.start_char >= kept[-1].end_char:
                kept.append(ent)
        return tuple(kept)


class FakeSpacyModule:
    """Faux module spacy, à installer dans sys.modules : compte les chargements demandés."""

    def __init__(self, nlp: FakeNlp | None = None, error: Exception | None = None) -> None:
        self._nlp = nlp
        self._error = error
        self.loads: list[dict] = []

    def load(self, name: str, **kwargs) -> FakeNlp:
        self.loads.append({"name": name, **kwargs})
        if self._error is not None:
            raise self._error
        return self._nlp
