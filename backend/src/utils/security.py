import hashlib
import hmac
import logging
import os
import secrets

logger = logging.getLogger(__name__)

_PBKDF2_ITERATIONS = 600_000

# Migration sunset: Legacy unsalted SHA-256 hashes are deprecated and disabled by default.
# Can be enabled explicitly for temporary maintenance via ALLOW_LEGACY_PASSWORDS=true (ER3-6).
ALLOW_LEGACY_PASSWORDS = os.getenv("ALLOW_LEGACY_PASSWORDS", "false").lower() in {
    "true",
    "1",
    "yes",
}


def hash_password(password: str, salt: str | None = None) -> str:
    """Return a versioned PBKDF2-HMAC-SHA256 hash with a per-password salt."""
    salt_bytes = bytes.fromhex(salt) if salt is not None else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt_bytes, _PBKDF2_ITERATIONS
    ).hex()
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt_bytes.hex()}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify PBKDF2 hashes and reject legacy SHA-256 hashes by default (ER3-6)."""
    if stored_hash.startswith("pbkdf2_sha256$"):
        try:
            algorithm, iterations_raw, salt, expected = stored_hash.split("$", 3)
            if algorithm != "pbkdf2_sha256":
                return False
            iterations = int(iterations_raw)
            if not 100_000 <= iterations <= 2_000_000:
                return False
            actual = hashlib.pbkdf2_hmac(
                "sha256", password.encode("utf-8"), bytes.fromhex(salt), iterations
            ).hex()
            return hmac.compare_digest(actual, expected)
        except (ValueError, TypeError):
            return False

    # Legacy hashes were unsalted SHA-256.
    # ER3-6: End of migration. Unsalted SHA-256 hashes are strictly rejected by default.
    if len(stored_hash) == 64 and all(c in "0123456789abcdefABCDEF" for c in stored_hash):
        if not ALLOW_LEGACY_PASSWORDS:
            logger.warning(
                "Tentative de connexion avec un hachage SHA-256 legacy non salé rejetée (période de migration terminée)."
            )
            return False
        legacy = hashlib.sha256(password.encode("utf-8")).hexdigest()
        return hmac.compare_digest(legacy, stored_hash.lower())
    return False


def is_legacy_password_hash(stored_hash: str) -> bool:
    """Return True if stored_hash is a legacy 64-char hex SHA-256 digest."""
    return len(stored_hash) == 64 and all(c in "0123456789abcdefABCDEF" for c in stored_hash)


def validate_password_complexity(password: str, prefix: str = "Le mot de passe") -> str:
    """Validate minimum length (8 chars) and presence of both a letter and a digit."""
    import re

    if len(password) < 8:
        raise ValueError(f"{prefix} doit comporter au moins 8 caractères.")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"[0-9]", password):
        raise ValueError(f"{prefix} doit contenir au moins une lettre et un chiffre.")
    return password
