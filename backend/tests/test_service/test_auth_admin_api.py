from unittest.mock import patch

from fastapi.testclient import TestClient
from src.business_object.utilisateur import Utilisateur
from src.main import app

client = TestClient(app)


def test_auth_login_api_success():
    mock_session = {
        "access_token": "token_xyz123",
        "user_id": 1,
        "email": "admin@anonymia.ensai.fr",
        "role": "administrateur",
        "prenom": "Admin",
        "nom": "Principal",
        "organisation": "ENSAI",
    }
    with patch("src.controller.auth_controller.utilisateur_service.authenticate", return_value=mock_session):
        res = client.post(
            "/auth/login",
            json={"email": "admin@anonymia.ensai.fr", "password": "correct_password"},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["email"] == "admin@anonymia.ensai.fr"
        assert data["role"] == "administrateur"
        assert data["access_token"] == "token_xyz123"


def test_auth_login_api_failure():
    with patch("src.controller.auth_controller.utilisateur_service.authenticate", return_value=None):
        res = client.post(
            "/auth/login",
            json={"email": "inconnu@anonymia.ensai.fr", "password": "wrong"},
        )
        assert res.status_code == 401
        assert "invalides" in res.json()["detail"].lower() or "incorrects" in res.json()["detail"].lower()


def test_auth_register_api_success():
    fake_user = Utilisateur(
        id_utilisateur=5,
        email="nouveau@ensai.fr",
        mdp_hash="hash",
        role="utilisateur",
    )
    with patch("src.controller.auth_controller.utilisateur_service.register", return_value=fake_user):
        res = client.post(
            "/auth/register",
            json={
                "email": "nouveau@ensai.fr",
                "mdp_hash": "mon_mot_de_passe",
                "prenom": "Nouveau",
                "nom": "Membre",
                "organisation": "ENSAI",
            },
        )
        assert res.status_code == 201
        assert res.json()["user_id"] == 5


def test_auth_register_api_duplicate():
    with patch(
        "src.controller.auth_controller.utilisateur_service.register",
        side_effect=ValueError("Un compte existe déjà"),
    ):
        res = client.post(
            "/auth/register",
            json={"email": "existant@ensai.fr", "mdp_hash": "pwd"},
        )
        assert res.status_code == 400


def test_admin_list_users_api():
    mock_users = [
        {
            "user_id": 1,
            "email": "admin@ensai.fr",
            "prenom": "Admin",
            "nom": "P",
            "role": "administrateur",
            "organisation": "ENSAI",
            "actif": True,
            "derniere_connexion": "2026-10-15 14:10",
        }
    ]
    with patch("src.controller.admin_controller.utilisateur_service.list_all_users", return_value=mock_users):
        res = client.get("/admin/users")
        assert res.status_code == 200
        data = res.json()
        assert len(data) == 1
        assert data[0]["email"] == "admin@ensai.fr"


def test_admin_update_user_api():
    with patch("src.controller.admin_controller.utilisateur_service.update_user_role", return_value=True):
        res = client.put("/admin/users/1", json={"role": "superviseur"})
        assert res.status_code == 200

    with patch("src.controller.admin_controller.utilisateur_service.update_user_status", return_value=True):
        res = client.put("/admin/users/1", json={"actif": False})
        assert res.status_code == 200


def test_audit_logs_api():
    mock_logs = [
        {
            "id": 1,
            "date": "2026-10-15 14:22:10",
            "utilisateur": "agent@ensai.fr",
            "organisation": "ENSAI",
            "doc_hash": "hash123",
            "statut": "Succes",
            "nb_pii": 2,
            "types_pii": "EMAIL (1), TEL (1)",
            "detecteurs": "RegexDetector",
            "latence_ms": 50,
        }
    ]
    with patch("src.controller.admin_controller.audit_service.get_logs", return_value=mock_logs):
        res = client.get("/audit/logs")
        assert res.status_code == 200
        data = res.json()
        assert len(data) == 1
        assert data[0]["id"] == 1


def test_admin_db_info_api():
    mock_info = {
        "schema": "project",
        "tables": {"utilisateur": 4, "audit_log": 4},
    }
    with patch("src.controller.admin_controller.database_dao.get_database_info", return_value=mock_info):
        res = client.get("/admin/db/info")
        assert res.status_code == 200
        assert res.json()["schema"] == "project"


def test_admin_db_table_api_success():
    mock_rows = [{"id_utilisateur": 1, "email": "admin@anonymia.ensai.fr"}]
    with patch("src.controller.admin_controller.database_dao.get_table_data", return_value=mock_rows):
        res = client.get("/admin/db/table/utilisateur")
        assert res.status_code == 200
        assert len(res.json()) == 1


def test_admin_db_table_api_invalid():
    res = client.get("/admin/db/table/table_interdite")
    assert res.status_code == 400
