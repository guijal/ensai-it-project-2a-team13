import logging
import os
from pathlib import Path

from psycopg2.extras import RealDictCursor
from psycopg2.pool import ThreadedConnectionPool

from src.dao.sqlite_adapter import SQLiteConnectionAdapter
from utils.singleton import Singleton

logger = logging.getLogger(__name__)


class _PooledConnectionContext:
    """Gestionnaire de contexte pour acquérir et restituer proprement une connexion du pool PostgreSQL (GEN-3)."""

    def __init__(self, pool: ThreadedConnectionPool):
        self._pool = pool
        self._conn = None

    def __enter__(self):
        self._conn = self._pool.getconn()
        return self._conn

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self._conn is not None:
            try:
                if exc_type is not None:
                    self._conn.rollback()
                else:
                    self._conn.commit()
            finally:
                self._pool.putconn(self._conn)


class DBConnection(metaclass=Singleton):
    """Database connection manager implementing the Singleton pattern.

    Uses PostgreSQL connection pooling whenever POSTGRES_HOST is configured (GEN-3).
    SQLite is used only for local standalone development when PostgreSQL is not configured.
    """

    def __init__(self):
        self.__is_sqlite = False
        self.__pg_pool: ThreadedConnectionPool | None = None
        pg_host = os.environ.get("POSTGRES_HOST", "").strip()

        if pg_host:
            try:
                min_conn = int(os.environ.get("POSTGRES_MIN_CONN", "1"))
                max_conn = int(os.environ.get("POSTGRES_MAX_CONN", "10"))
                self.__pg_pool = ThreadedConnectionPool(
                    min_conn,
                    max_conn,
                    host=pg_host,
                    port=os.environ.get("POSTGRES_PORT", "5432"),
                    database=os.environ.get("POSTGRES_DATABASE", "defaultdb"),
                    user=os.environ.get("POSTGRES_USER", "user"),
                    password=os.environ.get("POSTGRES_PASSWORD", "password"),
                    options=f"-c search_path={os.environ.get('POSTGRES_SCHEMA', 'project')}",
                    cursor_factory=RealDictCursor,
                    connect_timeout=3,
                )
                logger.info("Pool PostgreSQL initialisé (%d-%d connexions) sur %s", min_conn, max_conn, pg_host)
                return
            except Exception:
                logger.exception("Connexion PostgreSQL configurée mais indisponible")
                raise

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
        instance = Singleton._instances.get(cls)
        if instance is not None and hasattr(instance, "_DBConnection__pg_pool") and instance._DBConnection__pg_pool:
            try:
                instance._DBConnection__pg_pool.closeall()
            except Exception as exc:
                logger.debug("Erreur lors de la fermeture du pool PostgreSQL : %s", exc)
        Singleton._instances.pop(cls, None)

    @property
    def connection(self):
        """Provides access to a thread-safe database connection context."""
        if self.__is_sqlite:
            return self.__connection
        return _PooledConnectionContext(self.__pg_pool)

    @property
    def is_sqlite(self) -> bool:
        """Indicates if the active backend is SQLite fallback."""
        return self.__is_sqlite
