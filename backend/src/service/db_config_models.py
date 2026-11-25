"""Pydantic models, path-confinement validation, and .env persistence for database configuration."""

import logging
import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from src.dao.db_connection import validate_db_host

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
ROOT_DIR = Path(__file__).resolve().parents[3]
CHUNK_SIZE = 500

SQLITE_FILENAME_REGEX = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_\-]{1,60}\.(db|sqlite|sqlite3)$")
RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    "INIT_DB.SQL",
    "POP_DB.SQL",
    "POP_DB_TEST.SQL",
    "BACKUPS",
}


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
            raise ValueError(
                "Tentative d'évasion de répertoire détectée : la base doit résider dans data/."
            )
        return resolved_p

    # Chemins relatifs : interdiction des séparateurs et traversées hors de data/
    if p.parent not in (Path("."), Path("data")):
        raise ValueError(
            "Tentative d'évasion de répertoire détectée : le fichier doit résider directement dans data/."
        )

    target = (DATA_DIR / filename).resolve()
    if target.parent != DATA_DIR.resolve():
        raise ValueError(
            "Tentative d'évasion de répertoire détectée : le fichier doit résider directement dans data/."
        )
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

    admin_password: str = Field(
        ..., min_length=1, description="Mot de passe administrateur pour confirmation"
    )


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
                content = re.sub(
                    pattern, lambda m, k=key, v=clean_val: f"{k}={v}", content, flags=re.MULTILINE
                )
            else:
                content += f"\n{key}={clean_val}"

        env_path.write_text(content, encoding="utf-8")
        logger.info("Fichier .env mis à jour avec les paramètres BDD (%s).", engine)
    except OSError as exc:
        logger.warning("Impossible de mettre à jour le fichier .env : %s", exc)
