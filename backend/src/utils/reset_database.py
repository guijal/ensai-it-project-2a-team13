import os
from pathlib import Path
from unittest import mock

import dotenv

from src.dao.db_connection import DBConnection
from src.utils.log_utils import get_logger, log
from src.utils.singleton import Singleton

logger = get_logger(__name__)


class ResetDatabase(metaclass=Singleton):
    """
    Database reset utility.

    Runs data/init_db.sql (schema creation) then a population script.
    """

    def __init__(self):
        """Initialize the repository root path used to locate SQL scripts."""
        self.base_path = Path(__file__).resolve().parent.parent.parent.parent

    @log
    def run(self, test_dao=False, seed=False):
        """Run the database reset
        If test_dao=True: reset test data
        If seed=True: seed initial demo data from pop_db.sql
        """
        # Si la base active est le mode autonome SQLite
        if hasattr(DBConnection(), "is_sqlite") and DBConnection().is_sqlite:
            logger.info("Réinitialisation de la base SQLite locale (seed=%s)...", seed)
            return DBConnection().connection.reset_database(seed=seed)

        if test_dao:
            mock.patch.dict(os.environ, {"POSTGRES_SCHEMA": "project_test_dao"}).start()
            pop_data_path = self.base_path / "data" / "pop_db_test.sql"
        elif seed:
            pop_data_path = self.base_path / "data" / "pop_db.sql"
        else:
            pop_data_path = None

        init_db_path = self.base_path / "data" / "init_db.sql"

        dotenv.load_dotenv()

        schema = os.environ.get("POSTGRES_SCHEMA", "project")
        create_schema = f"DROP SCHEMA IF EXISTS {schema} CASCADE; CREATE SCHEMA {schema};"

        try:
            with open(init_db_path, encoding="utf-8") as init_db_file:
                init_db_as_string = init_db_file.read()

            pop_db_as_string = ""
            if pop_data_path is not None:
                with open(pop_data_path, encoding="utf-8") as pop_db_file:
                    pop_db_as_string = pop_db_file.read()
        except FileNotFoundError as e:
            logger.error("Erreur de chemin : impossible de trouver le fichier %s", e.filename)
            raise

        try:
            with DBConnection().connection as connection:
                with connection.cursor() as cursor:
                    cursor.execute(create_schema)
                    if init_db_as_string.strip():
                        cursor.execute(init_db_as_string)
                    if pop_db_as_string.strip():
                        cursor.execute(pop_db_as_string)
        except Exception as e:
            logger.info(e)
            raise

        return True


if __name__ == "__main__":
    ResetDatabase().run()
    ResetDatabase().run(True)
