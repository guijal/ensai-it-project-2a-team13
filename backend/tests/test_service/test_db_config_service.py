import os
import sqlite3
from pathlib import Path
from unittest.mock import MagicMock, patch

import psycopg2
import pytest
from pydantic import ValidationError
from src.business_object.user import User
from src.dao.db_connection import DBConnection, validate_db_host
from src.dao.sqlite_adapter import SQLiteConnectionAdapter
from src.service.db_config_service import (
    DATA_DIR,
    DbConfigService,
    DbTargetConfig,
    resolve_safe_sqlite_path,
)

from utils.security import hash_password


@pytest.fixture(autouse=True)
def mock_update_env():
    with patch("src.service.db_config_service.update_env_file_db") as mock_env:
        yield mock_env


@pytest.fixture(autouse=True)
def cleanup_data_target_dbs():
    """Garantit qu'aucun fichier temporaire de test (target_*.db) ne subsiste dans data/."""

    def _cleanup():
        for pattern in ["target_*.db"]:
            for p in DATA_DIR.glob(pattern):
                try:
                    p.unlink(missing_ok=True)
                except Exception:
                    pass

    _cleanup()
    yield
    _cleanup()


# ==============================================================================
# AXE 1 : SÉCURITÉ RÉSEAU & ANTI-SSRF (CWE-918)
# ==============================================================================


def test_ssrf_rejection_cloud_metadata_ip():
    """Vérifie que les adresses link-local / métadonnées cloud (169.254.x.x) sont formellement rejetées."""
    with pytest.raises((ValueError, ValidationError)):
        validate_db_host("169.254.169.254")

    with pytest.raises((ValueError, ValidationError)):
        DbTargetConfig(engine="postgres", host="169.254.169.254")

    with pytest.raises((ValueError, ValidationError)):
        validate_db_host("169.254.1.1")


def test_ssrf_rejection_invalid_hostnames():
    """Vérifie le rejet des caractères illégaux ou directives injectées dans l'hôte."""
    invalid_hosts = [
        "localhost; DROP TABLE--",
        "db.example.com\nsslmode=disable",
        "host with spaces",
        "../../etc/passwd",
        "",
    ]
    for h in invalid_hosts:
        with pytest.raises((ValueError, ValidationError)):
            validate_db_host(h)


def test_parameter_injection_rejection():
    """Vérifie que database, username et schema_name sont strictement contrôlés par whitelist regex."""
    with pytest.raises(ValidationError):
        DbTargetConfig(
            engine="postgres", host="localhost", database="db; DROP TABLE utilisateur;--"
        )

    with pytest.raises(ValidationError):
        DbTargetConfig(engine="postgres", host="localhost", schema_name="project,public")

    with pytest.raises(ValidationError):
        DbTargetConfig(
            engine="postgres", host="localhost", username="user; DELETE FROM audit_log;--"
        )


# ==============================================================================
# AXE 2 : PRÉ-VOL (PRE-FLIGHT INSPECTION)
# ==============================================================================


def test_inspect_target_unreachable_returns_clean_error():
    """Un serveur cible inaccessible renvoie un diagnostic d'erreur sanitisé sans crasher."""
    service = DbConfigService()
    config = DbTargetConfig(
        engine="postgres", host="nonexistent-db.test", port=5432, password="secret_password_123"
    )

    with patch(
        "psycopg2.connect",
        side_effect=psycopg2.OperationalError(
            "could not connect to server: password=secret_password_123"
        ),
    ):
        res = service.inspect_target(config)

    assert res["connected"] is False
    assert "secret_password_123" not in res["error"]
    assert "password=********" in res["error"]


def test_inspect_target_empty_sqlite_database(tmp_path):
    """L'inspection d'une base SQLite vierge retourne is_empty=True et 0 enregistrement."""
    db_file = tmp_path / "fresh_empty.db"
    service = DbConfigService()
    config = DbTargetConfig(engine="sqlite", sqlite_path=str(db_file))

    res = service.inspect_target(config)
    assert res["connected"] is True
    assert res["is_empty"] is True
    assert res["total_rows"] == 0


