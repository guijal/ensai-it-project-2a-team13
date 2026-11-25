import base64
import hashlib
import logging
import os

from cryptography.fernet import Fernet, InvalidToken

logger = logging.getLogger(__name__)


def _get_fernet_key() -> bytes:
    """Récupère ou dérive une clé Fernet de 32 octets encodée en base64 url-safe.

    Raises:
        RuntimeError: En environnement de production si DB_ENCRYPTION_KEY n'est pas définie (ER2-2).
    """
    raw_key = os.environ.get("DB_ENCRYPTION_KEY") or os.environ.get("SECRET_KEY")
    if not raw_key:
        env_mode = os.environ.get("ENV", os.environ.get("ENVIRONMENT", "development")).lower()
        if env_mode in ("production", "prod"):
            raise RuntimeError(
                "Variable DB_ENCRYPTION_KEY obligatoire en environnement de production "
                "pour assurer le chiffrement des secrets au repos (ER2-2)."
            )
        logger.warning(
            "DB_ENCRYPTION_KEY absente : utilisation d'une clé de dérivation locale de développement. "
            "Ne jamais déployer en production sans DB_ENCRYPTION_KEY."
        )
        raw_key = "anonymia_dev_ephemeral_key"
    key_32bytes = hashlib.sha256(raw_key.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(key_32bytes)


def encrypt_secret(plain_text: str | None) -> str | None:
    """Chiffre un secret (ex: clé API) au repos avec Fernet.

    Args:
        plain_text: La chaîne en clair à chiffrer.

    Returns:
        Le texte chiffré encodé en chaîne, ou None si l'entrée est vide.
    """
    if not plain_text or not plain_text.strip():
        return None
    try:
        f = Fernet(_get_fernet_key())
        return f.encrypt(plain_text.strip().encode("utf-8")).decode("utf-8")
    except (InvalidToken, ValueError, TypeError) as exc:
        logger.error("Erreur lors du chiffrement du secret : %s", exc)
        raise


def decrypt_secret(cipher_text: str | None) -> str | None:
    """Déchiffre un secret chiffré avec Fernet.

    Args:
        cipher_text: Le texte chiffré.

    Returns:
        La chaîne en clair déchiffrée, ou None si l'entrée est vide.
    """
    if not cipher_text or not cipher_text.strip():
        return None
    try:
        f = Fernet(_get_fernet_key())
        return f.decrypt(cipher_text.strip().encode("utf-8")).decode("utf-8")
    except (InvalidToken, ValueError, TypeError) as exc:
        logger.warning(
            "Échec du déchiffrement du secret (clé invalide ou texte corrompu) : %s", exc
        )
        return None


def mask_secret(secret: str | None) -> str | None:
    """Masque un secret pour un affichage sécurisé minimal (ER2-5).

    Ne révèle que les 4 derniers caractères pour vérification sans dévoiler le préfixe ni la structure.
    """
    if not secret:
        return None
    s = secret.strip()
    if len(s) <= 8:
        return "********"
    return f"...{s[-4:]}"
