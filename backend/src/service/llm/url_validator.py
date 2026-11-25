import ipaddress
import logging
import os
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

# Domaines souverains institutionnels autorisés pour les utilisateurs standards (ER1-3)
SOVEREIGN_DOMAIN_SUFFIXES = (
    ".sspcloud.fr",
    ".insee.fr",
    ".ensai.fr",
)


def _is_commercial_host(host: str) -> bool:
    """Return True if host matches a known non-sovereign commercial LLM provider."""
    from src.service.llm.llm_client import COMMERCIAL_HOSTS

    return any(host == c or host.endswith("." + c) for c in COMMERCIAL_HOSTS)


def _is_sovereign_whitelisted(host: str, is_loopback: bool) -> bool:
    """Return True if host is loopback, institutional sovereign domain, or explicitly allowed."""
    if is_loopback:
        return True
    if any(
        host.endswith(suffix) or host == suffix.lstrip(".") for suffix in SOVEREIGN_DOMAIN_SUFFIXES
    ):
        return True
    extra = os.environ.get("LLM_ALLOWED_HOSTS", "")
    if extra:
        allowed = {h.strip().lower() for h in extra.split(",") if h.strip()}
        if host in allowed:
            return True
    return False


def validate_llm_url(base_url: str, is_admin: bool = False) -> None:
    """Valide qu'une URL LLM est sécurisée et respecte les contraintes de souveraineté et anti-SSRF.

    Args:
        base_url: L'URL racine du serveur LLM (ex: http://localhost:11434/v1).
        is_admin: True si la configuration est soumise par un administrateur.

    Raises:
        ValueError: Si l'URL est invalide, dangereuse, commerciale ou non souveraine.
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

    # 2. Rejet des fournisseurs commerciaux non souverains
    if _is_commercial_host(host):
        raise ValueError(
            f"L'hôte {host} correspond à un fournisseur commercial tiers non souverain. "
            "Seuls les serveurs d'inférence souverains auto-hébergés sont acceptés."
        )

    # 3. Protection contre les IP privées / loopback
    is_loopback = host in {"localhost", "127.0.0.1", "::1"}

    try:
        ip = ipaddress.ip_address(host)
        if ip.is_loopback:
            is_loopback = True
        elif ip.is_private and not ip.is_loopback:
            # Rejeter les adresses de réseau local (10.x, 192.168.x, 172.16.x) sauf si explicitement autorisé
            logger.warning("Tentative d'accès à une IP privée LAN : %s", host)
            raise ValueError(
                f"L'accès direct à l'adresse réseau privée {host} est restreint pour des raisons de sécurité."
            )
    except ValueError as val_err:
        if "L'accès direct à l'adresse réseau privée" in str(val_err):
            raise
        # Ce n'est pas une adresse IP littérale (nom de domaine)

    # 3b. Résolution DNS anti-SSRF (DNS rebinding vers IP privée ou métadonnées) (ER2-3)
    if not is_loopback:
        import socket

        try:
            resolved_addrs = socket.getaddrinfo(host, None)
            for addr_info in resolved_addrs:
                ip_str = addr_info[4][0]
                resolved_ip = ipaddress.ip_address(ip_str)
                if resolved_ip.is_loopback:
                    raise ValueError(
                        f"L'hôte {host} résout vers une adresse locale privée ({ip_str}) non autorisée."
                    )
                if resolved_ip.is_private or resolved_ip.is_link_local or resolved_ip.is_reserved:
                    raise ValueError(
                        f"L'hôte {host} résout vers une adresse réseau privée LAN ({ip_str}) non autorisée."
                    )
                if ip_str in CLOUD_METADATA_HOSTS:
                    raise ValueError(
                        f"L'hôte {host} résout vers une adresse de métadonnées cloud ({ip_str})."
                    )
        except socket.gaierror:
            pass

    # Si c'est du loopback (Ollama local), vérifier le port pour éviter le scan de ports (ex: Postgres 5432)
    if is_loopback:
        port = parsed.port or 80
        if port not in ALLOWED_LOCAL_PORTS:
            raise ValueError(
                f"Port local non autorisé ({port}) : seuls les ports d'inférence standard "
                f"({', '.join(str(p) for p in sorted(ALLOWED_LOCAL_PORTS))}) sont acceptés."
            )

    # 4. Liste blanche de souveraineté : les non-administrateurs ne peuvent router que vers des hôtes approuvés
    if not is_admin and not _is_sovereign_whitelisted(host, is_loopback):
        raise ValueError(
            f"Hôte non souverain ({host}) : les utilisateurs standard ne peuvent cibler que les "
            "serveurs souverains approuvés (Ollama local, *.sspcloud.fr, *.insee.fr, *.ensai.fr). "
            "La configuration d'une destination tierce requiert un compte administrateur."
        )
