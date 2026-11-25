"""
Client HTTP vers un modèle de langage servi par une API compatible OpenAI.

Le sujet n'autorise que deux fournisseurs :
- Ollama en local (http://localhost:11434/v1), recommandé pour le développement ;
- l'API de l'école sur le SSP Cloud (https://llm.lab.sspcloud.fr/api), qui exige une clé.

Aucune API commerciale n'est autorisée sur du contenu réel. Le client refuse donc d'être
construit sur l'adresse d'un fournisseur commercial connu : c'est l'erreur de configuration la
plus probable, et elle ferait sortir les documents de l'école.

Aucun message d'erreur ni aucune ligne de journal ne reprend le corps d'une réponse : un serveur
qui rejette une requête peut y recopier la requête elle-même, donc le document.
"""

import logging
import os
import threading
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import urlparse

import requests

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "http://localhost:11434/v1"
DEFAULT_MODEL = "gemma4:e4b"
DEFAULT_TIMEOUT = 60.0

# Fournisseurs commerciaux : un hôte égal à l'un d'eux, ou sous-domaine de l'un d'eux, est refusé.
COMMERCIAL_HOSTS = (
    "api.openai.com",
    "openai.azure.com",
    "api.anthropic.com",
    "api.mistral.ai",
    "generativelanguage.googleapis.com",
    "aiplatform.googleapis.com",
    "api.cohere.com",
    "api.cohere.ai",
    "api.groq.com",
    "api.deepseek.com",
    "api.together.xyz",
    "api.perplexity.ai",
    "api.x.ai",
    "openrouter.ai",
)

# Surcharge passagère du serveur : une nouvelle tentative a une chance d'aboutir.
RETRYABLE_STATUS = frozenset({429, 502, 503, 504})


class LlmError(Exception):
    """Échec du détecteur par modèle de langage. Le message ne contient jamais le document."""


class LlmUnavailableError(LlmError):
    """Le service ne répond pas ou refuse de répondre : l'application doit passer en mode dégradé."""


class LlmResponseError(LlmError):
    """Le service a répondu, mais sa réponse est inexploitable."""


