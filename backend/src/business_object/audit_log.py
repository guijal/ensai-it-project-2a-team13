import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import PurePosixPath


def safe_filename_extension(filename: str | None) -> str:
    """Extract only a short extension, never a potentially identifying basename."""
    value = str(filename or "").replace("\\", "/")
    if re.fullmatch(r"\.[a-zA-Z0-9]{1,10}", value):
        return value.lower()
    suffix = PurePosixPath(value).suffix
    return suffix.lower() if re.fullmatch(r"\.[a-zA-Z0-9]{1,10}", suffix) else ""


@dataclass
class AuditLog:
    """Métadonnées d'une opération de caviardage, sans texte brut ni PII."""

    doc_hash: str
    statut: str = "Succes"
    nb_pii: int = 0
    types_pii: str = ""
    detecteurs: str = ""
    strategie: str = "masking"
    methode_detection: str = "hybrid"
    mode_degrade: bool = False
    latence_ms: int = 0
    nom_fichier: str = "document.txt"
    verdict_juge: str | None = None
    id_utilisateur: int | None = None
    email_utilisateur: str = ""
    organisation: str = ""
    id_audit: int | None = None
    date_traitement: datetime | None = None

    def __post_init__(self) -> None:
        """Keep only a safe file extension; filenames can contain personal data."""
        self.nom_fichier = safe_filename_extension(self.nom_fichier)
