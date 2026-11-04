import base64
import hashlib
import logging
import os

from cryptography.fernet import Fernet

logger = logging.getLogger(__name__)


def _get_fernet_key() -> bytes:
    """Récupère ou dérive une clé Fernet de 32 octets encodée en base64 url-safe."""
    raw_key = os.environ.get("DB_ENCRYPTION_KEY") or os.environ.get("SECRET_KEY")
    if not raw_key:
        raw_key = "anonymia_sovereign_dev_key_change_in_prod"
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
    except Exception as exc:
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
    except Exception as exc:
        logger.warning("Échec du déchiffrement du secret (clé invalide ou texte corrompu) : %s", exc)
        return None


def mask_secret(secret: str | None) -> str | None:
    """Masque un secret pour un affichage sécurisé (ex: 'sk-...e4f9').

    Args:
        secret: Le secret en clair.

    Returns:
        Une représentation masquée du secret, ou None si non défini.
    """
    if not secret:
        return None
    s = secret.strip()
    if len(s) <= 8:
        return "********"
    return f"{s[:3]}...{s[-4:]}"
