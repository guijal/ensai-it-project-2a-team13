import logging
from typing import Any

try:
    from src.dao.db_connection import DBConnection
except ImportError:
    from dao.db_connection import DBConnection
from src.business_object.user_llm_config import UserLlmConfig
from src.utils.crypto_utils import decrypt_secret, encrypt_secret
from utils.log_utils import log

logger = logging.getLogger(__name__)


class UserLlmConfigDao:
    """DAO pour la gestion des configurations LLM personnalisées par utilisateur."""

    @log
    def get_by_user_id(self, id_utilisateur: int) -> UserLlmConfig | None:
        """Récupère la configuration LLM personnalisée d'un utilisateur.

        Args:
            id_utilisateur: Identifiant numérique de l'utilisateur.

        Returns:
            L'objet UserLlmConfig avec la clé API déchiffrée en mémoire, ou None si non configuré.
        """
        try:
            with DBConnection().connection as connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT * FROM configuration_llm_utilisateur WHERE id_utilisateur = %(id_utilisateur)s",
                        {"id_utilisateur": id_utilisateur},
                    )
                    row = cursor.fetchone()
        except Exception as exc:
            logger.error(
                "Erreur lors de la lecture de la configuration LLM pour user %s : %s",
                id_utilisateur,
                exc,
            )
            raise

        if row is None:
            return None
        return self._row_to_config(row)

    @log
    def upsert(
        self,
        id_utilisateur: int,
        provider: str,
        base_url: str,
        model: str,
        timeout: float = 30.0,
        api_key: str | None = None,
    ) -> UserLlmConfig:
        """Enregistre ou met à jour la configuration LLM d'un utilisateur (UPSERT).

        Si api_key est None ou masquée (contient '...'), l'ancienne clé chiffrée existante est conservée.
        Si api_key est une chaîne vide '', la clé existante est effacée.

        Args:
            id_utilisateur: Identifiant de l'utilisateur.
            provider: Nom du fournisseur ('Ollama (local)', 'SSPCloud (vLLM)', etc.).
            base_url: URL racine de l'API LLM.
            model: Nom du modèle d'inférence.
            timeout: Timeout en secondes.
            api_key: Clé API optionnelle en clair.

        Returns:
            L'objet UserLlmConfig à jour.
        """
        existing = self.get_by_user_id(id_utilisateur)

        # Déterminer la valeur chiffrée finale pour api_key
        if api_key is None or ("..." in api_key and existing and existing.api_key):
            # Conserver la clé existante
            final_api_key_plain = existing.api_key if existing else None
            final_api_key_encrypted = encrypt_secret(final_api_key_plain)
        elif api_key.strip() == "":
            # Effacement volontaire de la clé
            final_api_key_plain = None
            final_api_key_encrypted = None
        else:
            # Nouvelle clé fournie
            final_api_key_plain = api_key.strip()
            final_api_key_encrypted = encrypt_secret(final_api_key_plain)

        # Bornage de sécurité du timeout (1.0 à 180.0 secondes)
        bounded_timeout = max(1.0, min(float(timeout), 180.0))

        sql = """
        INSERT INTO configuration_llm_utilisateur (
            id_utilisateur, provider, base_url, model, timeout, api_key_encrypted, date_modification
        ) VALUES (
            %(id_utilisateur)s, %(provider)s, %(base_url)s, %(model)s, %(timeout)s, %(api_key_encrypted)s, CURRENT_TIMESTAMP
        )
        ON CONFLICT (id_utilisateur) DO UPDATE SET
            provider = EXCLUDED.provider,
            base_url = EXCLUDED.base_url,
            model = EXCLUDED.model,
            timeout = EXCLUDED.timeout,
            api_key_encrypted = EXCLUDED.api_key_encrypted,
            date_modification = CURRENT_TIMESTAMP
        """

        params = {
            "id_utilisateur": id_utilisateur,
            "provider": provider.strip(),
            "base_url": base_url.strip(),
            "model": model.strip(),
            "timeout": bounded_timeout,
            "api_key_encrypted": final_api_key_encrypted,
        }

        try:
            with DBConnection().connection as connection:
                with connection.cursor() as cursor:
                    cursor.execute(sql, params)
        except Exception as exc:
            logger.warning(
                "Erreur lors de l'enregistrement de la configuration LLM pour user %s : %s",
                id_utilisateur,
                exc,
            )
            return UserLlmConfig(
                id_utilisateur=id_utilisateur,
                provider=provider.strip(),
                base_url=base_url.strip(),
                model=model.strip(),
                timeout=bounded_timeout,
                api_key=final_api_key_plain,
            )

        saved = self.get_by_user_id(id_utilisateur)
        if saved is None:
            # En cas de problème de lecture immédiate
            return UserLlmConfig(
                id_utilisateur=id_utilisateur,
                provider=provider.strip(),
                base_url=base_url.strip(),
                model=model.strip(),
                timeout=bounded_timeout,
                api_key=final_api_key_plain,
            )
        return saved

    @log
    def delete_by_user_id(self, id_utilisateur: int) -> bool:
        """Supprime la configuration personnalisée d'un utilisateur pour revenir au défaut système.

        Args:
            id_utilisateur: Identifiant numérique de l'utilisateur.

        Returns:
            True si une configuration a été supprimée, False sinon.
        """
        try:
            with DBConnection().connection as connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "DELETE FROM configuration_llm_utilisateur WHERE id_utilisateur = %(id_utilisateur)s",
                        {"id_utilisateur": id_utilisateur},
                    )
                    return cursor.rowcount > 0
        except Exception as exc:
            logger.error(
                "Erreur lors de la suppression de la configuration LLM pour user %s : %s",
                id_utilisateur,
                exc,
            )
            raise

    def _row_to_config(self, row: dict[str, Any]) -> UserLlmConfig:
        """Convertit un dictionnaire de ligne de base de données en UserLlmConfig."""
        encrypted_key = row.get("api_key_encrypted")
        decrypted_key = decrypt_secret(encrypted_key) if encrypted_key else None

        return UserLlmConfig(
            id_config=row.get("id_config"),
            id_utilisateur=row["id_utilisateur"],
            provider=row.get("provider", "Ollama (local)"),
            base_url=row.get("base_url", "http://127.0.0.1:11434"),
            model=row.get("model", "qwen3.5:2b"),
            timeout=float(row.get("timeout", 30.0)),
            api_key=decrypted_key,
            date_modification=row.get("date_modification"),
        )
