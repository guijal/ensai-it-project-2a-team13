import logging

try:
    from src.dao.db_connection import DBConnection
except ImportError:
    from dao.db_connection import DBConnection
from src.business_object.audit_log import AuditLog
from utils.log_utils import log

logger = logging.getLogger(__name__)


class AuditLogDao:
    """Data Access Object pour la table audit_log."""

    @log
    def insert(self, entry: AuditLog) -> AuditLog:
        """Insère une entrée d'audit en base de données.

        Args:
            entry: Objet AuditLog à insérer.

        Returns:
            L'entrée créée avec son identifiant et horodatage générés.
        """
        try:
            with DBConnection().connection as connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        INSERT INTO audit_log
                            (id_utilisateur, email_utilisateur, organisation,
                             doc_hash, nom_fichier, statut, nb_pii, types_pii,
                             detecteurs, strategie, methode_detection,
                             mode_degrade, latence_ms)
                        VALUES
                            (%(id_utilisateur)s, %(email_utilisateur)s,
                             %(organisation)s, %(doc_hash)s, %(nom_fichier)s,
                             %(statut)s, %(nb_pii)s, %(types_pii)s,
                             %(detecteurs)s, %(strategie)s,
                             %(methode_detection)s, %(mode_degrade)s,
                             %(latence_ms)s)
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
        """Retourne les dernières entrées d'audit, formatées pour l'API.

        Args:
            limit: Nombre maximal d'entrées retournées.

        Returns:
            Liste de dictionnaires conformes au schéma attendu par le frontend.
        """
        try:
            with DBConnection().connection as connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        SELECT id_audit, date_traitement, email_utilisateur,
                               organisation, doc_hash, nom_fichier, statut,
                               nb_pii, types_pii, detecteurs, strategie,
                               methode_detection, mode_degrade, latence_ms
                          FROM audit_log
                         ORDER BY date_traitement DESC
                         LIMIT %(limit)s
                        """,
                        {"limit": limit},
                    )
                    rows = cursor.fetchall()
        except Exception as e:
            logger.error("Erreur lors du listing des audit_log : %s", e)
            raise

        return [
            {
                "id": row["id_audit"],
                "date": row["date_traitement"].strftime("%Y-%m-%d %H:%M:%S")
                if row["date_traitement"]
                else "",
                "utilisateur": row["email_utilisateur"] or "",
                "organisation": row["organisation"] or "",
                "doc_hash": row["doc_hash"],
                "nom_fichier": row["nom_fichier"] or "document.txt",
                "statut": row["statut"],
                "nb_pii": row["nb_pii"],
                "types_pii": row["types_pii"] or "",
                "detecteurs": row["detecteurs"] or "",
                "strategie": row["strategie"] or "masking",
                "methode_detection": row["methode_detection"] or "hybrid",
                "mode_degrade": row["mode_degrade"],
                "latence_ms": row["latence_ms"] or 0,
            }
            for row in rows
        ]
