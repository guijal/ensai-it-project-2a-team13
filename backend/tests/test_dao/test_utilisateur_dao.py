from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest
from src.business_object.utilisateur import Utilisateur
from src.dao.utilisateur_dao import UtilisateurDao


def test_utilisateur_dao_get_by_email():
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

    with patch("src.dao.utilisateur_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = UtilisateurDao()
        user = dao.get_by_email("test@ensai.fr")

        assert user is not None
        assert user.email == "test@ensai.fr"
        assert user.role == "utilisateur"
        assert user.actif is True


def test_utilisateur_dao_get_by_email_not_found():
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = None
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.utilisateur_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = UtilisateurDao()
        user = dao.get_by_email("inconnu@ensai.fr")
        assert user is None


def test_utilisateur_dao_get_by_id():
    mock_row = {
        "id_utilisateur": 42,
        "email": "admin@ensai.fr",
        "mdp_hash": "adminhash",
        "prenom": "Admin",
        "nom": "Boss",
        "role": "administrateur",
        "organisation": "DSI",
        "actif": True,
        "date_creation": datetime(2026, 1, 1),
        "derniere_connexion": None,
    }

    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = mock_row
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.utilisateur_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = UtilisateurDao()
        user = dao.get_by_id(42)

        assert user is not None
        assert user.id_utilisateur == 42
        assert user.role == "administrateur"


def test_utilisateur_dao_get_by_id_not_found():
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = None
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.utilisateur_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = UtilisateurDao()
        user = dao.get_by_id(999)
        assert user is None


def test_utilisateur_dao_list_all():
    mock_rows = [
        {
            "id_utilisateur": 1,
            "email": "user1@ensai.fr",
            "mdp_hash": "hash1",
            "prenom": "U1",
            "nom": "N1",
            "role": "utilisateur",
            "organisation": "ENSAI",
            "actif": True,
            "date_creation": datetime(2026, 1, 1),
            "derniere_connexion": None,
        },
        {
            "id_utilisateur": 2,
            "email": "admin@ensai.fr",
            "mdp_hash": "hash2",
            "prenom": "Admin",
            "nom": "A",
            "role": "administrateur",
            "organisation": "ENSAI",
            "actif": True,
            "date_creation": datetime(2026, 1, 2),
            "derniere_connexion": None,
        },
    ]

    mock_cursor = MagicMock()
    mock_cursor.fetchall.return_value = mock_rows
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.utilisateur_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = UtilisateurDao()
        users = dao.list_all()

        assert len(users) == 2
        assert users[0].email == "user1@ensai.fr"
        assert users[1].role == "administrateur"


def test_utilisateur_dao_create():
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = {
        "id_utilisateur": 10,
        "date_creation": datetime(2026, 3, 1),
    }
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.utilisateur_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = UtilisateurDao()
        new_u = Utilisateur(
            email="nouveau@ensai.fr",
            mdp_hash="hash321",
            prenom="Nouveau",
            nom="Membre",
        )
        created = dao.create(new_u)

        assert created.id_utilisateur == 10
        assert created.date_creation is not None


def test_utilisateur_dao_update_role():
    mock_cursor = MagicMock()
    mock_cursor.rowcount = 1
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.utilisateur_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = UtilisateurDao()
        success = dao.update_role(1, "superviseur")
        assert success is True


def test_utilisateur_dao_update_actif():
    mock_cursor = MagicMock()
    mock_cursor.rowcount = 1
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.utilisateur_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = UtilisateurDao()
        success = dao.update_actif(1, False)
        assert success is True


def test_utilisateur_dao_update_derniere_connexion():
    mock_cursor = MagicMock()
    mock_cursor.rowcount = 1
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.utilisateur_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = UtilisateurDao()
        success = dao.update_derniere_connexion(1)
        assert success is True


def test_utilisateur_dao_exceptions():
    mock_conn = MagicMock()
    mock_conn.cursor.side_effect = RuntimeError("DB connection failure")

    with patch("src.dao.utilisateur_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = UtilisateurDao()

        with pytest.raises(RuntimeError):
            dao.get_by_email("err@ensai.fr")
        with pytest.raises(RuntimeError):
            dao.get_by_id(1)
        with pytest.raises(RuntimeError):
            dao.list_all()
        with pytest.raises(RuntimeError):
            dao.create(Utilisateur(email="err@ensai.fr", mdp_hash="hash"))
        with pytest.raises(RuntimeError):
            dao.update_role(1, "superviseur")
        with pytest.raises(RuntimeError):
            dao.update_actif(1, True)
        with pytest.raises(RuntimeError):
            dao.update_derniere_connexion(1)
