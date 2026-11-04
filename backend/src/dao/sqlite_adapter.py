import datetime
import logging
import re
import sqlite3
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

SQLITE_INIT_SCHEMA = """
CREATE TABLE IF NOT EXISTS utilisateur (
    id_utilisateur      INTEGER PRIMARY KEY AUTOINCREMENT,
    email               TEXT UNIQUE NOT NULL,
    mdp_hash            TEXT NOT NULL,
    prenom              TEXT NOT NULL DEFAULT '',
    nom                 TEXT NOT NULL DEFAULT '',
    role                TEXT NOT NULL DEFAULT 'utilisateur',
    organisation        TEXT NOT NULL DEFAULT '',
    actif               BOOLEAN NOT NULL DEFAULT 1,
    date_creation       TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    derniere_connexion  TIMESTAMP
);


CREATE TABLE IF NOT EXISTS configuration_llm_utilisateur (
    id_config           INTEGER PRIMARY KEY AUTOINCREMENT,
    id_utilisateur      INTEGER UNIQUE NOT NULL REFERENCES utilisateur(id_utilisateur) ON DELETE CASCADE,
    provider            TEXT NOT NULL DEFAULT 'Ollama (local)',
    base_url            TEXT NOT NULL,
    model               TEXT NOT NULL,
    timeout             REAL NOT NULL DEFAULT 30.0,
    api_key_encrypted   TEXT,
    date_modification   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS audit_log (
    id_audit           INTEGER PRIMARY KEY AUTOINCREMENT,
    date_traitement    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    id_utilisateur     INTEGER,
    email_utilisateur  TEXT,
    organisation       TEXT DEFAULT '',
    doc_hash           TEXT NOT NULL,
    nom_fichier        TEXT DEFAULT 'document.txt',
    statut             TEXT NOT NULL DEFAULT 'Succes',
    nb_pii             INTEGER NOT NULL DEFAULT 0,
    types_pii          TEXT DEFAULT '',
    detecteurs         TEXT DEFAULT '',
    strategie          TEXT DEFAULT 'masking',
    methode_detection  TEXT DEFAULT 'hybrid',
    mode_degrade       BOOLEAN NOT NULL DEFAULT 0,
    latence_ms         INTEGER DEFAULT 0
);
"""

SQLITE_POP_DATA = [
    (
        "admin@anonymia.ensai.fr",
        "240be518fabd2724ddb6f04eeb1da5967448d7e831c08c8fa822809f74c720a9",
        "Admin", "Principal", "administrateur", "DSI ENSAI", 1,
    ),
    (
        "superviseur.dpo@ensai.fr",
        "4e4c56e4a15f89f05c2f4c72613da2a18c9665d4f0d6acce16415eb06f9be776",
        "Alexandre", "Durand", "superviseur", "Direction DPO", 1,
    ),
    (
        "agent.redaction@ensai.fr",
        "e606e38b0d8c19b24cf0ee3808183162ea7cd63ff7912dbb22b5e803286b4446",
        "Camille", "Martin", "utilisateur", "ENSAI Admin", 1,
    ),
    (
        "ancien.collaborateur@ensai.fr",
        "d2f92d9b73585f972a9329c913400cbca3e530962039d90950e8d35f983b399c",
        "Paul", "Lefevre", "utilisateur", "ENSAI Admin", 0,
    ),
]


class SQLiteCursorAdapter:
    """Adaptateur de curseur SQLite compatible avec l'interface psycopg2 RealDictCursor."""

    def __init__(self, cursor: sqlite3.Cursor) -> None:
        self._cur = cursor

    def __enter__(self) -> "SQLiteCursorAdapter":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self._cur.close()

    def execute(self, sql: str, params: dict[str, Any] | None = None) -> "SQLiteCursorAdapter":
        # Conversion du format psycopg2 %(nom)s vers le format SQLite :nom
        sql_adapted = re.sub(r"%\((\w+)\)s", r":\1", sql)
        # Ignorer les instructions spécifiques Postgres de schéma
        if "search_path" in sql_adapted or "DROP SCHEMA" in sql_adapted or "CREATE SCHEMA" in sql_adapted:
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
        row = self._cur.fetchone()
        if row is None:
            return None
        return self._format_row(row)

    def fetchall(self) -> list[dict[str, Any]]:
        rows = self._cur.fetchall()
        return [self._format_row(r) for r in rows]

    @property
    def rowcount(self) -> int:
        return self._cur.rowcount

    @staticmethod
    def _format_row(row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        for key, val in data.items():
            if isinstance(val, str) and ("date" in key or "connexion" in key or "traitement" in key):
                try:
                    data[key] = datetime.datetime.fromisoformat(val)
                except Exception as exc:
                    logger.debug("Conversion datetime ignorée pour %s: %s", key, exc)
            elif key == "actif" and isinstance(val, int):
                data[key] = bool(val)
        return data


class SQLiteConnectionAdapter:
    """Connexion SQLite adaptative avec support des transactions et context managers."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._conn = sqlite3.connect(
            str(db_path),
            check_same_thread=False,
            autocommit=True,
        )
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON;")
        self._init_database()

    def _init_database(self) -> None:
        """Initialise le schéma et les données initiales si absentes."""
        with self._conn:
            self._conn.executescript(SQLITE_INIT_SCHEMA)
            # Vérifier si la table utilisateur est vide
            cur = self._conn.cursor()
            cur.execute("SELECT COUNT(*) FROM utilisateur")
            count = cur.fetchone()[0]
            if count == 0:
                cur.executemany(
                    """
                    INSERT INTO utilisateur (email, mdp_hash, prenom, nom, role, organisation, actif)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    SQLITE_POP_DATA,
                )
                logger.info("Base SQLite initialisée avec les comptes de démonstration.")

    def reset_database(self) -> bool:
        """Réinitialise la base SQLite avec le schéma et les données initiales."""
        with self._conn:
            self._conn.execute("DROP TABLE IF EXISTS configuration_llm_utilisateur")
            self._conn.execute("DROP TABLE IF EXISTS audit_log")
            self._conn.execute("DROP TABLE IF EXISTS utilisateur")
            self._conn.executescript(SQLITE_INIT_SCHEMA)
            cur = self._conn.cursor()
            cur.executemany(
                """
                INSERT INTO utilisateur (email, mdp_hash, prenom, nom, role, organisation, actif)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                SQLITE_POP_DATA,
            )
        return True

    def __enter__(self) -> "SQLiteConnectionAdapter":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        if exc_type is not None:
            self._conn.rollback()
        else:
            self._conn.commit()

    def cursor(self) -> SQLiteCursorAdapter:
        return SQLiteCursorAdapter(self._conn.cursor())

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()
