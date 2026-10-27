from unittest.mock import MagicMock, patch

import pytest
from src.dao.db_metadata_dao import DatabaseDao, DbMetadataDao


def test_database_dao_get_info():
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = {"count": 5}
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.db_metadata_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = DbMetadataDao()
        info = dao.get_database_info()

        assert "tables" in info
        assert "utilisateur" in info["tables"]
        assert info["tables"]["utilisateur"] == 5


def test_database_dao_get_table_data_success():
    mock_cursor = MagicMock()
    mock_cursor.fetchall.return_value = [{"id_utilisateur": 1, "email": "test@ensai.fr"}]
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.db_metadata_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = DatabaseDao()
        rows = dao.get_table_data("utilisateur", limit=10)

        assert len(rows) == 1
        assert rows[0]["email"] == "test@ensai.fr"


def test_database_dao_get_table_data_unauthorized():
    dao = DbMetadataDao()
    with pytest.raises(ValueError, match="non autorisée"):
        dao.get_table_data("table_inconnue")