class LlmClient:
    """
    Envoie une requête de complétion à un modèle et renvoie le texte de sa réponse.

    Le client ne sait rien des données personnelles : il transporte deux chaînes, le prompt
    système et le message utilisateur, et rend le texte produit par le modèle.
    """

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        model: str = DEFAULT_MODEL,
        *,
        api_key: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = 2,
        backoff: float = 0.5,
        availability_ttl: float = 30.0,
        reasoning_effort: str | None = None,
        session: Any = requests,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """
        Args:
            base_url: Racine de l'API, à laquelle sont ajoutés /chat/completions et /models.
            model: Identifiant du modèle tel que le serveur le liste.
            api_key: Clé d'API, obligatoire pour le SSP Cloud, inutile pour Ollama.
            timeout: Délai maximal d'attente d'une réponse, en secondes.
            max_retries: Nombre de nouvelles tentatives après un échec passager.
            backoff: Attente avant la première nouvelle tentative, doublée à chaque fois.
            availability_ttl: Durée pendant laquelle le résultat de is_available() est réutilisé.
            session: Objet offrant post() et get() : le module requests, une requests.Session,
                ou un faux dans les tests.
            sleep: Fonction d'attente, remplaçable dans les tests.
            clock: Horloge monotone, remplaçable dans les tests.

        Raises:
            ValueError: si l'adresse est invalide ou désigne un fournisseur commercial.
        """
        base_url = normalize_base_url(base_url)
        _check_sovereignty(base_url)
        if timeout <= 0:
            raise ValueError("Le délai d'attente doit être strictement positif")
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._api_key = api_key or None
        self._timeout = timeout
        self._max_retries = max_retries
        self._backoff = backoff
        self._availability_ttl = availability_ttl
        self._reasoning_effort = reasoning_effort
        self._session = session
        self._sleep = sleep
        self._clock = clock
        self._lock = threading.Lock()
        self._last_check: float | None = None
        self._last_status = False

    @classmethod
    def from_env(cls) -> "LlmClient":
        """
        Construit le client à partir des variables LLM_BASE_URL, LLM_MODEL, LLM_API_KEY et
        LLM_TIMEOUT. Sans configuration, il vise Ollama en local.
        """
        raw_timeout = os.getenv("LLM_TIMEOUT") or str(DEFAULT_TIMEOUT)
        try:
            timeout = float(raw_timeout)
        except ValueError as exc:
            raise ValueError(
                f"LLM_TIMEOUT doit être un nombre de secondes : {raw_timeout!r}"
            ) from exc
        return cls(
            base_url=os.getenv("LLM_BASE_URL") or DEFAULT_BASE_URL,
            model=os.getenv("LLM_MODEL") or DEFAULT_MODEL,
            api_key=os.getenv("LLM_API_KEY") or None,
            timeout=timeout,
        )

    @property
    def base_url(self) -> str:
        """Racine de l'API interrogée."""
        return self._base_url

    @property
    def model(self) -> str:
        """Identifiant du modèle utilisé."""
        return self._model

    @property
    def timeout(self) -> float:
        """Délai maximal d'attente en secondes."""
        return self._timeout

    def list_models(self) -> list[str]:
        """Interroge le serveur pour récupérer la liste des modèles servis."""
        urls = [self._url("/models")]
        if self._session is requests and "://localhost:" in self._base_url:
            urls.append(self._url("/models").replace("://localhost:", "://127.0.0.1:"))

        for url in urls:
            try:
                response = self._session.get(
                    url,
                    headers=self._headers(),
                    timeout=min(self._timeout, 5.0),
                )
                if response.status_code == 200:
                    models = _served_models(response)
                    if models is not None:
                        return models
            except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
                logger.debug("Impossible de lister les modèles sur %s : %s", url, exc)
        return []

    def __repr__(self) -> str:
        """Return a safe representation of the client without exposing the API key."""
        # La clé d'API n'apparaît jamais, même dans une trace de débogage.
        return f"LlmClient(base_url={self._base_url!r}, model={self._model!r}, timeout={self._timeout:g})"

    def complete(self, system: str, user: str, json_schema: dict[str, Any] | None = None) -> str:
        """
        Envoie le prompt système et le message utilisateur, et renvoie le texte de la réponse.

        Args:
            system: Instructions qui cadrent le rôle du modèle.
            user: Message contenant le document à analyser.
            json_schema: Schéma JSON imposé à la réponse. Le serveur contraint alors la
                génération elle-même, ce qui écarte d'emblée une sortie hors format.

        Returns:
            Le texte produit par le modèle.

        Raises:
            LlmUnavailableError: service injoignable, trop lent, surchargé ou accès refusé.
            LlmResponseError: réponse vide, tronquée ou au format inattendu.
        """
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            # Température nulle : à document égal, réponse aussi stable que possible.
            "temperature": 0,
            "max_tokens": 8192,
            "options": {"num_ctx": 8192, "num_predict": 8192},
            "stream": False,
        }
        if self._reasoning_effort is not None:
            payload["reasoning_effort"] = self._reasoning_effort
        if json_schema is not None:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "pii_extraction", "strict": True, "schema": json_schema},
            }
        try:
            response = self._post_with_retries(payload)
        except LlmResponseError as exc:
            # Repli si le serveur d'inférence rejette reasoning_effort ou json_schema strict (HTTP 400, INJ-4)
            if json_schema is not None and "HTTP 400" in str(exc):
                payload_fallback = {k: v for k, v in payload.items() if k != "reasoning_effort"}
                payload_fallback["response_format"] = {"type": "json_object"}
                response = self._post_with_retries(payload_fallback)
            else:
                raise
        return self._extract_content(response)

    def is_available(self) -> bool:
        """
        Indique si le service répond et sert le modèle configuré.

        Le résultat est réutilisé pendant availability_ttl secondes, pour ne pas interroger le
        serveur avant chaque document. Ne lève jamais d'exception.
        """
        with self._lock:
            if (
                self._last_check is not None
                and self._clock() - self._last_check < self._availability_ttl
            ):
                return self._last_status
        status = self._probe()
        with self._lock:
            self._last_check = self._clock()
            self._last_status = status
        return status

    def _probe(self) -> bool:
        """Interroge la liste des modèles servis, avec un délai court."""
        urls = [self._url("/models")]
        if self._session is requests and "://localhost:" in self._base_url:
            urls.append(self._url("/models").replace("://localhost:", "://127.0.0.1:"))

        for url in urls:
            try:
                response = self._session.get(
                    url,
                    headers=self._headers(),
                    timeout=min(self._timeout, 5.0),
                )
            except requests.RequestException as exc:
                logger.warning("Modèle de langage injoignable (%s)", type(exc).__name__)
                continue
            if response.status_code != 200:
                logger.warning("Modèle de langage indisponible (HTTP %d)", response.status_code)
                return False
            served = _served_models(response)
            if served is not None and not _model_is_served(self._model, served):
                logger.warning("Le modèle %r n'est pas servi par %s", self._model, self._base_url)
                return False
            return True
        return False

    def _post_with_retries(self, payload: dict[str, Any]) -> Any:
        """Send a chat completion POST request with exponential backoff on transient errors."""
        url = self._url("/chat/completions")
        error: LlmError = LlmUnavailableError("Aucune tentative effectuée")
        for attempt in range(self._max_retries + 1):
            try:
                response = self._session.post(
                    url, json=payload, headers=self._headers(), timeout=self._timeout
                )
            except requests.ConnectionError as exc:
                # Comprend l'échec d'établissement de connexion : un incident réseau passager.
                error = LlmUnavailableError(f"Service injoignable ({type(exc).__name__})")
            except requests.Timeout as exc:
                # Le modèle a été trop lent : il ne le sera pas moins à la tentative suivante.
                raise LlmUnavailableError(
                    f"Délai maximal de {self._timeout:g} s dépassé (le document est probablement trop volumineux ou complexe pour ce modèle local)"
                ) from exc
            except requests.RequestException as exc:
                raise LlmUnavailableError(f"Requête impossible ({type(exc).__name__})") from exc
            else:
                if response.status_code < 400:
                    return response
                error = _http_error(response.status_code)
                if response.status_code not in RETRYABLE_STATUS:
                    raise error
            if attempt < self._max_retries:
                self._sleep(self._backoff * 2**attempt)
        raise error

    @staticmethod
    def _extract_content(response: Any) -> str:
        """Extract and validate the assistant message content from the HTTP JSON response."""
        try:
            choice = response.json()["choices"][0]
            content = choice["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LlmResponseError("Réponse au format inattendu") from exc
        if choice.get("finish_reason") == "length":
            raise LlmResponseError(
                "Réponse tronquée : le document est probablement trop volumineux pour ce modèle local (limite de contexte de 8k tokens atteinte)"
            )
        if not isinstance(content, str) or not content.strip():
            raise LlmResponseError("Réponse vide")
        return content

    def _url(self, path: str) -> str:
        """Build the full endpoint URL from the configured base URL."""
        return f"{self._base_url}{path}"

    def _headers(self) -> dict[str, str]:
        """Build HTTP request headers, including Bearer authorization when configured."""
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers


def normalize_base_url(base_url: str) -> str:
    """Normalise l'adresse de base du LLM (ajoute /v1 pour Ollama si absent)."""
    url = base_url.rstrip("/")
    if not url:
        return url
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if (host in {"localhost", "127.0.0.1", "ollama"} or parsed.port == 11434) and not (
        url.endswith("/v1") or url.endswith("/api")
    ):
        return f"{url}/v1"
    return url


def _check_sovereignty(base_url: str) -> None:
    """Refuse une adresse mal formée ou désignant un fournisseur commercial."""
    parsed = urlparse(base_url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or not host:
        raise ValueError(f"Adresse du modèle de langage invalide : {base_url!r}")
    if any(host == banned or host.endswith(f".{banned}") for banned in COMMERCIAL_HOSTS):
        raise ValueError(
            f"{host} est une API commerciale : seuls Ollama et l'API SSPCloud sont autorisés"
        )


def _http_error(status: int) -> LlmError:
    """Traduit un code HTTP d'échec en erreur, sans jamais reprendre le corps de la réponse."""
    if status in {401, 403}:
        return LlmUnavailableError(f"Accès refusé (HTTP {status}) : vérifier LLM_API_KEY")
    if status == 404:
        return LlmUnavailableError("Ressource introuvable (HTTP 404) : vérifier LLM_BASE_URL")
    if status in RETRYABLE_STATUS or status >= 500:
        return LlmUnavailableError(f"Service indisponible (HTTP {status})")
    return LlmResponseError(f"Requête rejetée par le service (HTTP {status})")


def _served_models(response: Any) -> list[str] | None:
    """Identifiants des modèles listés par le serveur, ou None si la liste est illisible."""
    try:
        return [str(model["id"]) for model in response.json()["data"]]
    except (ValueError, KeyError, TypeError):
        return None


def _model_is_served(model: str, served: list[str]) -> bool:
    """Ollama sert « gemma4 » sous le nom « gemma4:latest » : les deux désignent le même modèle."""

    def canonical(name: str) -> str:
        """Normalize an Ollama model name by appending ':latest' when untagged."""
        return name if ":" in name else f"{name}:latest"

    return canonical(model) in {canonical(name) for name in served}
