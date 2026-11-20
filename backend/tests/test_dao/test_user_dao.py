from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest
from src.business_object.user import User
from src.dao.user_dao import UserDao


def test_user_dao_get_by_email():
    mock_row = {
        "id_utilisateur": 1,
        "email": "test@ensai.fr",
        "mdp_hash": "hash123",
        "prenom": "Jean",
        "nom": "Dupont",
        "role": "utilisateur",
        "organisation": "ENSAI",
        "actif": True,
        "date_creation": datetime(2026, 1, 1),
        "derniere_connexion": None,
    }

    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = mock_row
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.user_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = UserDao()
        user = dao.get_by_email("test@ensai.fr")

        assert user is not None
        assert user.email == "test@ensai.fr"
        assert user.role == "utilisateur"
        assert user.actif is True


def test_user_dao_get_by_email_not_found():
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = None
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.user_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = UserDao()
        user = dao.get_by_email("inconnu@ensai.fr")

        assert user is None


def test_user_dao_get_by_id():
    mock_row = {
        "id_utilisateur": 42,
        "email": "id42@ensai.fr",
        "mdp_hash": "hash42",
        "prenom": "Camille",
        "nom": "Martin",
        "role": "superviseur",
        "organisation": "Direction DPO",
        "actif": True,
        "date_creation": datetime(2026, 2, 1),
        "derniere_connexion": None,
    }

    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = mock_row
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.user_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = UserDao()
        user = dao.get_by_id(42)

        assert user is not None
        assert user.id_utilisateur == 42
        assert user.role == "superviseur"


def test_user_dao_get_by_id_not_found():
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = None
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.user_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = UserDao()
        user = dao.get_by_id(999)

        assert user is None


def test_user_dao_list_all():
    mock_rows = [
        {
            "id_utilisateur": 1,
            "email": "admin@ensai.fr",
            "mdp_hash": "h1",
            "prenom": "Admin",
            "nom": "User",
            "role": "administrateur",
            "organisation": "ENSAI",
            "actif": True,
            "date_creation": datetime(2026, 1, 1),
            "derniere_connexion": None,
        },
        {
            "id_utilisateur": 2,
            "email": "agent@ensai.fr",
            "mdp_hash": "h2",
            "prenom": "Agent",
            "nom": "User",
            "role": "utilisateur",
            "organisation": "ENSAI",
            "actif": False,
            "date_creation": datetime(2026, 1, 2),
            "derniere_connexion": None,
        },
    ]

    mock_cursor = MagicMock()
    mock_cursor.fetchall.return_value = mock_rows
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.user_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = UserDao()
        users = dao.list_all()

        assert len(users) == 2
        assert users[0].email == "admin@ensai.fr"
        assert users[1].actif is False


def test_user_dao_create():
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = {
        "id_utilisateur": 100,
        "date_creation": datetime(2026, 3, 1),
    }
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.user_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = UserDao()
        new_user = User(
            email="cree@ensai.fr",
            mdp_hash="hash",
            prenom="Nouveau",
            nom="Test",
        )
        saved = dao.create(new_user)

        assert saved.id_utilisateur == 100
        assert saved.date_creation is not None


def test_user_dao_update_role():
    mock_cursor = MagicMock()
    mock_cursor.rowcount = 1
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.user_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = UserDao()
        assert dao.update_role(1, "superviseur") is True


def test_user_dao_update_actif():
    mock_cursor = MagicMock()
    mock_cursor.rowcount = 1
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.user_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = UserDao()
        assert dao.update_actif(1, False) is True


def test_user_dao_update_derniere_connexion():
    mock_cursor = MagicMock()
    mock_cursor.rowcount = 1
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.user_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = UserDao()
        assert dao.update_derniere_connexion(1) is True


def test_user_dao_update_password():
    mock_cursor = MagicMock()
    mock_cursor.rowcount = 1
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.user_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = UserDao()
        assert dao.update_password(1, "new_hashed_password") is True


def test_user_dao_exceptions():
    mock_conn = MagicMock()
    mock_conn.cursor.side_effect = RuntimeError("DB error")

    with patch("src.dao.user_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = UserDao()

        with pytest.raises(RuntimeError):
            dao.get_by_email("err@ensai.fr")
        with pytest.raises(RuntimeError):
            dao.get_by_id(1)
        with pytest.raises(RuntimeError):
            dao.list_all()
        with pytest.raises(RuntimeError):
            dao.create(User(email="err@ensai.fr", mdp_hash="h"))
        with pytest.raises(RuntimeError):
            dao.update_role(1, "role")
        with pytest.raises(RuntimeError):
            dao.update_actif(1, True)
        with pytest.raises(RuntimeError):
            dao.update_derniere_connexion(1)
        with pytest.raises(RuntimeError):
            dao.update_password(1, "h")
