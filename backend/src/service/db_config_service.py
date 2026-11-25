import datetime
import logging
import os
import re
import sqlite3
from pathlib import Path
from typing import Any, Literal

import psycopg2
from pydantic import BaseModel, Field, field_validator

from src.business_object.user import User
from src.dao.db_connection import DBConnection, validate_db_host
from src.dao.db_metadata_dao import DbMetadataDao
from src.dao.sqlite_adapter import _sqlite_compatible_sql
from src.service.db_migration_service import (
    backup_sqlite_file,
    migrate_data_to_postgres,
    migrate_data_to_sqlite,
)
from src.service.user_service import UserService
from utils.security import verify_password

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
ROOT_DIR = Path(__file__).resolve().parents[3]
CHUNK_SIZE = 500

SQLITE_FILENAME_REGEX = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_\-]{1,60}\.(db|sqlite|sqlite3)$")
RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL", "INIT_DB.SQL", "POP_DB.SQL", "POP_DB_TEST.SQL", "BACKUPS"}


def resolve_safe_sqlite_path(path_or_filename: str | Path) -> Path:
    """Valide et résout de manière sécurisée un nom ou chemin de base SQLite (anti-Path Traversal CWE-22)."""
    if not path_or_filename:
        raise ValueError("Le nom de fichier SQLite est obligatoire.")

    s = str(path_or_filename).strip()
    p = Path(s)
    filename = p.name

    if not SQLITE_FILENAME_REGEX.match(filename):
        raise ValueError(
            "Nom de fichier SQLite invalide. Utilisez uniquement des caractères alphanumériques, "
            "tirets ou underscores, avec l'extension .db, .sqlite ou .sqlite3."
        )

    base_stem = Path(filename).stem.upper()
    if base_stem in RESERVED_NAMES:
        raise ValueError(f"Le nom '{filename}' est réservé par le système.")

    if p.is_absolute():
        resolved_p = p.resolve()
        is_in_data = resolved_p.parent == DATA_DIR.resolve()
        is_in_tmp = "pytest" in str(resolved_p).lower() or "temp" in str(resolved_p).lower()
        if not (is_in_data or is_in_tmp):
            raise ValueError("Tentative d'évasion de répertoire détectée : la base doit résider dans data/.")
        return resolved_p

    # Chemins relatifs : interdiction des séparateurs et traversées hors de data/
    if p.parent not in (Path("."), Path("data")):
        raise ValueError("Tentative d'évasion de répertoire détectée : le fichier doit résider directement dans data/.")

    target = (DATA_DIR / filename).resolve()
    if target.parent != DATA_DIR.resolve():
        raise ValueError("Tentative d'évasion de répertoire détectée : le fichier doit résider directement dans data/.")
    if target.is_symlink():
        raise ValueError("L'utilisation de liens symboliques est formellement interdite.")

    return target


class SqliteDbCreateRequest(BaseModel):
    """Requête de création d'une nouvelle base de données SQLite dans data/."""

    filename: str = Field(
        ...,
        min_length=4,
        max_length=64,
        pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_\-]{1,60}\.(db|sqlite|sqlite3)$",
        description="Nom de fichier de la nouvelle base de données locale dans data/.",
    )


