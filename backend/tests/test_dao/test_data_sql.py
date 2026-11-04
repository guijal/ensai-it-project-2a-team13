"""Tests de validation des scripts SQL du dossier data/."""

from pathlib import Path


def get_data_dir() -> Path:
    return Path(__file__).resolve().parents[3] / "data"


def test_data_init_db_sql():
    """Vérifie la présence et la cohérence de init_db.sql (schéma des tables)."""
    sql_file = get_data_dir() / "init_db.sql"
    assert sql_file.exists(), "data/init_db.sql doit exister"
    content = sql_file.read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS utilisateur" in content
    assert "CREATE TABLE IF NOT EXISTS audit_log" in content
    assert "CREATE TABLE IF NOT EXISTS session_utilisateur" in content
    assert "email" in content
    assert "mdp_hash" in content
    assert len(content.strip()) > 50


def test_data_pop_db_sql():
    """Vérifie la présence et la cohérence de pop_db.sql (données initiales)."""
    sql_file = get_data_dir() / "pop_db.sql"
    assert sql_file.exists(), "data/pop_db.sql doit exister"
    content = sql_file.read_text(encoding="utf-8")
    assert "INSERT INTO utilisateur" in content
    assert "admin@anonymia.ensai.fr" in content
    assert len(content.strip()) > 50


def test_data_pop_db_test_sql():
    """Vérifie la présence et la cohérence de pop_db_test.sql (données de test)."""
    sql_file = get_data_dir() / "pop_db_test.sql"
    assert sql_file.exists(), "data/pop_db_test.sql doit exister"
    content = sql_file.read_text(encoding="utf-8")
    assert "INSERT INTO utilisateur" in content
    assert len(content.strip()) > 50