def test_inspect_target_populated_sqlite_database(tmp_path):
    """L'inspection d'une base contenant des données compte précisément les enregistrements."""
    db_file = tmp_path / "populated.db"
    conn = SQLiteConnectionAdapter(db_file)
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO utilisateur (email, mdp_hash, prenom, nom) VALUES ('u1@test.fr', 'h', 'P', 'N')"
        )
        cur.execute(
            "INSERT INTO utilisateur (email, mdp_hash, prenom, nom) VALUES ('u2@test.fr', 'h', 'P', 'N')"
        )
        cur.execute("INSERT INTO audit_log (doc_hash, statut) VALUES ('h1', 'Succes')")
    conn.close()

    service = DbConfigService()
    config = DbTargetConfig(engine="sqlite", sqlite_path=str(db_file))
    res = service.inspect_target(config)

    assert res["connected"] is True
    assert res["is_empty"] is False
    assert res["tables"]["utilisateur"] >= 2
    assert res["tables"]["audit_log"] >= 1


# ==============================================================================
# AXE 3 : MODE 1 — « CONSERVER LA CIBLE » (PRESERVE)
# ==============================================================================


def test_mode1_preserve_target_database(tmp_path):
    """En Mode 1, la base cible est activée sans écraser ses données existantes."""
    target_file = tmp_path / "target_preserve.db"
    conn = SQLiteConnectionAdapter(target_file)
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO utilisateur (email, mdp_hash, prenom, nom) VALUES ('target_existing@test.fr', 'h', 'T', 'E')"
        )
    conn.close()

    service = DbConfigService()
    admin_user = User(
        id_utilisateur=1,
        email="admin@test.fr",
        mdp_hash=hash_password("admin_pass_123"),
        role="administrateur",
    )
    config = DbTargetConfig(engine="sqlite", sqlite_path=str(target_file), mode="preserve")

    with (
        patch.object(
            service, "inspect_target", return_value={"connected": True, "is_empty": False}
        ),
        patch.object(DBConnection, "switch_engine") as mock_switch,
    ):
        outcome = service.apply_switch(config, current_admin=admin_user)

    assert outcome["success"] is True
    assert outcome["redirect_to_wizard"] is False
    mock_switch.assert_called_once()
    assert mock_switch.call_args[0][0] == "sqlite"
    assert mock_switch.call_args[0][1]["sqlite_path"] == str(target_file)

    # Vérification que l'utilisateur de la cible est toujours présent
    check_conn = sqlite3.connect(str(target_file))
    cur = check_conn.cursor()
    cur.execute("SELECT COUNT(*) FROM utilisateur WHERE email = 'target_existing@test.fr'")
    assert cur.fetchone()[0] == 1
    check_conn.close()


def test_mode1_fresh_target_redirects_to_wizard(tmp_path):
    """En Mode 1, si la cible est complètement vierge, le setup wizard doit être déclenché."""
    target_file = tmp_path / "target_fresh.db"
    service = DbConfigService()
    admin_user = User(
        id_utilisateur=1,
        email="admin@test.fr",
        mdp_hash=hash_password("admin_pass_123"),
        role="administrateur",
    )
    config = DbTargetConfig(engine="sqlite", sqlite_path=str(target_file), mode="preserve")

    with (
        patch.object(service, "inspect_target", return_value={"connected": True, "is_empty": True}),
        patch.object(DBConnection, "switch_engine") as mock_switch,
    ):
        outcome = service.apply_switch(config, current_admin=admin_user)

    assert outcome["success"] is True
    assert outcome["redirect_to_wizard"] is True
    mock_switch.assert_called_once()
    assert mock_switch.call_args[0][0] == "sqlite"
    assert mock_switch.call_args[0][1]["sqlite_path"] == str(target_file)


# ==============================================================================
# AXE 4 : MODE 2 — « CLONER LA BASE ACTUELLE » (MIGRATION & CHUNKING)
# ==============================================================================


