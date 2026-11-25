import sqlite3
from unittest.mock import patch

import psycopg2
import pytest
from src.dao.db_connection import DBConnection
from src.dao.sqlite_adapter import SQLiteConnectionAdapter


def test_configured_postgres_failure_does_not_fall_back_to_sqlite(monkeypatch):
    DBConnection.reset_instance()
    monkeypatch.setenv("POSTGRES_HOST", "unreachable-postgres")

    with patch(
        "src.dao.db_connection.ThreadedConnectionPool", side_effect=psycopg2.OperationalError
    ):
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


def test_validate_db_host_ssrf_protection():
    """Vérifie le filtrage anti-SSRF sur les hôtes de base de données."""
    from src.dao.db_connection import validate_db_host

    # Hôtes légitimes
    assert validate_db_host("localhost") is True
    assert validate_db_host("127.0.0.1") is True
    assert validate_db_host("db.corp.local") is True
    assert validate_db_host("postgres-service") is True
    assert validate_db_host("192.168.1.50") is True

    # Hôtes bloqués (Cloud Metadata AWS/GCP, broadcast, non-routable, format invalide)
    for bad_host in [
        "169.254.169.254",
        "metadata.google.internal",
        "0.0.0.0",
        "255.255.255.255",
        "http://malicious.com",
        "host;drop table",
        "",
    ]:
        with pytest.raises(ValueError):
            validate_db_host(bad_host)


def test_test_target_postgres_mock():
    """Vérifie le diagnostic de connectivité PostgreSQL cible."""
    # Succès
    with patch("psycopg2.connect") as mock_connect:
        mock_conn = mock_connect.return_value
        mock_cur = mock_conn.cursor.return_value.__enter__.return_value
        mock_cur.fetchall.return_value = [{"table_name": "utilisateur"}]
        mock_cur.fetchone.return_value = {"count": 2}

        res = DBConnection.test_target_postgres(
            {
                "host": "localhost",
                "port": 5432,
                "database": "anonymia",
                "username": "postgres",
                "password": "secret",
                "schema_name": "project",
            }
        )
        assert res["connected"] is True
        assert res["tables"]["utilisateur"] == 2
        mock_conn.close.assert_called_once()

    # Échec de connexion
    with patch("psycopg2.connect", side_effect=psycopg2.OperationalError("timeout")):
        res_err = DBConnection.test_target_postgres(
            {
                "host": "127.0.0.1",
                "port": 5432,
                "database": "anonymia",
                "username": "postgres",
                "password": "secret",
                "schema_name": "project",
            }
        )
        assert res_err["connected"] is False
        assert "timeout" in res_err["error"]


def test_thread_safe_singleton_reconfiguration(tmp_path):
    """Vérifie la robustesse de DBConnection.switch_engine face à des accès multi-threads concurrents."""
    import concurrent.futures
    import time

    db_path_1 = str(tmp_path / "db1.sqlite")
    db_path_2 = str(tmp_path / "db2.sqlite")

    # Initialisation sur DB 1
    DBConnection.switch_engine("sqlite", {"sqlite_path": db_path_1})
    conn1 = DBConnection()
    assert not conn1.is_postgres

    errors = []

    def reader_task():
        try:
            for _ in range(25):
                db = DBConnection()
                with db.connection as c:
                    with c.cursor() as cur:
                        cur.execute("SELECT 1")
                        res = cur.fetchone()
                        assert res is not None
                time.sleep(0.002)
        except Exception as e:
            errors.append(e)

    def switch_task():
        try:
            for _ in range(5):
                time.sleep(0.01)
                DBConnection.switch_engine("sqlite", {"sqlite_path": db_path_2})
                time.sleep(0.01)
                DBConnection.switch_engine("sqlite", {"sqlite_path": db_path_1})
        except Exception as e:
            errors.append(e)

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as executor:
        futures = [
            executor.submit(reader_task),
            executor.submit(reader_task),
            executor.submit(reader_task),
            executor.submit(reader_task),
            executor.submit(switch_task),
        ]
        concurrent.futures.wait(futures)

    assert len(errors) == 0, f"Erreurs concurrentes détectées: {errors}"
    DBConnection.reset_instance()
