import ipaddress
import logging
import os
import re
import socket
from pathlib import Path

import psycopg2
from psycopg2 import sql
from psycopg2.extras import RealDictCursor
from psycopg2.pool import ThreadedConnectionPool

from src.dao.sqlite_adapter import SQLiteConnectionAdapter
from utils.singleton import Singleton

logger = logging.getLogger(__name__)

_RECONFIG_LOCK = Singleton._lock


def validate_db_host(host: str) -> bool:
    """Valide l'hôte de base de données contre les risques SSRF et de métadonnées Cloud (CWE-918)."""
    if not host or not isinstance(host, str):
        raise ValueError("L'hôte de la base de données ne peut pas être vide.")
    h = host.strip().lower()
    if not re.match(r"^[a-zA-Z0-9.-]+$", h) or ".." in h:
        raise ValueError(f"Nom d'hôte invalide : {host}")

    if h == "metadata.google.internal":
        raise ValueError("L'accès aux services de métadonnées Cloud est strictement interdit.")

    # Rejet strict des plages de métadonnées Cloud (169.254.x.x link-local), 0.0.0.0, broadcast
    try:
        ip = ipaddress.ip_address(h)
        if ip.is_link_local or str(ip).startswith("169.254."):
            raise ValueError(
                "L'accès aux adresses de métadonnées de liaison locale (169.254.x.x) est strictement interdit."
            )
        if ip.is_unspecified or str(ip) in ("0.0.0.0", "255.255.255.255"):  # nosec B104
            raise ValueError("L'hôte spécifié est une adresse non routable ou broadcast interdite.")
    except ValueError as exc:
        if "interdit" in str(exc):
            raise
        # Résolution DNS pour détecter les noms d'hôtes pointant vers 169.254.x.x
        try:
            addr_info = socket.getaddrinfo(h, None)
            for _, _, _, _, sockaddr in addr_info:
                resolved = ipaddress.ip_address(sockaddr[0])
                if (
                    resolved.is_link_local
                    or str(resolved).startswith("169.254.")
                    or resolved.is_unspecified
                ):
                    raise ValueError("L'hôte résout vers une adresse de métadonnées interdite.")
        except socket.gaierror:
            pass

    return True


