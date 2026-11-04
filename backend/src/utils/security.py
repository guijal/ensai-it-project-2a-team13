import hashlib
import hmac
import secrets

_PBKDF2_ITERATIONS = 600_000


def hash_password(password: str, salt: str | None = None) -> str:
    """Return a versioned PBKDF2-HMAC-SHA256 hash with a per-password salt."""
    salt_bytes = bytes.fromhex(salt) if salt is not None else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt_bytes, _PBKDF2_ITERATIONS
    ).hex()
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt_bytes.hex()}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify PBKDF2 hashes and support legacy SHA-256 hashes for migration."""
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

    # Legacy hashes were unsalted SHA-256. They are verified only against the
    # submitted plaintext, then upgraded immediately after successful login.
    if len(stored_hash) == 64 and all(c in "0123456789abcdefABCDEF" for c in stored_hash):
        legacy = hashlib.sha256(password.encode("utf-8")).hexdigest()
        return hmac.compare_digest(legacy, stored_hash.lower())
    return False


def is_legacy_password_hash(stored_hash: str) -> bool:
    return len(stored_hash) == 64 and all(c in "0123456789abcdefABCDEF" for c in stored_hash)
