"""Service for database metadata and restricted table inspection."""

from typing import Any

from src.dao.db_metadata_dao import DbMetadataDao


class DbMetadataService:
    def __init__(self, dao: DbMetadataDao | None = None) -> None:
        self.dao = dao if dao is not None else DbMetadataDao()

    def get_database_info(self) -> dict[str, Any]:
        return self.dao.get_database_info()

    def get_table_data(self, table_name: str, limit: int = 200) -> list[dict[str, Any]]:
        return self.dao.get_table_data(table_name, limit=limit)
