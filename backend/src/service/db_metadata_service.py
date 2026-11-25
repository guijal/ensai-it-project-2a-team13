"""Service for database metadata and restricted table inspection."""

from typing import Any

from src.dao.db_metadata_dao import DbMetadataDao


class DbMetadataService:
    """Service layer exposing database metadata and restricted table inspection."""

    def __init__(self, dao: DbMetadataDao | None = None) -> None:
        """Initialize the service with an optional DAO instance."""
        self.dao = dao if dao is not None else DbMetadataDao()

    def get_database_info(self) -> dict[str, Any]:
        """Return active database engine metadata and table statistics."""
        return self.dao.get_database_info()

    def get_table_data(self, table_name: str, limit: int = 200) -> list[dict[str, Any]]:
        """Return sanitized rows from an allowed database table."""
        return self.dao.get_table_data(table_name, limit=limit)