class _PooledConnectionContext:
    """Gestionnaire de contexte pour acquérir et restituer proprement une connexion du pool PostgreSQL (GEN-3)."""

    def __init__(self, pool: ThreadedConnectionPool):
        """Store the PostgreSQL pool reference for context-managed checkout."""
        self._pool = pool
        self._conn = None

    def __enter__(self):
        """Acquire a connection from the pool on context entry."""
        self._conn = self._pool.getconn()
        return self._conn

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Commit or rollback the transaction and return the connection to the pool."""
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
        """Initialize PostgreSQL connection pool or fall back to local SQLite."""
        self.__is_sqlite = False
        self.__pg_pool: ThreadedConnectionPool | None = None
        pg_host = os.environ.get("POSTGRES_HOST", "").strip()

        if pg_host:
            validate_db_host(pg_host)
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
                logger.info(
                    "Pool PostgreSQL initialisé (%d-%d connexions) sur %s",
                    min_conn,
                    max_conn,
                    pg_host,
                )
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
        with _RECONFIG_LOCK:
            instance = Singleton._instances.pop(cls, None)
            if (
                instance is not None
                and hasattr(instance, "_DBConnection__pg_pool")
                and instance._DBConnection__pg_pool
            ):
                try:
                    instance._DBConnection__pg_pool.closeall()
                except Exception as exc:
                    logger.debug("Erreur lors de la fermeture du pool PostgreSQL : %s", exc)

    @classmethod
    def test_target_postgres(cls, config: dict, current_admin_email: str | None = None) -> dict:
        """Sonde et inspecte une base PostgreSQL cible sans modifier l'état actif."""
        host = config.get("host", "").strip()
        validate_db_host(host)
        port = int(config.get("port", 5432))
        database = config.get("database", "anonymia").strip()
        user = config.get("username", "postgres").strip()
        password = config.get("password", "")
        schema = config.get("schema_name", "project").strip()
        sslmode = config.get("sslmode", "prefer")

        try:
            conn = psycopg2.connect(
                host=host,
                port=port,
                database=database,
                user=user,
                password=password,
                sslmode=sslmode,
                connect_timeout=3,
                options=f"-c search_path={schema}",
            )
            try:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute("SELECT 1 AS ok")
                    # Inspection des tables existantes
                    cur.execute(
                        """
                        SELECT table_name
                        FROM information_schema.tables
                        WHERE table_schema = %s
                        """,
                        (schema,),
                    )
                    existing_tables = {r["table_name"] for r in cur.fetchall()}
                    counts: dict[str, int] = {}
                    for t in (
                        "utilisateur",
                        "audit_log",
                        "configuration_llm_utilisateur",
                        "session_utilisateur",
                    ):
                        if t in existing_tables:
                            cur.execute(
                                sql.SQL("SELECT COUNT(*) AS count FROM {}.{}").format(
                                    sql.Identifier(schema), sql.Identifier(t)
                                )
                            )
                            counts[t] = cur.fetchone()["count"]
                        else:
                            counts[t] = 0

                    admin_status = {"exists": False}
                    if current_admin_email and "utilisateur" in existing_tables:
                        cur.execute(
                            sql.SQL(
                                "SELECT role, actif FROM {}.utilisateur WHERE LOWER(email) = LOWER(%s)"
                            ).format(sql.Identifier(schema)),
                            (current_admin_email,),
                        )
                        row = cur.fetchone()
                        if row:
                            admin_status = {
                                "exists": True,
                                "role": row["role"],
                                "actif": bool(row["actif"]),
                            }

                    total_rows = sum(counts.values())
                    return {
                        "connected": True,
                        "engine": "postgres",
                        "host": host,
                        "database": database,
                        "schema": schema,
                        "tables": counts,
                        "is_empty": (total_rows == 0),
                        "total_rows": total_rows,
                        "current_admin_status": admin_status,
                    }
            finally:
                conn.close()
        except Exception as exc:
            err_msg = str(exc).split("\n")[0]
            # Masquer tout mot de passe qui pourrait être présent dans le message d'erreur
            err_msg = re.sub(r"password=\S+", "password=********", err_msg, flags=re.IGNORECASE)
            return {
                "connected": False,
                "engine": "postgres",
                "error": f"Échec de connexion à PostgreSQL : {err_msg}",
            }

    @classmethod
    def switch_engine(cls, new_engine: str, new_config: dict | None = None) -> None:
        """Bascule atomiquement le moteur actif sous verrou thread-safe."""
        with _RECONFIG_LOCK:
            cls.reset_instance()
            if new_engine == "postgres":
                if not new_config:
                    raise ValueError("Configuration PostgreSQL requise pour la bascule.")
                host = new_config["host"]
                validate_db_host(host)
                os.environ["POSTGRES_HOST"] = host
                os.environ["POSTGRES_PORT"] = str(new_config.get("port", 5432))
                os.environ["POSTGRES_DATABASE"] = new_config.get("database", "defaultdb")
                os.environ["POSTGRES_USER"] = new_config.get("username", "user")
                os.environ["POSTGRES_PASSWORD"] = new_config.get("password", "")
                os.environ["POSTGRES_SCHEMA"] = new_config.get("schema_name", "project")
            else:
                # Bascule vers SQLite
                os.environ.pop("POSTGRES_HOST", None)
                if new_config and new_config.get("sqlite_path"):
                    os.environ["SQLITE_DB_PATH"] = new_config["sqlite_path"]
                else:
                    os.environ.pop("SQLITE_DB_PATH", None)

            # Réinstanciation immédiate
            cls()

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

    @property
    def is_postgres(self) -> bool:
        """Indicates if the active backend is PostgreSQL."""
        return not self.__is_sqlite