def test_mode2_backup_snapshot_created(tmp_path):
    """Avant un clonage ou une bascule destructive, un instantané est créé dans data/backups/."""
    service = DbConfigService()
    backup_file = service.backup_current_sqlite()
    if backup_file is not None:
        assert backup_file.exists()
        assert "anonymia_backup_" in backup_file.name


def test_mode2_clone_requires_valid_admin_password():
    """Le Mode 2 exige le mot de passe administrateur et rejette les mots de passe erronés."""
    service = DbConfigService()
    admin_user = User(
        id_utilisateur=1,
        email="admin@test.fr",
        mdp_hash=hash_password("admin_pass_123"),
        role="administrateur",
    )

    # Sans mot de passe
    config_no_pwd = DbTargetConfig(engine="postgres", mode="clone", admin_password_confirm=None)
    with patch.object(service, "inspect_target", return_value={"connected": True}):
        with pytest.raises(ValueError, match="confirmation par mot de passe"):
            service.apply_switch(config_no_pwd, current_admin=admin_user)

    # Avec mauvais mot de passe
    config_bad_pwd = DbTargetConfig(
        engine="postgres", mode="clone", admin_password_confirm="mauvais_pass"
    )
    with patch.object(service, "inspect_target", return_value={"connected": True}):
        with pytest.raises(ValueError, match="Mot de passe administrateur incorrect"):
            service.apply_switch(config_bad_pwd, current_admin=admin_user)


def test_mode2_chunked_migration_large_volume(tmp_path):
    """Vérifie que la migration traite par lots (CHUNK_SIZE = 500) un grand volume de logs."""
    service = DbConfigService()
    config = DbTargetConfig(
        engine="postgres", host="localhost", mode="clone", admin_password_confirm="admin_pass_123"
    )

    # Création d'un mock simulant la source avec 1250 logs d'audit
    fake_logs = [
        {
            "id_audit": i,
            "date_traitement": "2026-11-22T10:00:00",
            "id_utilisateur": 1,
            "email_utilisateur": "u@test.fr",
            "organisation": "ENSAI",
            "doc_hash": f"hash_{i}",
            "nom_fichier": "doc.txt",
            "statut": "Succes",
            "nb_pii": 1,
            "types_pii": "EMAIL",
            "detecteurs": "RegexDetector",
            "strategie": "masking",
            "methode_detection": "hybrid",
            "mode_degrade": False,
            "latence_ms": 10,
            "verdict_juge": "Sain",
        }
        for i in range(1, 1251)
    ]

    mock_pg_conn = MagicMock()
    mock_pg_cur = MagicMock()
    mock_pg_conn.cursor.return_value.__enter__.return_value = mock_pg_cur

    with patch("psycopg2.connect", return_value=mock_pg_conn):
        with patch.object(DBConnection, "is_sqlite", True):
            with patch("src.dao.db_connection.DBConnection.connection") as mock_conn_context:
                mock_src_conn = MagicMock()
                mock_src_cur = MagicMock()
                mock_conn_context.__enter__.return_value = mock_src_conn
                mock_src_conn.cursor.return_value.__enter__.return_value = mock_src_cur

                # 1er appel : users=[], 2e appel : configs=[], puis 3 chunks de logs (500, 500, 250, [])
                mock_src_cur.fetchall.side_effect = [
                    [
                        {
                            "id_utilisateur": 1,
                            "email": "admin@test.fr",
                            "mdp_hash": "h",
                            "prenom": "A",
                            "nom": "D",
                            "role": "administrateur",
                            "organisation": "ENSAI",
                            "actif": 1,
                            "date_creation": "2026-11-22",
                            "derniere_connexion": None,
                        }
                    ],
                    [],  # configs
                    fake_logs[0:500],
                    fake_logs[500:1000],
                    fake_logs[1000:1250],
                    [],  # fin
                ]

                counts = service.migrate_data_to_postgres(config)

    assert counts["utilisateur"] == 1
    assert counts["audit_log"] == 1250
    # Vérification que les inserts ont bien été exécutés par transactions
    assert mock_pg_conn.commit.call_count >= 4


