from dataclasses import dataclass
from datetime import datetime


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
    id_utilisateur: int | None = None
    email_utilisateur: str = ""
    organisation: str = ""
    id_audit: int | None = None
    date_traitement: datetime | None = None
