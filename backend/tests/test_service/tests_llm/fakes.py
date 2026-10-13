"""
Doublures et outils de test du détecteur LLM : aucun test unitaire n'a besoin d'un modèle allumé
ni du réseau. La CI n'a ni l'un ni l'autre, et un modèle de langage n'est pas déterministe.
"""

import json
from collections.abc import Callable

from src.business_object.pii_entity import PiiEntity
from src.business_object.pii_type import PiiType


def spans(
    entities: list[PiiEntity], text: str, *types: PiiType, min_confidence: float = 0.5
) -> list[str]:
    """Passages détectés pour les types demandés, au-dessus d'un seuil de confiance."""
    return [
        entity.get_text(text)
        for entity in entities
        if entity.pii_type in types and entity.confidence >= min_confidence
    ]


def llm_answer(*entities: tuple[str, str, float]) -> str:
    """Réponse JSON telle qu'un modèle la produirait, à partir de triplets (type, texte, confiance)."""
    return json.dumps(
        {
            "entities": [
                {"type": pii_type, "text": text, "confidence": confidence}
                for pii_type, text, confidence in entities
            ]
        },
        ensure_ascii=False,
    )


class FakeLlmClient:
    """
    Faux client de modèle de langage : répond sans réseau et garde trace des appels reçus.

    answer est soit une réponse fixe, soit une fonction qui reçoit le message utilisateur et
    renvoie la réponse, pour répondre différemment selon le fragment de document.
    """

    def __init__(
        self,
        answer: str | Callable[[str], str] = '{"entities": []}',
        available: bool = True,
        error: Exception | None = None,
    ) -> None:
        self._answer = answer
        self._available = available
        self._error = error
        self.calls: list[dict] = []

    def complete(self, system: str, user: str, json_schema: dict | None = None) -> str:
        self.calls.append({"system": system, "user": user, "json_schema": json_schema})
        if self._error is not None:
            raise self._error
        return self._answer(user) if callable(self._answer) else self._answer

    def is_available(self) -> bool:
        return self._available


class FakeResponse:
    """Réponse HTTP minimale, au sens de requests.Response."""

    def __init__(self, status_code: int = 200, body: object = None) -> None:
        self.status_code = status_code
        self._body = body

    def json(self) -> object:
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


class FakeSession:
    """
    Faux transport HTTP, au sens de requests.Session : renvoie, dans l'ordre, les réponses ou
    les exceptions prévues, et enregistre chaque requête.
    """

    def __init__(self, *outcomes: FakeResponse | Exception) -> None:
        self._outcomes = list(outcomes)
        self.requests: list[dict] = []

    def post(self, url: str, **kwargs) -> FakeResponse:
        return self._next("POST", url, kwargs)

    def get(self, url: str, **kwargs) -> FakeResponse:
        return self._next("GET", url, kwargs)

    def _next(self, method: str, url: str, kwargs: dict) -> FakeResponse:
        self.requests.append({"method": method, "url": url, **kwargs})
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def completion(content: str | None, finish_reason: str = "stop") -> FakeResponse:
    """Réponse de /chat/completions au format OpenAI."""
    return FakeResponse(
        200,
        {
            "choices": [
                {
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": finish_reason,
                }
            ]
        },
    )