def test_mode2_rollback_on_failure():
    """En cas d'échec au milieu du transfert, un ROLLBACK intégral est opéré sur la cible."""
    service = DbConfigService()
    config = DbTargetConfig(
        engine="postgres", host="localhost", mode="clone", admin_password_confirm="admin_pass_123"
    )

    mock_pg_conn = MagicMock()
    mock_pg_cur = MagicMock()
    mock_pg_conn.cursor.return_value.__enter__.return_value = mock_pg_cur
    mock_pg_cur.execute.side_effect = [None, None, Exception("Panne réseau soudaine")]

    with patch("psycopg2.connect", return_value=mock_pg_conn):
        with pytest.raises(RuntimeError, match="Échec de la migration"):
            service.migrate_data_to_postgres(config)

    mock_pg_conn.rollback.assert_called_once()


# ==============================================================================
# AXE 5 : MODE 3 — « INITIALISER À BLANC » (RESET / SETUP WIZARD)
# ==============================================================================


def test_mode3_reset_wipes_target_and_redirects_to_wizard(tmp_path):
    """En Mode 3, la cible est purgée à blanc et force la redirection vers le Setup Wizard."""
    service = DbConfigService()
    admin_user = User(
        id_utilisateur=1,
        email="admin@test.fr",
        mdp_hash=hash_password("admin_pass_123"),
        role="administrateur",
    )
    config = DbTargetConfig(
        engine="postgres", host="localhost", mode="reset", admin_password_confirm="admin_pass_123"
    )

    mock_pg_conn = MagicMock()
    with patch("psycopg2.connect", return_value=mock_pg_conn):
        with patch.object(
            service, "inspect_target", return_value={"connected": True, "is_empty": False}
        ):
            with patch.object(DBConnection, "switch_engine"):
                outcome = service.apply_switch(config, current_admin=admin_user)

    assert outcome["success"] is True
    assert outcome["redirect_to_wizard"] is True
    assert outcome["mode"] == "reset"


# ==============================================================================
# AXE 6 : GESTION MULTI-BASES SQLITE & CONFINEMENT SECURISE DANS DATA/ (CWE-22)
# ==============================================================================


def test_resolve_safe_sqlite_path_valid():
    """Valide les résolutions de noms de fichiers conformes."""
    p1 = resolve_safe_sqlite_path("anonymia.db")
    assert p1.name == "anonymia.db"
    assert p1.suffix == ".db"

    p2 = resolve_safe_sqlite_path("test-2.sqlite")
    assert p2.name == "test-2.sqlite"

    p3 = resolve_safe_sqlite_path("backup_2026.sqlite3")
    assert p3.name == "backup_2026.sqlite3"


def test_resolve_safe_sqlite_path_traversal_rejection():
    """Vérifie le blocage de toute tentative de Path Traversal (CWE-22)."""
    with pytest.raises(ValueError, match="Nom de fichier SQLite invalide|évasion"):
        resolve_safe_sqlite_path("../outside.db")

    with pytest.raises(ValueError, match="Nom de fichier SQLite invalide|évasion"):
        resolve_safe_sqlite_path("../../etc/passwd.db")

    with pytest.raises(ValueError, match="Nom de fichier SQLite invalide|évasion"):
        resolve_safe_sqlite_path("sub/dir/test.db")

    with pytest.raises(ValueError, match="Nom de fichier SQLite invalide|obligatoire"):
        resolve_safe_sqlite_path("")


def test_resolve_safe_sqlite_path_reserved_names_rejection():
    """Vérifie le blocage des noms réservés Windows et fichiers critiques."""
    with pytest.raises(ValueError, match="réservé"):
        resolve_safe_sqlite_path("con.db")

    with pytest.raises(ValueError, match="réservé"):
        resolve_safe_sqlite_path("nul.sqlite")

    with pytest.raises(ValueError, match="Nom de fichier SQLite invalide"):
        resolve_safe_sqlite_path("init_db.sql")


