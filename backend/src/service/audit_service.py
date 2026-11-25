import logging
from typing import Any

from src.business_object.audit_log import AuditLog
from src.dao.audit_log_dao import AuditLogDao
from utils.log_utils import log

logger = logging.getLogger(__name__)


class AuditService:
    """Service d'enregistrement et de consultation des métadonnées d'audit."""

    def __init__(self, audit_log_dao: AuditLogDao | None = None) -> None:
        """Initialize the audit service with an optional DAO override."""
        self.dao = audit_log_dao if audit_log_dao is not None else AuditLogDao()

    def record(
        self,
        doc_hash: str,
        statut: str = "Succes",
        nb_pii: int = 0,
        types_pii: str = "",
        detecteurs: str = "",
        strategie: str = "masking",
        methode_detection: str = "hybrid",
        mode_degrade: bool = False,
        latence_ms: int = 0,
        nom_fichier: str = "document.txt",
        id_utilisateur: int | None = None,
        email_utilisateur: str = "",
        organisation: str = "",
        verdict_juge: str | None = None,
    ) -> AuditLog:
        """Enregistre une ligne d'audit pour une opération de caviardage."""
        try:
            entry = AuditLog(
                doc_hash=doc_hash,
                statut=statut,
                nb_pii=nb_pii,
                types_pii=types_pii,
                detecteurs=detecteurs,
                strategie=strategie,
                methode_detection=methode_detection,
                mode_degrade=mode_degrade,
                latence_ms=latence_ms,
                nom_fichier=nom_fichier,
                id_utilisateur=id_utilisateur,
                email_utilisateur=email_utilisateur,
                organisation=organisation,
                verdict_juge=verdict_juge,
            )
            return self.dao.insert(entry)
        except Exception:
            logger.exception("Échec de l'enregistrement de l'audit_log")
            raise

    @log
    def get_logs(self, limit: int = 200) -> list[dict[str, Any]]:
        """Return raw audit rows; API serialization belongs to the controller."""
        try:
            return self.dao.list_all(limit=limit)
        except Exception:
            logger.exception("Échec de la récupération des logs d'audit")
            raise
