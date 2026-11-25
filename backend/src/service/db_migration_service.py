"""Database backup and cross-engine data migration helpers."""

import datetime
import logging
import os
import shutil
import sqlite3
from pathlib import Path

import psycopg2

from src.dao.db_connection import DBConnection
from src.dao.sqlite_adapter import _sqlite_compatible_sql

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
ROOT_DIR = Path(__file__).resolve().parents[3]
CHUNK_SIZE = 500


def backup_sqlite_file() -> Path | None:
    """Génère un instantané de sauvegarde horodaté de la base SQLite active."""
    if not DBConnection().is_sqlite:
        return None

    current_path = ROOT_DIR / os.getenv("SQLITE_DB_PATH", "data/anonymia.db")
    if not current_path.exists():
        return None

    backups_dir = DATA_DIR / "backups"
    backups_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = backups_dir / f"anonymia_backup_{timestamp}.db"
    shutil.copy2(current_path, backup_file)
    logger.info("Instantané de sauvegarde créé : %s", backup_file)
    return backup_file


def migrate_data_to_postgres(config) -> dict[str, int]:
    """Copie par lots (streaming de 500 enregistrements) les tables de la base active vers PostgreSQL."""
    schema = config.schema_name
    counts = {"utilisateur": 0, "configuration_llm_utilisateur": 0, "audit_log": 0}

    conn_pg = psycopg2.connect(
        host=config.host,
        port=config.port,
        database=config.database,
        user=config.username,
        password=config.password,
        sslmode=config.sslmode,
        connect_timeout=5,
        options=f"-c search_path={schema}",
    )

    try:
        with conn_pg.cursor() as cur_pg:
            # Réinitialise le schéma cible avant d'importer les données avec leurs IDs d'origine
            init_sql = (DATA_DIR / "init_db.sql").read_text(encoding="utf-8")
            cur_pg.execute(init_sql)
            cur_pg.execute(
                "TRUNCATE TABLE session_utilisateur, audit_log, configuration_llm_utilisateur, utilisateur RESTART IDENTITY CASCADE;"
            )
        conn_pg.commit()

        with DBConnection().connection as conn_src:
            with conn_src.cursor() as cur_src:
                cur_src.execute(
                    "SELECT id_utilisateur, email, mdp_hash, prenom, nom, role, organisation, actif, date_creation, derniere_connexion FROM utilisateur ORDER BY id_utilisateur"
                )
                users = cur_src.fetchall()

        if users:
            with conn_pg.cursor() as cur_pg:
                for u in users:
                    cur_pg.execute(
                        """
                        INSERT INTO utilisateur (id_utilisateur, email, mdp_hash, prenom, nom, role, organisation, actif, date_creation, derniere_connexion)
                        VALUES (%(id_utilisateur)s, %(email)s, %(mdp_hash)s, %(prenom)s, %(nom)s, %(role)s, %(organisation)s, %(actif)s, %(date_creation)s, %(derniere_connexion)s)
                        """,
                        dict(u),
                    )
                cur_pg.execute(
                    "SELECT setval(pg_get_serial_sequence('utilisateur', 'id_utilisateur'), coalesce(max(id_utilisateur), 1)) FROM utilisateur;"
                )
            conn_pg.commit()
            counts["utilisateur"] = len(users)

        with DBConnection().connection as conn_src:
            with conn_src.cursor() as cur_src:
                cur_src.execute(
                    "SELECT id_config, id_utilisateur, provider, base_url, model, timeout, api_key_encrypted, date_modification FROM configuration_llm_utilisateur ORDER BY id_config"
                )
                configs = cur_src.fetchall()

        if configs:
            with conn_pg.cursor() as cur_pg:
                for c in configs:
                    cur_pg.execute(
                        """
                        INSERT INTO configuration_llm_utilisateur (id_config, id_utilisateur, provider, base_url, model, timeout, api_key_encrypted, date_modification)
                        VALUES (%(id_config)s, %(id_utilisateur)s, %(provider)s, %(base_url)s, %(model)s, %(timeout)s, %(api_key_encrypted)s, %(date_modification)s)
                        """,
                        dict(c),
                    )
                cur_pg.execute(
                    "SELECT setval(pg_get_serial_sequence('configuration_llm_utilisateur', 'id_config'), coalesce(max(id_config), 1)) FROM configuration_llm_utilisateur;"
                )
            conn_pg.commit()
            counts["configuration_llm_utilisateur"] = len(configs)

        offset = 0
        while True:
            with DBConnection().connection as conn_src:
                with conn_src.cursor() as cur_src:
                    cur_src.execute(
                        f"SELECT * FROM audit_log ORDER BY id_audit LIMIT {CHUNK_SIZE} OFFSET {offset}"
                    )
                    chunk = cur_src.fetchall()
            if not chunk:
                break

            with conn_pg.cursor() as cur_pg:
                for row in chunk:
                    cur_pg.execute(
                        """
                        INSERT INTO audit_log (id_audit, date_traitement, id_utilisateur, email_utilisateur, organisation, doc_hash, nom_fichier, statut, nb_pii, types_pii, detecteurs, strategie, methode_detection, mode_degrade, latence_ms, verdict_juge)
                        VALUES (%(id_audit)s, %(date_traitement)s, %(id_utilisateur)s, %(email_utilisateur)s, %(organisation)s, %(doc_hash)s, %(nom_fichier)s, %(statut)s, %(nb_pii)s, %(types_pii)s, %(detecteurs)s, %(strategie)s, %(methode_detection)s, %(mode_degrade)s, %(latence_ms)s, %(verdict_juge)s)
                        """,
                        dict(row),
                    )
            conn_pg.commit()
            offset += len(chunk)
            counts["audit_log"] += len(chunk)

        # Resynchronise les séquences SERIAL après insertion explicite des IDs
        if counts["audit_log"] > 0:
            with conn_pg.cursor() as cur_pg:
                cur_pg.execute(
                    "SELECT setval(pg_get_serial_sequence('audit_log', 'id_audit'), coalesce(max(id_audit), 1)) FROM audit_log;"
                )
            conn_pg.commit()

        return counts
    except Exception as exc:
        conn_pg.rollback()
        logger.error("Échec de la migration des données vers PostgreSQL : %s", exc)
        raise RuntimeError(f"Échec de la migration vers PostgreSQL : {exc}") from exc
    finally:
        conn_pg.close()