def test_list_sqlite_databases(tmp_path):
    """Vérifie la découverte dynamique des bases SQLite dans data/."""
    service = DbConfigService()
    db1 = tmp_path / "anonymia.db"
    db1.write_bytes(b"sqlite-data-1")
    db2 = tmp_path / "custom.sqlite"
    db2.write_bytes(b"sqlite-data-2")
    bad_file = tmp_path / "notes.txt"
    bad_file.write_text("not a db")

    with patch("src.service.db_config_service.DATA_DIR", tmp_path):
        with patch.dict(os.environ, {"SQLITE_DB_PATH": str(db1)}):
            with patch("src.service.db_config_service.DBConnection") as mock_db:
                mock_db.return_value.is_sqlite = True
                files = service.list_sqlite_databases()

    filenames = [f["filename"] for f in files]
    assert "anonymia.db" in filenames
    assert "custom.sqlite" in filenames
    assert "notes.txt" not in filenames

    # Vérification que anonymia.db est bien marquée active
    active_entry = next(f for f in files if f["filename"] == "anonymia.db")
    assert active_entry["is_active"] is True
    custom_entry = next(f for f in files if f["filename"] == "custom.sqlite")
    assert custom_entry["is_active"] is False


def test_create_sqlite_database_success_and_duplicate_rejection(tmp_path):
    """Vérifie la création atomique d'une base SQLite et le rejet des doublons."""
    service = DbConfigService()
    with patch("src.service.db_config_service.DATA_DIR", tmp_path):
        # Créer le faux init_db.sql dans tmp_path
        (tmp_path / "init_db.sql").write_text(
            "CREATE TABLE IF NOT EXISTS utilisateur (id_utilisateur INTEGER PRIMARY KEY);",
            encoding="utf-8",
        )
        res = service.create_sqlite_database("nouvelle.db")
        assert res["created"] is True
        assert res["filename"] == "nouvelle.db"
        assert (tmp_path / "nouvelle.db").exists()

        # Vérifier que le schéma a été appliqué
        conn = sqlite3.connect(str(tmp_path / "nouvelle.db"))
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='utilisateur'")
        assert cur.fetchone() is not None
        conn.close()

        # Rejet d'un doublon
        with pytest.raises(ValueError, match="existe déjà"):
            service.create_sqlite_database("nouvelle.db")


def test_is_target_active_detection(tmp_path):
    """Détecte avec précision si la base cible est la base en cours d'utilisation."""
    service = DbConfigService()
    active_sqlite = tmp_path / "anonymia.db"
    active_sqlite.touch()

    with patch("src.service.db_config_service.DATA_DIR", tmp_path):
        with patch.dict(os.environ, {"SQLITE_DB_PATH": str(active_sqlite)}):
            with patch("src.service.db_config_service.DBConnection") as mock_db:
                mock_db.return_value.is_sqlite = True
                cfg_active = DbTargetConfig(engine="sqlite", sqlite_path="anonymia.db")
                assert service.is_target_active(cfg_active) is True

                cfg_inactive = DbTargetConfig(engine="sqlite", sqlite_path="other.db")
                assert service.is_target_active(cfg_inactive) is False

                cfg_pg = DbTargetConfig(engine="postgres", host="localhost")
                assert service.is_target_active(cfg_pg) is False


