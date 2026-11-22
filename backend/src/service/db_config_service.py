import datetime
import logging
import os
import re
import shutil
import sqlite3
from pathlib import Path
from typing import Any, Literal

import psycopg2
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, Field, field_validator

from src.business_object.user import User
from src.dao.db_connection import DBConnection, validate_db_host
from src.dao.db_metadata_dao import DbMetadataDao
from src.dao.sqlite_adapter import _sqlite_compatible_sql
from src.service.user_service import UserService
from utils.security import verify_password

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
ROOT_DIR = Path(__file__).resolve().parents[3]
CHUNK_SIZE = 500


class DbTargetConfig(BaseModel):
    """Configuration de la base de données cible pour inspection ou basculement."""

    engine: Literal["sqlite", "postgres"] = "postgres"
    host: str = Field(default="localhost", max_length=253)
    port: int = Field(default=5432, ge=1, le=65535)
    database: str = Field(default="anonymia", pattern=r"^[a-zA-Z0-9_]{1,63}$")
    username: str = Field(default="postgres", pattern=r"^[a-zA-Z0-9_]{1,63}$")
    password: str = Field(default="", max_length=256)
    schema_name: str = Field(default="project", pattern=r"^[a-zA-Z0-9_]{1,63}$")
    sslmode: Literal["require", "prefer", "disable"] = "prefer"
    mode: Literal["preserve", "clone", "reset"] = "preserve"
    admin_password_confirm: str | None = None
    sqlite_path: str | None = None

    @field_validator("host")
    @classmethod
    def validate_host_security(cls, v: str) -> str:
        validate_db_host(v)
        return v


def update_env_file_db(engine: str, config: dict[str, Any]) -> None:
    """Met à jour les variables de base de données dans le fichier .env si présent."""
    env_path = ROOT_DIR / ".env"
    if not env_path.exists():
        return

    try:
        content = env_path.read_text(encoding="utf-8")
        updates: dict[str, str] = {}
        if engine == "postgres":
            updates["POSTGRES_HOST"] = str(config.get("host", ""))
            updates["POSTGRES_PORT"] = str(config.get("port", 5432))
            updates["POSTGRES_DATABASE"] = str(config.get("database", "defaultdb"))
            updates["POSTGRES_USER"] = str(config.get("username", "user"))
            updates["POSTGRES_PASSWORD"] = str(config.get("password", ""))
            updates["POSTGRES_SCHEMA"] = str(config.get("schema_name", "project"))
        else:
            updates["POSTGRES_HOST"] = ""
            if config.get("sqlite_path"):
                updates["SQLITE_DB_PATH"] = str(config.get("sqlite_path"))

        for key, val in updates.items():
            pattern = rf"^({key}\s*=.*)$"
            clean_val = str(val).replace("\\", "/")
            if re.search(pattern, content, flags=re.MULTILINE):
                content = re.sub(pattern, lambda m, k=key, v=clean_val: f"{k}={v}", content, flags=re.MULTILINE)
            else:
                content += f"\n{key}={clean_val}"

        env_path.write_text(content, encoding="utf-8")
        logger.info("Fichier .env mis à jour avec les paramètres BDD (%s).", engine)
    except Exception as exc:
        logger.warning("Impossible de mettre à jour le fichier .env : %s", exc)


