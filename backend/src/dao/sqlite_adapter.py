import datetime
import logging
import os
import re
import sqlite3
import threading
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parents[3] / "data"


def _sqlite_compatible_sql(sql: str) -> str:
    """Translate the small PostgreSQL-specific subset in the canonical SQL files."""
    return re.sub(r"\bSERIAL\b", "INTEGER", sql, flags=re.IGNORECASE)


class SQLiteCursorAdapter:
    """Adaptateur de curseur SQLite compatible avec l'interface psycopg2 RealDictCursor."""

    def __init__(self, cursor: sqlite3.Cursor) -> None:
        """Wrap a sqlite3 cursor."""
        self._cur = cursor

    def __enter__(self) -> "SQLiteCursorAdapter":
        """Enter the cursor context manager."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Close the underlying SQLite cursor on exit."""
        self._cur.close()

    def execute(self, sql: str, params: dict[str, Any] | None = None) -> "SQLiteCursorAdapter":
        """Execute a PostgreSQL-style query after adapting named placeholders for SQLite."""
        # Conversion du format psycopg2 %(nom)s vers le format SQLite :nom
        sql_adapted = re.sub(r"%\((\w+)\)s", r":\1", sql)
        # Ignorer les instructions spécifiques Postgres de schéma
        if (
            "search_path" in sql_adapted
            or "DROP SCHEMA" in sql_adapted
            or "CREATE SCHEMA" in sql_adapted
        ):
            return self

        try:
            if params is None:
                self._cur.execute(sql_adapted)
            else:
                self._cur.execute(sql_adapted, params)
        except Exception as exc:
            logger.error("Erreur exécution SQLite : %s (SQL: %s)", exc, sql_adapted)
            raise
        return self

    def fetchone(self) -> dict[str, Any] | None:
        """Fetch the next row as a normalized dictionary, or None."""
        row = self._cur.fetchone()
        if row is None:
            return None
        return self._format_row(row)

    def fetchall(self) -> list[dict[str, Any]]:
        """Fetch all remaining rows as normalized dictionaries."""
        rows = self._cur.fetchall()
        return [self._format_row(r) for r in rows]

    @property
    def rowcount(self) -> int:
        """Return the number of rows affected by the last statement."""
        return self._cur.rowcount

    @staticmethod
    def _format_row(row: sqlite3.Row) -> dict[str, Any]:
        """Convert SQLite row values (ISO dates and integer booleans) to Python types."""
        # Restaure les types Python attendus par les DAO (datetime et booléens, stockés en TEXT/INTEGER sous SQLite).
        data = dict(row)
        for key, val in data.items():
            if isinstance(val, str) and (
                "date" in key or "connexion" in key or "traitement" in key
            ):
                try:
                    data[key] = datetime.datetime.fromisoformat(val)
                except (ValueError, Exception) as exc:
                    logger.debug("Valeur de date non ISO pour %s : %s", key, exc)
            elif key == "actif" and isinstance(val, int):
                data[key] = bool(val)
        return data


class SQLiteConnectionAdapter:
    """Connexion SQLite adaptative avec support des transactions et context managers."""

    def __init__(self, db_path: Path, seed: bool | None = None) -> None:
        """Open a thread-safe SQLite connection and initialize schema if needed."""
        self._db_path = db_path
        self._lock = threading.Lock()
        # check_same_thread=False permet l'accès depuis les threads FastAPI (asyncio.to_thread) sous verrou explicite.
        self._conn = sqlite3.connect(
            str(db_path),
            check_same_thread=False,
            autocommit=True,
            timeout=15.0,
        )
        self._conn.row_factory = sqlite3.Row
        should_seed = (
            seed
            if seed is not None
            else (os.getenv("SEED_DEMO_DATA", "").lower() in ("1", "true", "yes"))
        )
        self._init_database(seed=should_seed)

    def _init_database(self, seed: bool = False) -> None:
        """Initialize SQLite from the shared schema and optionally seed SQL files."""
        with self._conn:
            self._conn.execute("PRAGMA foreign_keys = ON")
            schema_sql = (DATA_DIR / "init_db.sql").read_text(encoding="utf-8")
            self._conn.executescript(_sqlite_compatible_sql(schema_sql))
            cur = self._conn.cursor()
            cur.execute("SELECT COUNT(*) FROM utilisateur")
            count = cur.fetchone()[0]
            if count == 0 and seed:
                seed_sql = (DATA_DIR / "pop_db.sql").read_text(encoding="utf-8")
                self._conn.executescript(_sqlite_compatible_sql(seed_sql))
                logger.info("Base SQLite initialisée depuis data/init_db.sql et data/pop_db.sql.")

    def reset_database(self, seed: bool = False) -> bool:
        """Réinitialise la base SQLite avec un schéma vierge (sans réinjecter les comptes démo)."""
        with self._conn:
            self._conn.execute("PRAGMA foreign_keys = OFF")
            self._conn.execute("DROP TABLE IF EXISTS configuration_llm_utilisateur")
            self._conn.execute("DROP TABLE IF EXISTS audit_log")
            self._conn.execute("DROP TABLE IF EXISTS session_utilisateur")
            self._conn.execute("DROP TABLE IF EXISTS utilisateur")
            self._conn.execute("PRAGMA foreign_keys = ON")
            self._init_database(seed=seed)
        return True

    def __enter__(self) -> "SQLiteConnectionAdapter":
        """Acquire the connection lock on context entry."""
        self._lock.acquire()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Commit or roll back the transaction and release the lock."""
        try:
            if exc_type is not None:
                self._conn.rollback()
            else:
                self._conn.commit()
        finally:
            self._lock.release()

    def cursor(self) -> SQLiteCursorAdapter:
        """Return a new SQLiteCursorAdapter."""
        return SQLiteCursorAdapter(self._conn.cursor())

    def commit(self) -> None:
        """Commit the current SQLite transaction."""
        self._conn.commit()

    def rollback(self) -> None:
        """Roll back the current SQLite transaction."""
        self._conn.rollback()

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        self._conn.close()