def test_apply_switch_rejects_self_cloning(tmp_path):
    """Empêche formellement le clonage ou la préservation sur la base active (CWE-662)."""
    service = DbConfigService()
    active_sqlite = tmp_path / "anonymia.db"
    active_sqlite.touch()
    admin_user = User(
        id_utilisateur=1,
        email="admin@test.fr",
        mdp_hash=hash_password("admin_pass_123"),
        role="administrateur",
    )

    with patch("src.service.db_config_service.DATA_DIR", tmp_path):
        with patch.dict(os.environ, {"SQLITE_DB_PATH": str(active_sqlite)}):
            with patch("src.service.db_config_service.DBConnection") as mock_db:
                mock_db.return_value.is_sqlite = True
                # Clonage sur soi-même -> rejeté
                cfg_clone = DbTargetConfig(
                    engine="sqlite",
                    sqlite_path="anonymia.db",
                    mode="clone",
                    admin_password_confirm="admin_pass_123",
                )
                with pytest.raises(ValueError, match="déjà active"):
                    service.apply_switch(cfg_clone, current_admin=admin_user)

                # Préservation sur soi-même -> rejeté
                cfg_preserve = DbTargetConfig(
                    engine="sqlite", sqlite_path="anonymia.db", mode="preserve"
                )
                with pytest.raises(ValueError, match="déjà active"):
                    service.apply_switch(cfg_preserve, current_admin=admin_user)


def test_reset_active_database_security_and_execution():
    """Vérifie la réinitialisation de la base active avec contrôle strict du mot de passe."""
    service = DbConfigService()
    admin_user = User(
        id_utilisateur=1,
        email="admin@test.fr",
        mdp_hash=hash_password("admin_pass_123"),
        role="administrateur",
    )

    # 1. Mot de passe manquant ou erroné
    with pytest.raises(ValueError, match="obligatoire"):
        service.reset_active_database(admin_user, "")

    with pytest.raises(ValueError, match="incorrect"):
        service.reset_active_database(admin_user, "mauvais_pass")

    # 2. Mot de passe correct -> Réinitialisation + purge sessions
    with (
        patch("src.utils.reset_database.ResetDatabase.run") as mock_reset,
        patch("src.service.user_service.UserService.clear_all_sessions") as mock_clear,
        patch.object(service, "backup_current_sqlite", return_value=Path("backup.db")),
    ):
        res = service.reset_active_database(admin_user, "admin_pass_123")

    assert res["success"] is True
    assert res["redirect_to_wizard"] is True
    mock_reset.assert_called_once_with(seed=False)
    mock_clear.assert_called_once()


def test_local_sqlite_to_sqlite_switch(tmp_path):
    """Vérifie la bascule locale d'un fichier SQLite à un autre (preserve et clone)."""
    service = DbConfigService()
    src_db = tmp_path / "anonymia.db"
    src_db.touch()
    dst_db = tmp_path / "second.db"
    admin_user = User(
        id_utilisateur=1,
        email="admin@test.fr",
        mdp_hash=hash_password("admin_pass_123"),
        role="administrateur",
    )

    with patch("src.service.db_config_service.DATA_DIR", tmp_path):
        with patch.dict(os.environ, {"SQLITE_DB_PATH": str(src_db)}):
            with patch.object(DBConnection, "is_sqlite", new=True):
                with (
                    patch.object(service, "create_sqlite_database") as mock_create,
                    patch.object(
                        service, "migrate_data_to_sqlite", return_value={"utilisateur": 3}
                    ) as mock_migrate,
                    patch.object(DBConnection, "switch_engine") as mock_switch,
                ):
                    # Bascule preserve
                    cfg_preserve = DbTargetConfig(
                        engine="sqlite", sqlite_path="second.db", mode="preserve"
                    )
                    res_p = service.apply_switch(cfg_preserve, current_admin=admin_user)
                    assert res_p["success"] is True
                    mock_create.assert_called_once()
                    mock_switch.assert_called_once()

                    mock_switch.reset_mock()

                    # Bascule clone
                    dst_db.touch()
                    cfg_clone = DbTargetConfig(
                        engine="sqlite",
                        sqlite_path="second.db",
                        mode="clone",
                        admin_password_confirm="admin_pass_123",
                    )
                    res_c = service.apply_switch(cfg_clone, current_admin=admin_user)
                    assert res_c["success"] is True
                    assert res_c["migrated_counts"]["utilisateur"] == 3
                    mock_migrate.assert_called_once()
                    mock_switch.assert_called_once()
