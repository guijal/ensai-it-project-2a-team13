import logging
import os
from typing import Any

from src.business_object.audit_log import safe_filename_extension
from src.dao.db_connection import DBConnection
from utils.log_utils import log

logger = logging.getLogger(__name__)

ALLOWED_TABLES = {"utilisateur", "audit_log"}


class DbMetadataDao:
    """DAO dédié à l'inspection et aux métadonnées de la base de données pour l'administration."""

    @log
    def get_database_info(self) -> dict[str, Any]:
        """Récupère les informations générales et le résumé des tables de la BDD."""
        schema = os.getenv("POSTGRES_SCHEMA", "project")
        database_connection = DBConnection()
        is_sqlite = database_connection.is_sqlite
        info: dict[str, Any] = {
            "schema": "SQLite" if is_sqlite else schema,
            "host": "SQLite local" if is_sqlite else os.getenv("POSTGRES_HOST", ""),
            "database": "fichier local" if is_sqlite else os.getenv("POSTGRES_DATABASE", "defaultdb"),
            "tables": {},
        }
        try:
            with database_connection.connection as connection:
                with connection.cursor() as cursor:
                    for table in sorted(ALLOWED_TABLES):
                        # Identifiers are selected only from ALLOWED_TABLES.
                        cursor.execute(f"SELECT COUNT(*) AS count FROM {table}")  # nosec B608
                        res = cursor.fetchone()
                        info["tables"][table] = res["count"] if res else 0
        except Exception as exc:
            logger.warning("Impossible de récupérer les infos BDD : %s", exc)
        return info

    @log
    def get_table_data(self, table_name: str, limit: int = 200) -> list[dict[str, Any]]:
        """Récupère le contenu brut d'une table autorisée pour consultation administrative.

        Args:
            table_name: Nom de la table ('utilisateur' ou 'audit_log').
            limit: Nombre maximal de lignes retournées.

        Returns:
            Liste des enregistrements sous forme de dictionnaires.

        Raises:
            ValueError: Si le nom de la table n'est pas autorisé.
        """
        if table_name not in ALLOWED_TABLES:
            raise ValueError(f"Table '{table_name}' non autorisée pour la consultation directe.")

        try:
            with DBConnection().connection as connection:
                with connection.cursor() as cursor:
                    if table_name == "utilisateur":
                        cursor.execute(
                            """SELECT id_utilisateur, email, prenom, nom, role, organisation,
                                      actif, date_creation, derniere_connexion
                                 FROM utilisateur LIMIT %(limit)s""",
                            {"limit": limit},
                        )
                    else:
                        # Identifiers are selected only from ALLOWED_TABLES.
                        cursor.execute(
                            f"SELECT * FROM {table_name} LIMIT %(limit)s", {"limit": limit}  # nosec B608
                        )
                    rows = cursor.fetchall()
            if table_name == "audit_log":
                rows = [dict(row, nom_fichier=safe_filename_extension(row.get("nom_fichier"))) for row in rows]
            return [dict(r) for r in rows]
        except Exception as exc:
            logger.error("Erreur lors de la récupération de la table %s : %s", table_name, exc)
            raise


# Alias de rétro-compatibilité
DatabaseDao = DbMetadataDao
