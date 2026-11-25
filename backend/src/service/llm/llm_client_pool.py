import logging
import sqlite3
import threading
import time
from collections import OrderedDict

import psycopg2
import requests

from src.dao.user_llm_config_dao import UserLlmConfigDao
from src.service.llm.llm_client import LlmClient
from src.service.llm.llm_detector import LlmDetector

logger = logging.getLogger(__name__)


class UserLlmPool:
    """Gestionnaire de pool d'instances LlmDetector par utilisateur.

    Fournit :
    - Mise en cache avec politique d'éviction LRU (Least Recently Used) bornée.
    - Expiration après un délai d'inactivité (TTL).
    - Fermeture propre des sessions HTTP (requests.Session) lors de l'éviction.
    - Invalidation à chaud lors des modifications de configuration.
    """

    def __init__(
        self,
        default_detector: LlmDetector | None = None,
        max_size: int = 50,
        ttl_seconds: float = 1800.0,
        dao: UserLlmConfigDao | None = None,
    ) -> None:
        """Initialize the LRU/TTL detector pool with a fallback default detector."""
        self.default_detector = default_detector if default_detector is not None else LlmDetector()
        self.max_size = max_size
        self.ttl_seconds = ttl_seconds
        self.dao = dao if dao is not None else UserLlmConfigDao()
        self._pool: OrderedDict[int, tuple[LlmDetector, float]] = OrderedDict()
        self._lock = threading.Lock()

    def get_detector(self, user_id: int | None) -> LlmDetector:
        """Récupère le détecteur LLM propre à l'utilisateur, ou le détecteur par défaut.

        Args:
            user_id: Identifiant numérique de l'utilisateur, ou None pour le fallback global.

        Returns:
            Une instance LlmDetector configurée pour cet utilisateur.
        """
        if user_id is None:
            return self.default_detector

        now = time.monotonic()
        with self._lock:
            if user_id in self._pool:
                detector, last_access = self._pool[user_id]
                if now - last_access < self.ttl_seconds:
                    # Déplacer en fin (LRU hit)
                    self._pool.move_to_end(user_id)
                    self._pool[user_id] = (detector, now)
                    return detector
                # Expiré : éviction
                self._evict_entry(user_id)

        # Non trouvé en cache : consultation de la BDD
        try:
            config = self.dao.get_by_user_id(user_id)
        except (sqlite3.Error, psycopg2.Error, OSError, RuntimeError, ValueError, TypeError) as exc:
            logger.warning(
                "Impossible de charger la configuration LLM pour user %s : %s. Utilisation du fallback global.",
                user_id,
                exc,
            )
            config = None

        if config is None:
            return self.default_detector

        # Création d'une nouvelle instance dédiée avec session propre
        session = requests.Session()
        client = LlmClient(
            base_url=config.base_url,
            model=config.model,
            timeout=config.timeout,
            api_key=config.api_key,
            session=session,
        )
        detector = LlmDetector(client=client)

        with self._lock:
            # Éviction si la taille maximale est atteinte
            while len(self._pool) >= self.max_size:
                oldest_user, _ = next(iter(self._pool.items()))
                self._evict_entry(oldest_user)

            self._pool[user_id] = (detector, now)

        return detector

    def invalidate(self, user_id: int) -> None:
        """Invalide et libère immédiatement les ressources du détecteur d'un utilisateur.

        Args:
            user_id: Identifiant de l'utilisateur.
        """
        with self._lock:
            self._evict_entry(user_id)

    def clear(self) -> None:
        """Vide l'intégralité du pool et ferme toutes les sessions actives."""
        with self._lock:
            for uid in list(self._pool.keys()):
                self._evict_entry(uid)

    def _evict_entry(self, user_id: int) -> None:
        """Évince une entrée et ferme proprement sa session HTTP (doit être appelé sous lock)."""
        entry = self._pool.pop(user_id, None)
        if entry is not None:
            detector, _ = entry
            try:
                session = getattr(detector.client, "_session", None)
                if session is not None and hasattr(session, "close"):
                    session.close()
            except (OSError, RuntimeError, AttributeError) as exc:
                logger.debug(
                    "Erreur lors de la fermeture de la session HTTP pour user %s : %s", user_id, exc
                )
