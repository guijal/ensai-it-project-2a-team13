import logging
import os
from typing import Any

from src.business_object.audit_log import safe_filename_extension
from src.dao.db_connection import DBConnection
from utils.log_utils import log

logger = logging.getLogger(__name__)

TABLE_COUNT_QUERIES = {
    "utilisateur": "SELECT COUNT(*) AS count FROM utilisateur",
    "audit_log": "SELECT COUNT(*) AS count FROM audit_log",
    "configuration_llm_utilisateur": "SELECT COUNT(*) AS count FROM configuration_llm_utilisateur",
}

TABLE_SELECT_QUERIES = {
    "utilisateur": """SELECT id_utilisateur, email, prenom, nom, role, organisation,
                             actif, date_creation, derniere_connexion
                        FROM utilisateur LIMIT %(limit)s""",
    "audit_log": "SELECT * FROM audit_log LIMIT %(limit)s",
    "configuration_llm_utilisateur": """SELECT id_config, id_utilisateur, provider, base_url, model, timeout, date_modification,
                                                (CASE WHEN api_key_encrypted IS NOT NULL THEN '********' ELSE NULL END) AS api_key
                                           FROM configuration_llm_utilisateur LIMIT %(limit)s""",
}

ALLOWED_TABLES = set(TABLE_COUNT_QUERIES.keys())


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
            "database": "fichier local"
            if is_sqlite
            else os.getenv("POSTGRES_DATABASE", "defaultdb"),
            "tables": {},
        }
        try:
            with database_connection.connection as connection:
                with connection.cursor() as cursor:
                    for table in sorted(ALLOWED_TABLES):
                        query = TABLE_COUNT_QUERIES.get(table)
                        if query:
                            cursor.execute(query)
                            res = cursor.fetchone()
                            info["tables"][table] = res["count"] if res else 0
        except Exception as exc:
            logger.warning("Impossible de récupérer les infos BDD : %s", exc)
        return info

    @log
    def get_table_data(self, table_name: str, limit: int = 200) -> list[dict[str, Any]]:
        """Récupère le contenu brut d'une table autorisée pour consultation administrative.

        Args:
            table_name: Nom de la table autorisée.
            limit: Nombre maximal de lignes retournées.

        Returns:
            Liste des enregistrements sous forme de dictionnaires.

        Raises:
            ValueError: Si le nom de la table n'est pas autorisé.
        """
        query = TABLE_SELECT_QUERIES.get(table_name)
        if not query:
            raise ValueError(f"Table '{table_name}' non autorisée pour la consultation directe.")

        try:
            with DBConnection().connection as connection:
                with connection.cursor() as cursor:
                    cursor.execute(query, {"limit": limit})
                    rows = cursor.fetchall()
            if table_name == "audit_log":
                rows = [
                    dict(row, nom_fichier=safe_filename_extension(row.get("nom_fichier")))
                    for row in rows
                ]
            return [dict(r) for r in rows]
        except Exception as exc:
            logger.error("Erreur lors de la récupération de la table %s : %s", table_name, exc)
            raise


# Alias de rétro-compatibilité
DatabaseDao = DbMetadataDao
