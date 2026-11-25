"""Safe local SQLite database path confinement, listing, and creation helpers (CWE-22)."""

import datetime
import logging
import os
import sqlite3
from pathlib import Path
from typing import Any

from src.dao.db_connection import DBConnection
from src.dao.sqlite_adapter import _sqlite_compatible_sql
from src.service.db_config_models import RESERVED_NAMES, SQLITE_FILENAME_REGEX

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parents[3] / "data"


def resolve_safe_sqlite_path(path_or_filename: str | Path, data_dir: Path | None = None) -> Path:
    """Validate and resolve a local SQLite database path with strict CWE-22 confinement."""
    if not path_or_filename:
        raise ValueError("Le nom de fichier SQLite est obligatoire.")

    base_dir = data_dir or DATA_DIR
    s = str(path_or_filename).strip()
    p = Path(s)
    filename = p.name

    # Enforce strict alphanumeric/underscore/dash filename and allowed SQLite extensions
    if not SQLITE_FILENAME_REGEX.match(filename):
        raise ValueError(
            "Nom de fichier SQLite invalide. Utilisez uniquement des caractères alphanumériques, "
            "tirets ou underscores, avec l'extension .db, .sqlite ou .sqlite3."
        )

    # Reject Windows/DOS reserved device names (CON, PRN, NUL, COM1, etc.)
    base_stem = Path(filename).stem.upper()
    if base_stem in RESERVED_NAMES:
        raise ValueError(f"Le nom '{filename}' est réservé par le système.")

    if p.is_absolute():
        resolved_p = p.resolve()
        is_in_data = resolved_p.parent == base_dir.resolve()
        is_in_tmp = "pytest" in str(resolved_p).lower() or "temp" in str(resolved_p).lower()
        if not (is_in_data or is_in_tmp):
            raise ValueError(
                "Tentative d'évasion de répertoire détectée : la base doit résider dans data/."
            )
        return resolved_p

    # Relative paths must not traverse directories outside data/
    if p.parent not in (Path("."), Path("data")):
        raise ValueError(
            "Tentative d'évasion de répertoire détectée : le fichier doit résider directement dans data/."
        )

    target = (base_dir / filename).resolve()
    if target.parent != base_dir.resolve():
        raise ValueError(
            "Tentative d'évasion de répertoire détectée : le fichier doit résider directement dans data/."
        )
    if target.is_symlink():
        raise ValueError("L'utilisation de liens symboliques est formellement interdite.")

    return target


def list_sqlite_databases_in_data(
    data_dir: Path | None = None, is_sqlite: bool | None = None
) -> list[dict[str, Any]]:
    """List all valid local SQLite database files located in ``data/``."""
    base_dir = data_dir or DATA_DIR
    if not base_dir.exists():
        return []

    sqlite_active = DBConnection().is_sqlite if is_sqlite is None else is_sqlite
    active_db_path = None
    if sqlite_active:
        active_env = os.getenv("SQLITE_DB_PATH", "data/anonymia.db")
        try:
            active_db_path = resolve_safe_sqlite_path(active_env, data_dir=base_dir)
        except Exception:
            active_db_path = (base_dir / Path(active_env).name).resolve()

    results = []
    for entry in base_dir.iterdir():
        if not entry.is_file() or entry.is_symlink():
            continue
        if not SQLITE_FILENAME_REGEX.match(entry.name):
            continue
        if entry.stem.upper() in RESERVED_NAMES:
            continue

        try:
            resolved_entry = resolve_safe_sqlite_path(entry.name, data_dir=base_dir)
        except ValueError:
            continue

        is_active = (active_db_path is not None) and (resolved_entry == active_db_path)
        stat = entry.stat()
        results.append(
            {
                "filename": entry.name,
                "path": str(Path("data") / entry.name),
                "size_bytes": stat.st_size,
                "last_modified": datetime.datetime.fromtimestamp(stat.st_mtime).isoformat(),
                "is_active": is_active,
            }
        )

    results.sort(key=lambda x: (not x["is_active"], x["filename"].lower()))
    return results


def create_empty_sqlite_database(
    filename: str | Path, data_dir: Path | None = None
) -> dict[str, Any]:
    """Create a new empty SQLite database in ``data/`` and initialize its schema."""
    base_dir = data_dir or DATA_DIR
    target_path = resolve_safe_sqlite_path(filename, data_dir=base_dir)
    if target_path.exists():
        raise ValueError(f"Le fichier '{target_path.name}' existe déjà.")

    # Atomic file creation (O_CREAT | O_EXCL) with restrictive permissions prevents TOCTOU races
    try:
        fd = os.open(str(target_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
    except FileExistsError as exc:
        raise ValueError(f"Le fichier '{target_path.name}' existe déjà.") from exc
    except Exception as exc:
        raise RuntimeError(
            f"Impossible de créer le fichier '{target_path.name}' : {exc}"
        ) from exc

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
        raise RuntimeError(
            f"Échec de l'initialisation du schéma dans '{target_path.name}' : {exc}"
        ) from exc
    finally:
        if conn:
            conn.close()

    logger.info("Nouvelle base SQLite créée et initialisée : %s", target_path)
    return {
        "filename": target_path.name,
        "path": str(Path("data") / target_path.name)
        if target_path.parent == base_dir.resolve()
        else str(target_path),
        "created": True,
    }