class DbConfigService:
    """Service d'administration pour l'inspection, le test et la bascule dynamique du moteur BDD."""

    def __init__(self, metadata_dao: DbMetadataDao | None = None) -> None:
        self.metadata_dao = metadata_dao if metadata_dao is not None else DbMetadataDao()

    def get_current_status(self) -> dict[str, Any]:
        """Retourne les métadonnées et le statut en temps réel du moteur de données actif."""
        db = DBConnection()
        is_sqlite = db.is_sqlite
        counts = self.metadata_dao.get_database_info().get("tables", {})

        return {
            "engine": "sqlite" if is_sqlite else "postgres",
            "is_sqlite": is_sqlite,
            "host": "SQLite local" if is_sqlite else os.getenv("POSTGRES_HOST", "postgres"),
            "port": int(os.getenv("POSTGRES_PORT", 5432)),
            "database": str(os.getenv("SQLITE_DB_PATH", "data/anonymia.db")) if is_sqlite else os.getenv("POSTGRES_DATABASE", "defaultdb"),
            "username": "local" if is_sqlite else os.getenv("POSTGRES_USER", "user"),
            "schema_name": "SQLite" if is_sqlite else os.getenv("POSTGRES_SCHEMA", "project"),
            "tables": counts,
            "total_rows": sum(counts.values()),
        }

    def inspect_target(self, config: DbTargetConfig) -> dict[str, Any]:
        """Sonde la base cible (PostgreSQL ou SQLite) et retourne le rapport de pré-vol."""
        if config.engine == "postgres":
            return DBConnection.test_target_postgres(config.model_dump())

        # Inspection SQLite
        target_path = Path(config.sqlite_path or (DATA_DIR / "anonymia.db"))
        if not target_path.exists():
            return {
                "connected": True,
                "engine": "sqlite",
                "host": "local",
                "database": str(target_path),
                "schema": "main",
                "tables": {},
                "is_empty": True,
                "total_rows": 0,
            }

        try:
            conn = sqlite3.connect(str(target_path))
            cur = conn.cursor()
            cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = {r[0] for r in cur.fetchall()}
            counts = {}
            for t in ("utilisateur", "audit_log", "configuration_llm_utilisateur", "session_utilisateur"):
                if t in tables:
                    cur.execute(f"SELECT COUNT(*) FROM {t}")
                    counts[t] = cur.fetchone()[0]
                else:
                    counts[t] = 0
            conn.close()
            total = sum(counts.values())
            return {
                "connected": True,
                "engine": "sqlite",
                "host": "local",
                "database": str(target_path),
                "schema": "main",
                "tables": counts,
                "is_empty": (total == 0),
                "total_rows": total,
            }
        except Exception as exc:
            return {
                "connected": False,
                "engine": "sqlite",
                "error": f"Erreur lecture SQLite cible : {exc}",
            }

    def backup_current_sqlite(self) -> Path | None:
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

    def migrate_data_to_postgres(self, config: DbTargetConfig) -> dict[str, int]:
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
            # 1. Initialiser le schéma cible
            with conn_pg.cursor() as cur_pg:
                init_sql = (DATA_DIR / "init_db.sql").read_text(encoding="utf-8")
                cur_pg.execute(init_sql)
                # Vider les tables cibles pour un clonage propre
                cur_pg.execute("TRUNCATE TABLE session_utilisateur, audit_log, configuration_llm_utilisateur, utilisateur RESTART IDENTITY CASCADE;")
            conn_pg.commit()

            # 2. Copier table 'utilisateur'
            with DBConnection().connection as conn_src:
                with conn_src.cursor() as cur_src:
                    cur_src.execute("SELECT id_utilisateur, email, mdp_hash, prenom, nom, role, organisation, actif, date_creation, derniere_connexion FROM utilisateur ORDER BY id_utilisateur")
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
                    # Mettre à jour la séquence Postgres
                    cur_pg.execute("SELECT setval(pg_get_serial_sequence('utilisateur', 'id_utilisateur'), coalesce(max(id_utilisateur), 1)) FROM utilisateur;")
                conn_pg.commit()
                counts["utilisateur"] = len(users)

            # 3. Copier table 'configuration_llm_utilisateur'
            with DBConnection().connection as conn_src:
                with conn_src.cursor() as cur_src:
                    cur_src.execute("SELECT id_config, id_utilisateur, provider, base_url, model, timeout, api_key_encrypted, date_modification FROM configuration_llm_utilisateur ORDER BY id_config")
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
                    cur_pg.execute("SELECT setval(pg_get_serial_sequence('configuration_llm_utilisateur', 'id_config'), coalesce(max(id_config), 1)) FROM configuration_llm_utilisateur;")
                conn_pg.commit()
                counts["configuration_llm_utilisateur"] = len(configs)

            # 4. Copier table 'audit_log' par lots de CHUNK_SIZE
            offset = 0
            while True:
                with DBConnection().connection as conn_src:
                    with conn_src.cursor() as cur_src:
                        cur_src.execute(f"SELECT * FROM audit_log ORDER BY id_audit LIMIT {CHUNK_SIZE} OFFSET {offset}")
                        chunk = cur_src.fetchall()
                if not chunk:
                    break

                with conn_pg.cursor() as cur_pg:
                    for row in chunk:
                        d = dict(row)
                        cur_pg.execute(
                            """
                            INSERT INTO audit_log (id_audit, date_traitement, id_utilisateur, email_utilisateur, organisation, doc_hash, nom_fichier, statut, nb_pii, types_pii, detecteurs, strategie, methode_detection, mode_degrade, latence_ms, verdict_juge)
                            VALUES (%(id_audit)s, %(date_traitement)s, %(id_utilisateur)s, %(email_utilisateur)s, %(organisation)s, %(doc_hash)s, %(nom_fichier)s, %(statut)s, %(nb_pii)s, %(types_pii)s, %(detecteurs)s, %(strategie)s, %(methode_detection)s, %(mode_degrade)s, %(latence_ms)s, %(verdict_juge)s)
                            """,
                            d,
                        )
                conn_pg.commit()
                offset += len(chunk)
                counts["audit_log"] += len(chunk)

            if counts["audit_log"] > 0:
                with conn_pg.cursor() as cur_pg:
                    cur_pg.execute("SELECT setval(pg_get_serial_sequence('audit_log', 'id_audit'), coalesce(max(id_audit), 1)) FROM audit_log;")
                conn_pg.commit()

            return counts
        except Exception as exc:
            conn_pg.rollback()
            logger.error("Échec de la migration des données vers PostgreSQL : %s", exc)
            raise RuntimeError(f"Échec de la migration vers PostgreSQL : {exc}") from exc
        finally:
            conn_pg.close()

    def apply_switch(self, config: DbTargetConfig, current_admin: User) -> dict[str, Any]:
        """Applique la bascule vers la nouvelle base de données selon le mode sélectionné."""
        # 1. Exigence de mot de passe administrateur pour les opérations destructives
        if config.mode in ("clone", "reset"):
            if not config.admin_password_confirm:
                raise ValueError("La confirmation par mot de passe administrateur est requise pour cette opération.")
            if not verify_password(config.admin_password_confirm, current_admin.mdp_hash):
                raise ValueError("Mot de passe administrateur incorrect. Opération annulée.")

        # 2. Vérification de connectivité préalable
        preflight = self.inspect_target(config)
        if not preflight.get("connected"):
            raise ValueError(preflight.get("error") or "La base cible est injoignable.")

        # 3. Sauvegarde de secours de la base SQLite active
        backup_path = self.backup_current_sqlite()

        # 4. Préparation de la cible selon le mode
        migrated_counts: dict[str, int] = {}
        if config.engine == "postgres":
            if config.mode == "clone":
                migrated_counts = self.migrate_data_to_postgres(config)
            elif config.mode == "reset":
                # Réinitialiser la cible avec init_db.sql à 0 utilisateur
                conn_pg = psycopg2.connect(
                    host=config.host,
                    port=config.port,
                    database=config.database,
                    user=config.username,
                    password=config.password,
                    sslmode=config.sslmode,
                    connect_timeout=5,
                    options=f"-c search_path={config.schema_name}",
                )
                try:
                    with conn_pg.cursor() as cur:
                        init_sql = (DATA_DIR / "init_db.sql").read_text(encoding="utf-8")
                        cur.execute(f"DROP SCHEMA IF EXISTS {config.schema_name} CASCADE; CREATE SCHEMA {config.schema_name};")
                        cur.execute(init_sql)
                    conn_pg.commit()
                finally:
                    conn_pg.close()
            elif config.mode == "preserve":
                # Vérifier si les tables existent, sinon créer les tables
                conn_pg = psycopg2.connect(
                    host=config.host,
                    port=config.port,
                    database=config.database,
                    user=config.username,
                    password=config.password,
                    sslmode=config.sslmode,
                    connect_timeout=5,
                    options=f"-c search_path={config.schema_name}",
                )
                try:
                    with conn_pg.cursor() as cur:
                        init_sql = (DATA_DIR / "init_db.sql").read_text(encoding="utf-8")
                        cur.execute(f"CREATE SCHEMA IF NOT EXISTS {config.schema_name};")
                        cur.execute(init_sql)
                    conn_pg.commit()
                finally:
                    conn_pg.close()

        # 5. Bascule atomique du singleton DBConnection
        DBConnection.switch_engine(config.engine, config.model_dump())

        # 6. Révocation universelle des sessions de l'ancienne base
        UserService.clear_all_sessions()

        # 7. Persistance dans .env
        update_env_file_db(config.engine, config.model_dump())

        # 8. Bilan de bascule
        redirect_to_wizard = (config.mode == "reset") or (config.mode == "preserve" and preflight.get("is_empty", False))

        return {
            "success": True,
            "engine": config.engine,
            "mode": config.mode,
            "backup_created": str(backup_path) if backup_path else None,
            "migrated_counts": migrated_counts,
            "redirect_to_wizard": redirect_to_wizard,
            "message": (
                "Bascule vers la base effectuée avec succès. Redirection vers l'assistant d'initialisation requise."
                if redirect_to_wizard
                else "Bascule vers la base effectuée avec succès."
            ),
        }
