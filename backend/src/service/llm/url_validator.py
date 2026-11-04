import ipaddress
import logging
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

# Domaines ou IP de métadonnées de cloud interdits (SSRF)
CLOUD_METADATA_HOSTS = {
    "169.254.169.254",
    "metadata.google.internal",
    "metadata",
    "instance-data",
}

# Ports locaux autorisés pour un serveur d'inférence LLM local
ALLOWED_LOCAL_PORTS = {11434, 8000, 8080, 5000}


def validate_llm_url(base_url: str) -> None:
    """Valide qu'une URL LLM est sécurisée et respecte les contraintes de souveraineté et anti-SSRF.

    Raises:
        ValueError: Si l'URL est invalide, dangereuse ou non autorisée.
    """
    if not base_url or not base_url.strip():
        raise ValueError("L'URL du modèle de langage ne peut pas être vide.")

    parsed = urlparse(base_url.strip())
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").lower()

    if scheme not in {"http", "https"}:
        raise ValueError(f"Protocole non supporté ({scheme}) : seuls HTTP et HTTPS sont autorisés.")

    if not host:
        raise ValueError(f"URL de modèle invalide : hôte manquant dans {base_url!r}")

    # 1. Protection contre les métadonnées cloud
    if host in CLOUD_METADATA_HOSTS:
        raise ValueError(f"Accès interdit à l'adresse de métadonnées ({host}).")

    # 2. Protection contre les IP privées / loopback
    is_loopback = host in {"localhost", "127.0.0.1", "::1"}

    try:
        ip = ipaddress.ip_address(host)
        if ip.is_loopback:
            is_loopback = True
        elif ip.is_private and not ip.is_loopback:
            # Rejeter les adresses de réseau local (10.x, 192.168.x, 172.16.x) sauf si explicitement autorisé
            logger.warning("Tentative d'accès à une IP privée LAN : %s", host)
            raise ValueError(f"L'accès direct à l'adresse réseau privée {host} est restreint pour des raisons de sécurité.")
    except ValueError as val_err:
        if "L'accès direct à l'adresse réseau privée" in str(val_err):
            raise
        # Ce n'est pas une adresse IP littérale (c'est un nom d'hôte de domaine), normal.
        pass

    # Si c'est du loopback (Ollama local), vérifier le port pour éviter le scan de ports (ex: Postgres 5432)
    if is_loopback:
        port = parsed.port or 80
        if port not in ALLOWED_LOCAL_PORTS:
            raise ValueError(
                f"Port local non autorisé ({port}) : seuls les ports d'inférence standard "
                f"({', '.join(str(p) for p in sorted(ALLOWED_LOCAL_PORTS))}) sont acceptés."
            )
