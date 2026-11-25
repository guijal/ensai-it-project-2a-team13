"""Test d'intégration PostgreSQL pour valider le comportement sur la base de production (GEN-4).

S'exécute lorsque POSTGRES_HOST est configuré (notamment dans la CI GitHub Actions).
"""

import os

import pytest


@pytest.mark.postgres
def test_postgres_connection_and_schema_compatibility():
    pg_host = os.environ.get("POSTGRES_HOST", "").strip()
    if not pg_host:
        pytest.skip("PostgreSQL non configuré (POSTGRES_HOST non défini).")

    from src.dao.db_connection import DBConnection
    from src.dao.user_dao import UserDao

    DBConnection.reset_instance()
    try:
        db = DBConnection()
        assert not db.is_sqlite, (
            "DBConnection devrait utiliser PostgreSQL quand POSTGRES_HOST est défini"
        )

        # Vérification pool PostgreSQL et requêtes
        with db.connection as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 AS num")
                res = cur.fetchone()
                assert res["num"] == 1

        # Test d'accès DAO
        dao = UserDao()
        users = dao.list_all()
        assert isinstance(users, list)
    finally:
        DBConnection.reset_instance()
