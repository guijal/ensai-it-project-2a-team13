from unittest.mock import MagicMock, patch

from utils.reset_database import ResetDatabase


def test_reset_database_run():
    mock_cursor = MagicMock()
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with (
        patch("utils.reset_database.DBConnection") as mock_db,
        patch.dict("os.environ", {"POSTGRES_SCHEMA": "project_test"}),
    ):
        mock_db.return_value.is_sqlite = False
        mock_db.return_value.connection.__enter__.return_value = mock_conn

        res = ResetDatabase().run(test_dao=False)
        assert res is True
        assert mock_cursor.execute.call_count >= 1


def test_reset_database_sqlite_fallback():
    with patch("utils.reset_database.DBConnection") as mock_db:
        mock_db.return_value.is_sqlite = True
        mock_db.return_value.connection.reset_database.return_value = True

        res = ResetDatabase().run(test_dao=False)
        assert res is True
        mock_db.return_value.connection.reset_database.assert_called_once()
