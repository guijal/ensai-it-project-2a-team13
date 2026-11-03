"""Tests Streamlit de la page 4_Administration.py avec AppTest."""
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

ADMIN_PAGE_PATH = str(
    Path(__file__).resolve().parents[1] / "src" / "pages" / "4_Administration.py"
)


def test_admin_page_unauthenticated():
    """Un utilisateur non authentifié ne doit pas accéder à l'administration."""
    at = AppTest.from_file(ADMIN_PAGE_PATH, default_timeout=10)
    at.run()

    assert at.error
    assert any("Vous devez etre connecte" in str(err.value) for err in at.error)


def test_admin_page_unauthorized_role():
    """Un utilisateur non administrateur ne peut pas accéder à l'administration."""
    at = AppTest.from_file(ADMIN_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_user"
    at.session_state["user_role"] = "superviseur"
    at.session_state["current_user"] = {
        "user_id": 102,
        "email": "sup@ensai.fr",
        "role": "superviseur",
    }
    at.run()

    assert at.error
    assert any("Acces restreint" in str(err.value) for err in at.error)


def test_admin_page_api_error_shows_error_no_fake_users():
    """Si l'API /admin/users échoue, la page affiche une erreur et n'affiche pas de faux comptes."""
    at = AppTest.from_file(ADMIN_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_admin"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@anonymia.ensai.fr",
        "role": "administrateur",
    }

    with patch("utils.api_client.api_client.get") as mock_get:
        mock_get.return_value = {"status_code": 0, "data": "Connection error"}
        at.run()

    assert not at.exception
    assert at.error
    assert any("Impossible de recuperer la liste des utilisateurs" in str(err.value) for err in at.error)
    # Vérifie qu'aucun tableau de faux comptes n'est affiché
    assert len(at.dataframe) == 0


def test_admin_page_with_users_success():
    """Vérifie l'affichage normal lorsque l'API renvoie des utilisateurs."""
    sample_users = [
        {
            "user_id": 1,
            "email": "admin@anonymia.ensai.fr",
            "prenom": "Admin",
            "nom": "Principal",
            "role": "administrateur",
            "actif": True,
            "derniere_connexion": "2026-11-01 10:00:00",
        }
    ]
    at = AppTest.from_file(ADMIN_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_admin"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@anonymia.ensai.fr",
        "role": "administrateur",
    }

    def custom_get(path, *args, **kwargs):
        if path == "/admin/users":
            return {"status_code": 200, "data": sample_users}
        if path == "/admin/db/info":
            return {"status_code": 200, "data": {"schema": "project", "host": "postgres", "tables": {}}}
        if "/admin/db/table/" in path:
            return {"status_code": 200, "data": []}
        return {"status_code": 404, "data": "Not found"}

    with patch("utils.api_client.api_client.get", side_effect=custom_get):
        at.run()

    assert not at.exception
    assert not at.error
    assert len(at.dataframe) >= 1


def test_admin_page_no_sessions_tab():
    """Vérifie que l'onglet Sessions Actives et ses fausses données sont bien absents."""
    sample_users = [
        {
            "user_id": 1,
            "email": "admin@anonymia.ensai.fr",
            "prenom": "Admin",
            "nom": "Principal",
            "role": "administrateur",
            "actif": True,
            "derniere_connexion": "2026-11-01 10:00:00",
        }
    ]
    at = AppTest.from_file(ADMIN_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_admin"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@anonymia.ensai.fr",
        "role": "administrateur",
    }

    def custom_get(path, *args, **kwargs):
        if path == "/admin/users":
            return {"status_code": 200, "data": sample_users}
        if path == "/admin/db/info":
            return {"status_code": 200, "data": {"schema": "project", "host": "postgres", "tables": {}}}
        if "/admin/db/table/" in path:
            return {"status_code": 200, "data": []}
        return {"status_code": 404, "data": "Not found"}

    with patch("utils.api_client.api_client.get", side_effect=custom_get):
        at.run()

    subheaders = [s.value for s in at.subheader]
    assert not any("Sessions actives" in s for s in subheaders)
    button_labels = [b.label for b in at.button]
    assert not any("Revoquer" in b for b in button_labels)
