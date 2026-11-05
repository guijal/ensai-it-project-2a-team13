from datetime import datetime
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from src.business_object.user import User, Utilisateur
from src.controller.dependencies import require_administrator
from src.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def admin_session_override():
    app.dependency_overrides[require_administrator] = lambda: User(
        id_utilisateur=99, email="admin@test", mdp_hash="", role="administrateur"
    )
    yield
    app.dependency_overrides.pop(require_administrator, None)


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
    with patch("src.controller.auth_controller.user_service.authenticate", return_value=mock_session):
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
    with patch("src.controller.auth_controller.user_service.authenticate", return_value=None):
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
    with patch("src.controller.auth_controller.user_service.register", return_value=fake_user):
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
        "src.controller.auth_controller.user_service.register",
        side_effect=ValueError("Un compte existe déjà"),
    ):
        res = client.post(
            "/auth/register",
            json={"email": "existant@ensai.fr", "mdp_hash": "password123"},
        )
        assert res.status_code == 400


def test_admin_list_users_api():
    mock_users = [User(
        id_utilisateur=1, email="admin@ensai.fr", mdp_hash="", prenom="Admin", nom="P",
        role="administrateur", organisation="ENSAI", actif=True,
        derniere_connexion=datetime(2026, 10, 15, 14, 10),
    )]
    with patch("src.controller.admin_controller.user_service.list_all_users", return_value=mock_users):
        res = client.get("/admin/users")
        assert res.status_code == 200
        data = res.json()
        assert len(data) == 1
        assert data[0]["email"] == "admin@ensai.fr"


def test_admin_update_user_api():
    with patch("src.controller.admin_controller.user_service.update_user_role", return_value=True):
        res = client.put("/admin/users/1", json={"role": "superviseur"})
        assert res.status_code == 200

    with patch("src.controller.admin_controller.user_service.update_user_status", return_value=True):
        res = client.put("/admin/users/1", json={"actif": False})
        assert res.status_code == 200


def test_audit_logs_api():
    mock_logs = [
        {
            "id_audit": 1,
            "date_traitement": datetime(2026, 10, 15, 14, 22, 10),
            "email_utilisateur": "agent@ensai.fr",
            "organisation": "ENSAI",
            "doc_hash": "hash123",
            "statut": "Succes",
            "nb_pii": 2,
            "types_pii": "EMAIL (1), TEL (1)",
            "detecteurs": "RegexDetector",
            "nom_fichier": ".txt",
            "strategie": "masking",
            "methode_detection": "hybrid",
            "mode_degrade": False,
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
    with patch("src.controller.admin_controller.db_metadata_service.get_database_info", return_value=mock_info):
        res = client.get("/admin/db/info")
        assert res.status_code == 200
        assert res.json()["schema"] == "project"


def test_admin_db_table_api_success():
    mock_rows = [{"id_utilisateur": 1, "email": "admin@anonymia.ensai.fr"}]
    with patch("src.controller.admin_controller.db_metadata_service.get_table_data", return_value=mock_rows):
        res = client.get("/admin/db/table/utilisateur")
        assert res.status_code == 200
        assert len(res.json()) == 1


def test_admin_db_table_api_invalid():
    res = client.get("/admin/db/table/table_interdite")
    assert res.status_code == 400


def test_admin_routes_reject_requests_without_a_session():
    override = app.dependency_overrides.pop(require_administrator)
    try:
        response = client.get("/admin/users")
        assert response.status_code == 401
    finally:
        app.dependency_overrides[require_administrator] = override