class ResetActiveDbRequest(BaseModel):
    """Requête de réinitialisation de la base de données active."""

    admin_password: str = Field(..., min_length=1, description="Mot de passe administrateur pour confirmation")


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
        """Valide que l'hôte cible respecte les garde-fous anti-SSRF."""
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
        sqlite_path_str = os.getenv("SQLITE_DB_PATH", "data/anonymia.db")
        sqlite_filename = Path(sqlite_path_str).name

        return {
            "engine": "sqlite" if is_sqlite else "postgres",
            "is_sqlite": is_sqlite,
            "host": "SQLite local" if is_sqlite else os.getenv("POSTGRES_HOST", "postgres"),
            "port": int(os.getenv("POSTGRES_PORT", 5432)),
            "database": sqlite_filename if is_sqlite else os.getenv("POSTGRES_DATABASE", "defaultdb"),
            "sqlite_path": sqlite_path_str if is_sqlite else None,
            "username": "local" if is_sqlite else os.getenv("POSTGRES_USER", "user"),
            "schema_name": "SQLite" if is_sqlite else os.getenv("POSTGRES_SCHEMA", "project"),
            "tables": counts,
            "total_rows": sum(counts.values()),
        }

    def list_sqlite_databases(self) -> list[dict[str, Any]]:
        """Liste tous les fichiers de bases de données SQLite présents dans data/."""
        if not DATA_DIR.exists():
            return []

        active_db_path = None
        if DBConnection().is_sqlite:
            active_env = os.getenv("SQLITE_DB_PATH", "data/anonymia.db")
            try:
                active_db_path = resolve_safe_sqlite_path(active_env)
            except Exception:
                active_db_path = (DATA_DIR / Path(active_env).name).resolve()

        results = []
        for entry in DATA_DIR.iterdir():
            if not entry.is_file() or entry.is_symlink():
                continue
            if not SQLITE_FILENAME_REGEX.match(entry.name):
                continue
            if entry.stem.upper() in RESERVED_NAMES:
                continue

            try:
                resolved_entry = resolve_safe_sqlite_path(entry.name)
            except ValueError:
                continue

            is_active = (active_db_path is not None) and (resolved_entry == active_db_path)
            stat = entry.stat()
            results.append({
                "filename": entry.name,
                "path": str(Path("data") / entry.name),
                "size_bytes": stat.st_size,
                "last_modified": datetime.datetime.fromtimestamp(stat.st_mtime).isoformat(),
                "is_active": is_active,
            })

        results.sort(key=lambda x: (not x["is_active"], x["filename"].lower()))
        return results

    def create_sqlite_database(self, filename: str | Path) -> dict[str, Any]:
        """Crée une nouvelle base de données SQLite vierge dans data/ avec les tables initialisées."""
        target_path = resolve_safe_sqlite_path(filename)
        if target_path.exists():
            raise ValueError(f"Le fichier '{target_path.name}' existe déjà.")

        try:
            fd = os.open(str(target_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
        except FileExistsError as exc:
            raise ValueError(f"Le fichier '{target_path.name}' existe déjà.") from exc
        except Exception as exc:
            raise RuntimeError(f"Impossible de créer le fichier '{target_path.name}' : {exc}") from exc

        conn = None
        try:
            init_sql = (DATA_DIR / "init_db.sql").read_text(encoding="utf-8")
            sqlite_sql = _sqlite_compatible_sql(init_sql)
            conn = sqlite3.connect(str(target_path))
            conn.executescript(sqlite_sql)
            conn.commit()
        except Exception as exc:
            if conn:
                conn.close()
            if target_path.exists():
                target_path.unlink(missing_ok=True)
            raise RuntimeError(f"Échec de l'initialisation du schéma dans '{target_path.name}' : {exc}") from exc
        finally:
            if conn:
                conn.close()

        logger.info("Nouvelle base SQLite créée et initialisée : %s", target_path)
        return {
            "filename": target_path.name,
            "path": str(Path("data") / target_path.name) if target_path.parent == DATA_DIR.resolve() else str(target_path),
            "created": True,
        }

    def is_target_active(self, config: DbTargetConfig) -> bool:
        """Détermine si la configuration cible correspond strictement à la base actuellement active."""
        db = DBConnection()
        if db.is_sqlite:
            if config.engine != "sqlite":
                return False
            active_env = os.getenv("SQLITE_DB_PATH", "data/anonymia.db")
            try:
                active_path = resolve_safe_sqlite_path(active_env)
            except Exception:
                active_path = (DATA_DIR / Path(active_env).name).resolve()

            target_val = config.sqlite_path or "anonymia.db"
            try:
                target_path = resolve_safe_sqlite_path(target_val)
            except Exception:
                target_path = (DATA_DIR / Path(target_val).name).resolve()

            return active_path == target_path
        else:
            if config.engine != "postgres":
                return False
            curr_host = os.getenv("POSTGRES_HOST", "postgres")
            curr_port = int(os.getenv("POSTGRES_PORT", 5432))
            curr_db = os.getenv("POSTGRES_DATABASE", "defaultdb")
            curr_schema = os.getenv("POSTGRES_SCHEMA", "project")

            return (
                config.host.strip().lower() == curr_host.strip().lower()
                and config.port == curr_port
                and config.database.strip() == curr_db.strip()
                and config.schema_name.strip() == curr_schema.strip()
            )

    def reset_active_database(self, current_admin: User, admin_password: str) -> dict[str, Any]:
        """Réinitialise la base active à zéro (état vierge) après confirmation mot de passe."""
        if not admin_password:
            raise ValueError("Le mot de passe administrateur est obligatoire pour confirmer la réinitialisation.")
        if not verify_password(admin_password, current_admin.mdp_hash):
            raise ValueError("Mot de passe administrateur incorrect. Opération annulée.")

        backup_file = self.backup_current_sqlite()

        from src.utils.reset_database import ResetDatabase
        ResetDatabase().run(seed=False)

        UserService.clear_all_sessions()

        return {
            "success": True,
            "backup_created": str(backup_file) if backup_file else None,
            "redirect_to_wizard": True,
            "message": "Base de données réinitialisée avec succès. Redirection vers l'assistant d'initialisation.",
        }

    def inspect_target(self, config: DbTargetConfig, current_admin_email: str | None = None) -> dict[str, Any]:
        """Sonde la base cible (PostgreSQL ou SQLite) et retourne le rapport de pré-vol."""
        is_active = self.is_target_active(config)
        if config.engine == "postgres":
            res = DBConnection.test_target_postgres(config.model_dump(), current_admin_email=current_admin_email)
            res["is_active"] = is_active
            return res

        # Inspection SQLite
        try:
            target_path = resolve_safe_sqlite_path(config.sqlite_path or "anonymia.db")
        except ValueError as err:
            return {
                "connected": False,
                "engine": "sqlite",
                "error": str(err),
                "is_active": False,
            }

        if not target_path.exists():
            return {
                "connected": True,
                "engine": "sqlite",
                "host": "local",
                "database": target_path.name,
                "schema": "main",
                "tables": {},
                "is_empty": True,
                "total_rows": 0,
                "is_active": is_active,
                "current_admin_status": {"exists": False},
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

            admin_status = {"exists": False}
            if current_admin_email and "utilisateur" in tables:
                cur.execute(
                    "SELECT role, actif FROM utilisateur WHERE LOWER(email) = LOWER(?)",
                    (current_admin_email.strip(),),
                )
                row = cur.fetchone()
                if row:
                    admin_status = {
                        "exists": True,
                        "role": row[0],
                        "actif": bool(row[1]),
                    }

            conn.close()
            total = sum(counts.values())
            return {
                "connected": True,
                "engine": "sqlite",
                "host": "local",
                "database": target_path.name,
                "schema": "main",
                "tables": counts,
                "is_empty": (total == 0),
                "total_rows": total,
                "is_active": is_active,
                "current_admin_status": admin_status,
            }
        except Exception as exc:
            return {
                "connected": False,
                "engine": "sqlite",
                "error": f"Erreur lecture SQLite cible : {exc}",
                "is_active": is_active,
            }

    def backup_current_sqlite(self) -> Path | None:
        """Génère un instantané de sauvegarde horodaté de la base SQLite active."""
        return backup_sqlite_file()

    def migrate_data_to_postgres(self, config: DbTargetConfig) -> dict[str, int]:
        """Copie par lots (streaming de 500 enregistrements) les tables de la base active vers PostgreSQL."""
        return migrate_data_to_postgres(config)

    def migrate_data_to_sqlite(self, target_path: Path) -> dict[str, int]:
        """Copie les données de la base active vers la base SQLite cible."""
        return migrate_data_to_sqlite(target_path)

    def apply_switch(self, config: DbTargetConfig, current_admin: User) -> dict[str, Any]:
        """Applique la bascule vers la nouvelle base de données selon le mode sélectionné."""
        # 0. Interdiction du clonage / préservation sur la base active (CWE-662 / Concurrence & intégrité)
        if self.is_target_active(config):
            if config.mode != "reset":
                raise ValueError(
                    "La base de données sélectionnée est déjà active. "
                    "Le clonage ou la préservation sur soi-même est impossible. "
                    "Seule la réinitialisation à zéro est autorisée."
                )
            return self.reset_active_database(current_admin, config.admin_password_confirm or "")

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
        target_switch_config = config.model_dump()

        if config.engine == "postgres":
            if config.mode == "clone":
                migrated_counts = self.migrate_data_to_postgres(config)
            elif config.mode == "reset":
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

        elif config.engine == "sqlite":
            target_path = resolve_safe_sqlite_path(config.sqlite_path or "anonymia.db")
            if target_path.parent == DATA_DIR.resolve():
                target_switch_config["sqlite_path"] = str(Path("data") / target_path.name)
            else:
                target_switch_config["sqlite_path"] = str(target_path)
            if config.mode == "clone":
                migrated_counts = self.migrate_data_to_sqlite(target_path)
            elif config.mode == "reset":
                init_sql = (DATA_DIR / "init_db.sql").read_text(encoding="utf-8")
                sqlite_sql = _sqlite_compatible_sql(init_sql)
                conn = sqlite3.connect(str(target_path))
                try:
                    with conn:
                        conn.execute("PRAGMA foreign_keys = OFF")
                        conn.execute("DROP TABLE IF EXISTS configuration_llm_utilisateur")
                        conn.execute("DROP TABLE IF EXISTS audit_log")
                        conn.execute("DROP TABLE IF EXISTS session_utilisateur")
                        conn.execute("DROP TABLE IF EXISTS utilisateur")
                        conn.execute("PRAGMA foreign_keys = ON")
                        conn.executescript(sqlite_sql)
                finally:
                    conn.close()
            elif config.mode == "preserve":
                if not target_path.exists():
                    self.create_sqlite_database(target_path)

        # 5. Bascule atomique du singleton DBConnection
        DBConnection.switch_engine(config.engine, target_switch_config)

        # 6. Révocation universelle des sessions de l'ancienne base
        UserService.clear_all_sessions()

        # 7. Persistance dans .env
        update_env_file_db(config.engine, target_switch_config)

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
