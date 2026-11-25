import logging

from src.business_object.audit_log import AuditLog, safe_filename_extension
from src.dao.db_connection import DBConnection
from utils.log_utils import log

logger = logging.getLogger(__name__)


class AuditLogDao:
    """Data Access Object for the ``audit_log`` table."""

    def __init__(self) -> None:
        """Initialize the DAO and ensure optional schema columns exist."""
        self._ensure_columns()

    def _ensure_columns(self) -> None:
        """Ensure the optional ``verdict_juge`` (FO3) column exists without noisy errors."""
        try:
            with DBConnection().connection as connection:
                with connection.cursor() as cursor:
                    try:
                        cursor.execute("SELECT * FROM audit_log LIMIT 0")
                        # Adapter SQLite / psycopg cursor description
                        cur_desc = getattr(cursor, "description", None) or getattr(
                            getattr(cursor, "_cur", None), "description", None
                        )
                        col_names = [d[0] for d in cur_desc] if cur_desc else []
                        if "verdict_juge" not in col_names:
                            cursor.execute(
                                "ALTER TABLE audit_log ADD COLUMN verdict_juge VARCHAR(100)"
                            )
                    except Exception as exc:
                        logger.debug("Optional column verdict_juge check skipped: %s", exc)
        except Exception as exc:
            logger.debug("Database unavailable during _ensure_columns check: %s", exc)

    def insert(self, entry: AuditLog) -> AuditLog:
        """Insère une entrée d'audit en base de données.

        Args:
            entry: Objet AuditLog à insérer.

        Returns:
            L'entrée créée avec son identifiant et horodatage générés.
        """
        entry.nom_fichier = safe_filename_extension(entry.nom_fichier)
        try:
            with DBConnection().connection as connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        INSERT INTO audit_log
                            (id_utilisateur, email_utilisateur, organisation,
                             doc_hash, nom_fichier, statut, nb_pii, types_pii,
                             detecteurs, strategie, methode_detection,
                             mode_degrade, latence_ms, verdict_juge)
                        VALUES
                            (%(id_utilisateur)s, %(email_utilisateur)s,
                             %(organisation)s, %(doc_hash)s, %(nom_fichier)s,
                             %(statut)s, %(nb_pii)s, %(types_pii)s,
                             %(detecteurs)s, %(strategie)s,
                             %(methode_detection)s, %(mode_degrade)s,
                             %(latence_ms)s, %(verdict_juge)s)
                        RETURNING id_audit, date_traitement
                        """,
                        {
                            "id_utilisateur": entry.id_utilisateur,
                            "email_utilisateur": entry.email_utilisateur,
                            "organisation": entry.organisation,
                            "doc_hash": entry.doc_hash,
                            "nom_fichier": entry.nom_fichier,
                            "statut": entry.statut,
                            "nb_pii": entry.nb_pii,
                            "types_pii": entry.types_pii,
                            "detecteurs": entry.detecteurs,
                            "strategie": entry.strategie,
                            "methode_detection": entry.methode_detection,
                            "mode_degrade": entry.mode_degrade,
                            "latence_ms": entry.latence_ms,
                            "verdict_juge": entry.verdict_juge,
                        },
                    )
                    row = cursor.fetchone()
                    entry.id_audit = row["id_audit"]
                    entry.date_traitement = row["date_traitement"]
        except Exception as e:
            logger.error("Erreur lors de l'insertion d'un audit_log : %s", e)
            raise

        return entry

    @log
    def list_all(self, limit: int = 200) -> list[dict]:
        """Return the latest audit rows as raw database records.

        Args:
            limit: Nombre maximal d'entrées retournées.

        Returns:
            Liste de dictionnaires avec les noms de colonnes de la base.
        """
        try:
            with DBConnection().connection as connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        SELECT id_audit, date_traitement, email_utilisateur,
                               organisation, doc_hash, nom_fichier, statut,
                               nb_pii, types_pii, detecteurs, strategie,
                               methode_detection, mode_degrade, latence_ms,
                               verdict_juge
                          FROM audit_log
                         ORDER BY date_traitement DESC, id_audit DESC
                         LIMIT %(limit)s
                        """,
                        {"limit": limit},
                    )
                    rows = cursor.fetchall()
        except Exception as e:
            logger.error("Erreur lors du listing des audit_log : %s", e)
            raise

        return [
            dict(row, nom_fichier=safe_filename_extension(row.get("nom_fichier"))) for row in rows
        ]
