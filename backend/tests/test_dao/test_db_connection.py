import sqlite3
from unittest.mock import patch

import psycopg2
import pytest
from src.dao.db_connection import DBConnection
from src.dao.sqlite_adapter import SQLiteConnectionAdapter


def test_configured_postgres_failure_does_not_fall_back_to_sqlite(monkeypatch):
    DBConnection.reset_instance()
    monkeypatch.setenv("POSTGRES_HOST", "unreachable-postgres")

    with patch("src.dao.db_connection.ThreadedConnectionPool", side_effect=psycopg2.OperationalError):
        with patch("src.dao.db_connection.SQLiteConnectionAdapter") as sqlite_adapter:
            with pytest.raises(psycopg2.OperationalError):
                DBConnection()
            sqlite_adapter.assert_not_called()

    DBConnection.reset_instance()


def test_sqlite_uses_shared_schema_constraints(tmp_path):
    database = SQLiteConnectionAdapter(tmp_path / "schema.db")

    with database.cursor() as cursor:
        with pytest.raises(sqlite3.IntegrityError):
            cursor.execute(
                "INSERT INTO utilisateur (email, mdp_hash, role) VALUES ('bad@example.test', 'hash', 'root')"
            )
        with pytest.raises(sqlite3.IntegrityError):
            cursor.execute(
                "INSERT INTO audit_log (id_utilisateur, doc_hash) VALUES (999, 'document-hash')"
            )

    database.close()
