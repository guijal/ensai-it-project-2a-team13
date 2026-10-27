import logging
import os
from pathlib import Path

import psycopg2
from psycopg2.extras import RealDictCursor

from src.dao.sqlite_adapter import SQLiteConnectionAdapter
from utils.singleton import Singleton

logger = logging.getLogger(__name__)


class DBConnection(metaclass=Singleton):
    """Database connection manager implementing the Singleton pattern.

    Ensures a single connection to PostgreSQL when configured and reachable,
    or provides a seamless fallback to a local SQLite database (data/anonymia.db)
    when running in local standalone development without Docker/PostgreSQL.
    """

    def __init__(self):
        self.__is_sqlite = False
        pg_host = os.environ.get("POSTGRES_HOST", "").strip()

        if pg_host:
            try:
                self.__connection = psycopg2.connect(
                    host=pg_host,
                    port=os.environ.get("POSTGRES_PORT", "5432"),
                    database=os.environ.get("POSTGRES_DATABASE", "defaultdb"),
                    user=os.environ.get("POSTGRES_USER", "user"),
                    password=os.environ.get("POSTGRES_PASSWORD", "password"),
                    options=f"-c search_path={os.environ.get('POSTGRES_SCHEMA', 'project')}",
                    cursor_factory=RealDictCursor,
                    connect_timeout=3,
                )
                logger.info("Connexion réussie à PostgreSQL sur %s", pg_host)
                return
            except Exception as e:
                logger.warning(
                    "Échec de connexion à PostgreSQL (%s) : bascule sur la base SQLite locale",
                    e,
                )

        # Mode autonome SQLite
        self.__is_sqlite = True
        custom_sqlite = os.environ.get("SQLITE_DB_PATH", "").strip()
        if custom_sqlite:
            db_path = Path(custom_sqlite) if custom_sqlite != ":memory:" else ":memory:"
            if isinstance(db_path, Path):
                db_path.parent.mkdir(parents=True, exist_ok=True)
        else:
            base_path = Path(__file__).resolve().parents[3]
            db_path = base_path / "data" / "anonymia.db"
            db_path.parent.mkdir(parents=True, exist_ok=True)

        self.__connection = SQLiteConnectionAdapter(db_path)
        logger.info("Base de données active : SQLite locale (%s)", db_path)

    @classmethod
    def reset_instance(cls):
        """Réinitialise l'instance singleton pour les tests ou la reconnexion."""
        Singleton._instances.pop(cls, None)

    @property
    def connection(self):
        """Provides access to the underlying database connection."""
        return self.__connection

    @property
    def is_sqlite(self) -> bool:
        """Indicates if the active backend is SQLite fallback."""
        return self.__is_sqlite
