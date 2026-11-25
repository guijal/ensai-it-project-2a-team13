"""Unit tests for database backup and cross-engine migration helpers."""

import sqlite3
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from src.service import db_migration_service


def test_backup_sqlite_file_returns_none_when_not_sqlite():
    """backup_sqlite_file returns None if the active engine is PostgreSQL."""
    with patch("src.service.db_migration_service.DBConnection") as mock_db:
        mock_db.return_value.is_sqlite = False
        assert db_migration_service.backup_sqlite_file() is None


def test_backup_sqlite_file_creates_timestamped_copy(tmp_path, monkeypatch):
    """backup_sqlite_file copies the active SQLite file into data/backups/."""
    db_file = tmp_path / "anonymia.db"
    db_file.write_bytes(b"sqlite-test-bytes")
    monkeypatch.setattr(db_migration_service, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(db_migration_service, "DATA_DIR", tmp_path / "data")
    monkeypatch.setenv("SQLITE_DB_PATH", "anonymia.db")

    with patch("src.service.db_migration_service.DBConnection") as mock_db:
        mock_db.return_value.is_sqlite = True
        backup = db_migration_service.backup_sqlite_file()

    assert backup is not None
    assert backup.exists()
    assert backup.read_bytes() == b"sqlite-test-bytes"


def test_migrate_data_to_sqlite_copies_users_configs_and_audit(tmp_path):
    """migrate_data_to_sqlite initializes schema and transfers source rows."""
    target_db = tmp_path / "target.db"
    users = [
        {
            "id_utilisateur": 1,
            "email": "admin@ensai.fr",
            "mdp_hash": "hash",
            "prenom": "Admin",
            "nom": "Test",
            "role": "administrateur",
            "organisation": "ENSAI",
            "actif": 1,
            "date_creation": "2026-01-01 00:00:00",
            "derniere_connexion": None,
        }
    ]
    configs = [
        {
            "id_config": 1,
            "id_utilisateur": 1,
            "provider": "Ollama (local)",
            "base_url": "http://localhost:11434/v1",
            "model": "gemma4:e4b",
            "timeout": 30.0,
            "api_key_encrypted": None,
            "date_modification": "2026-01-01 00:00:00",
        }
    ]
    audits = [
        {
            "id_audit": 1,
            "date_traitement": "2026-01-01 00:00:00",
            "id_utilisateur": 1,
            "email_utilisateur": "admin@ensai.fr",
            "organisation": "ENSAI",
            "doc_hash": "abc123",
            "nom_fichier": "doc.txt",
            "statut": "Succes",
            "nb_pii": 2,
            "types_pii": "EMAIL (2)",
            "detecteurs": "RegexDetector",
            "strategie": "masking",
            "methode_detection": "regex",
            "mode_degrade": 0,
            "latence_ms": 10,
            "verdict_juge": None,
        }
    ]

    with (
        patch.object(
            db_migration_service,
            "_fetch_source_table",
            side_effect=[users, configs],
        ),
        patch.object(
            db_migration_service,
            "_iter_source_audit_chunks",
            return_value=iter([audits]),
        ),
    ):
        counts = db_migration_service.migrate_data_to_sqlite(target_db)

    assert counts == {"utilisateur": 1, "configuration_llm_utilisateur": 1, "audit_log": 1}
    conn = sqlite3.connect(str(target_db))
    assert conn.execute("SELECT COUNT(*) FROM utilisateur").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM configuration_llm_utilisateur").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == 1
    conn.close()


def test_migrate_data_to_postgres_success_and_rollback():
    """migrate_data_to_postgres commits on success and rolls back on failure."""
    cfg = SimpleNamespace(
        host="localhost",
        port=5432,
        database="testdb",
        username="user",
        password="pwd",
        schema_name="project",
        sslmode="prefer",
    )
    mock_conn = MagicMock()
    mock_cur = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur

    with (
        patch("src.service.db_migration_service.psycopg2.connect", return_value=mock_conn),
        patch.object(db_migration_service, "_fetch_source_table", side_effect=[[], []]),
        patch.object(db_migration_service, "_iter_source_audit_chunks", return_value=iter([])),
    ):
        counts = db_migration_service.migrate_data_to_postgres(cfg)

    assert counts == {"utilisateur": 0, "configuration_llm_utilisateur": 0, "audit_log": 0}
    assert mock_conn.commit.called
    assert mock_conn.close.called

    # Verify rollback and RuntimeError propagation on DB error
    mock_conn.reset_mock()
    with (
        patch("src.service.db_migration_service.psycopg2.connect", return_value=mock_conn),
        patch.object(
            db_migration_service, "_fetch_source_table", side_effect=RuntimeError("boom")
        ),
    ):
        with pytest.raises(RuntimeError, match="Échec de la migration vers PostgreSQL"):
            db_migration_service.migrate_data_to_postgres(cfg)

    assert mock_conn.rollback.called
    assert mock_conn.close.called
