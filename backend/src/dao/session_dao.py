"""Persistence for revocable user sessions."""

import hashlib
import logging
import uuid
from datetime import UTC, datetime, timedelta

from src.dao.db_connection import DBConnection

logger = logging.getLogger(__name__)


class SessionDao:
    """Create and validate opaque session tokens against SESSION_UTILISATEUR."""

    _schema_initialized: bool = False

    def __init__(self) -> None:
        """Initialize the session table schema once if needed."""
        # Initialise le schéma DDL une seule fois au premier démarrage (GEN-4)
        if not SessionDao._schema_initialized:
            try:
                with DBConnection().connection as connection:
                    with connection.cursor() as cursor:
                        if not DBConnection().is_sqlite:
                            cursor.execute(
                                "ALTER TABLE utilisateur ALTER COLUMN mdp_hash TYPE VARCHAR(255)"
                            )
                        cursor.execute(
                            """CREATE TABLE IF NOT EXISTS session_utilisateur (
                                session_id VARCHAR(36) PRIMARY KEY,
                                user_id INTEGER NOT NULL REFERENCES utilisateur(id_utilisateur),
                                token_hash VARCHAR(64) NOT NULL UNIQUE,
                                ip_addresse TEXT NOT NULL DEFAULT '',
                                user_agent TEXT NOT NULL DEFAULT '',
                                expire_a TIMESTAMP NOT NULL,
                                fait_le TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                actif BOOLEAN NOT NULL DEFAULT TRUE
                            )"""
                        )
                SessionDao._schema_initialized = True
            except Exception as exc:
                logger.debug("Initialisation du schéma de session utilisateur ignorée : %s", exc)

    @staticmethod
    def _hash(token: str) -> str:
        """Return the SHA-256 hex digest of an opaque session token."""
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def create(self, user_id: int, token: str, ip_address: str = "", user_agent: str = "") -> None:
        """Persist a new active session token hash for a user."""
        expires_at = (datetime.now(UTC).replace(tzinfo=None) + timedelta(hours=8)).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        with DBConnection().connection as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """INSERT INTO session_utilisateur
                       (session_id, user_id, token_hash, ip_addresse, user_agent, expire_a, actif)
                       VALUES (%(session_id)s, %(user_id)s, %(token_hash)s, %(ip)s, %(ua)s, %(expires)s, TRUE)""",
                    {
                        "session_id": str(uuid.uuid4()),
                        "user_id": user_id,
                        "token_hash": self._hash(token),
                        "ip": ip_address,
                        "ua": user_agent,
                        "expires": expires_at,
                    },
                )

    def get_active_user_id(self, token: str) -> int | None:
        """Return the active user ID associated with a valid unexpired token."""
        with DBConnection().connection as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """SELECT s.user_id FROM session_utilisateur s
                       JOIN utilisateur u ON u.id_utilisateur = s.user_id
                       WHERE s.token_hash = %(token_hash)s AND s.actif = TRUE
                         AND s.expire_a > CURRENT_TIMESTAMP AND u.actif = TRUE""",
                    {"token_hash": self._hash(token)},
                )
                row = cursor.fetchone()
        return int(row["user_id"]) if row else None

    def revoke_session(self, token: str) -> None:
        """Revoke a single session token."""
        with DBConnection().connection as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "UPDATE session_utilisateur SET actif = FALSE WHERE token_hash = %(token_hash)s",
                    {"token_hash": self._hash(token)},
                )

    def is_token_revoked_or_expired(self, token: str) -> bool:
        """Returns True if the token exists in database but is either revoked or expired."""
        with DBConnection().connection as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """SELECT actif, expire_a <= CURRENT_TIMESTAMP AS expired
                       FROM session_utilisateur
                       WHERE token_hash = %(token_hash)s""",
                    {"token_hash": self._hash(token)},
                )
                row = cursor.fetchone()
                if row:
                    return (not bool(row["actif"])) or bool(row["expired"])
        return False

    def revoke_user_sessions(self, user_id: int) -> None:
        """Revoke all active sessions belonging to a given user."""
        with DBConnection().connection as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "UPDATE session_utilisateur SET actif = FALSE WHERE user_id = %(user_id)s",
                    {"user_id": user_id},
                )