def migrate_data_to_sqlite(target_path: Path) -> dict[str, int]:
    """Copie les données de la base active vers la base SQLite cible."""
    counts = {"utilisateur": 0, "configuration_llm_utilisateur": 0, "audit_log": 0}
    init_sql = (DATA_DIR / "init_db.sql").read_text(encoding="utf-8")
    sqlite_init = _sqlite_compatible_sql(init_sql)

    conn_sqlite = sqlite3.connect(str(target_path))
    try:
        with conn_sqlite:
            # Désactive temporairement les clés étrangères pour supprimer les tables dans n'importe quel ordre
            conn_sqlite.execute("PRAGMA foreign_keys = OFF")
            conn_sqlite.execute("DROP TABLE IF EXISTS configuration_llm_utilisateur")
            conn_sqlite.execute("DROP TABLE IF EXISTS audit_log")
            conn_sqlite.execute("DROP TABLE IF EXISTS session_utilisateur")
            conn_sqlite.execute("DROP TABLE IF EXISTS utilisateur")
            conn_sqlite.execute("PRAGMA foreign_keys = ON")
            conn_sqlite.executescript(sqlite_init)

        with DBConnection().connection as conn_src:
            with conn_src.cursor() as cur_src:
                cur_src.execute(
                    "SELECT id_utilisateur, email, mdp_hash, prenom, nom, role, organisation, actif, date_creation, derniere_connexion FROM utilisateur ORDER BY id_utilisateur"
                )
                users = cur_src.fetchall()

        if users:
            with conn_sqlite:
                for u in users:
                    conn_sqlite.execute(
                        """
                        INSERT INTO utilisateur (id_utilisateur, email, mdp_hash, prenom, nom, role, organisation, actif, date_creation, derniere_connexion)
                        VALUES (:id_utilisateur, :email, :mdp_hash, :prenom, :nom, :role, :organisation, :actif, :date_creation, :derniere_connexion)
                        """,
                        dict(u),
                    )
            counts["utilisateur"] = len(users)

        with DBConnection().connection as conn_src:
            with conn_src.cursor() as cur_src:
                cur_src.execute(
                    "SELECT id_config, id_utilisateur, provider, base_url, model, timeout, api_key_encrypted, date_modification FROM configuration_llm_utilisateur ORDER BY id_config"
                )
                configs = cur_src.fetchall()

        if configs:
            with conn_sqlite:
                for c in configs:
                    conn_sqlite.execute(
                        """
                        INSERT INTO configuration_llm_utilisateur (id_config, id_utilisateur, provider, base_url, model, timeout, api_key_encrypted, date_modification)
                        VALUES (:id_config, :id_utilisateur, :provider, :base_url, :model, :timeout, :api_key_encrypted, :date_modification)
                        """,
                        dict(c),
                    )
            counts["configuration_llm_utilisateur"] = len(configs)

        offset = 0
        while True:
            with DBConnection().connection as conn_src:
                with conn_src.cursor() as cur_src:
                    cur_src.execute(
                        f"SELECT * FROM audit_log ORDER BY id_audit LIMIT {CHUNK_SIZE} OFFSET {offset}"
                    )
                    chunk = cur_src.fetchall()
            if not chunk:
                break

            with conn_sqlite:
                for row in chunk:
                    conn_sqlite.execute(
                        """
                        INSERT INTO audit_log (id_audit, date_traitement, id_utilisateur, email_utilisateur, organisation, doc_hash, nom_fichier, statut, nb_pii, types_pii, detecteurs, strategie, methode_detection, mode_degrade, latence_ms, verdict_juge)
                        VALUES (:id_audit, :date_traitement, :id_utilisateur, :email_utilisateur, :organisation, :doc_hash, :nom_fichier, :statut, :nb_pii, :types_pii, :detecteurs, :strategie, :methode_detection, :mode_degrade, :latence_ms, :verdict_juge)
                        """,
                        dict(row),
                    )
            offset += len(chunk)
            counts["audit_log"] += len(chunk)

        return counts
    except Exception as exc:
        logger.error("Échec de la migration vers SQLite cible : %s", exc)
        raise RuntimeError(f"Échec de la migration vers SQLite : {exc}") from exc
    finally:
        conn_sqlite.close()
