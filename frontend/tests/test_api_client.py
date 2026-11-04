"""
Tests unitaires de la couche de liaison API Frontend-Backend (APIClient).
Vérifie la sérialisation des requêtes, la gestion du jeton d'authentification,
les politiques de timeout dynamique et la résilience face aux pannes réseau.
"""

from unittest.mock import MagicMock, patch

import pytest
import requests
import streamlit as st

from utils.api_client import APIClient


@pytest.fixture(autouse=True)
def clean_streamlit_session():
    """Nettoie l'état de session Streamlit avant et après chaque test."""
    for key in ["access_token", "user_role", "llm_timeout", "logger"]:
        if key in st.session_state:
            del st.session_state[key]
    yield
    for key in ["access_token", "user_role", "llm_timeout", "logger"]:
        if key in st.session_state:
            del st.session_state[key]


def test_api_client_initialization():
    """Vérifier que le client formate correctement l'URL de base et initialise le timeout."""
    client = APIClient("http://backend-api:5000/")
    assert client.base_url == "http://backend-api:5000"
    assert client.timeout > 0
    assert isinstance(client.session, requests.Session)


def test_get_headers_with_and_without_token():
    """Vérifier l'injection conditionnelle de l'en-tête X-Auth-Token selon l'état de session."""
    client = APIClient("http://localhost:5000")

    # GIVEN : aucun token en session
    headers_no_token = client._get_headers()
    assert "X-Auth-Token" not in headers_no_token

    # GIVEN : un token présent en session Streamlit
    st.session_state["access_token"] = "jwt_secret_token_12345"
    headers_with_token = client._get_headers()
    assert headers_with_token.get("X-Auth-Token") == "jwt_secret_token_12345"


def test_api_client_get_request_success():
    """Tester une requête GET avec transmission de paramètres et décodage JSON."""
    client = APIClient("http://localhost:5000")

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"status": "ok", "version": "1.0.0"}

    with patch.object(client.session, "request", return_value=mock_response) as mock_req:
        result = client.get("/api/v1/config/llm", params={"detail": "full"})

        mock_req.assert_called_once_with(
            method="GET",
            url="http://localhost:5000/api/v1/config/llm",
            timeout=client.timeout,
            headers={},
            params={"detail": "full"},
        )
        assert result["status_code"] == 200
        assert result["data"] == {"status": "ok", "version": "1.0.0"}


def test_api_client_post_request_with_auth_and_payload():
    """Tester l'envoi d'un payload de caviardage avec en-têtes d'authentification."""
    client = APIClient("http://localhost:5000")
    st.session_state["access_token"] = "auth_token_xyz"

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "txt_caviarde": "Bonjour [PRENOM_1]",
        "pii_detectees": [],
        "doc_hash": "abc123hash",
    }

    payload = {
        "text": "Bonjour Maxime",
        "filename": "document.txt",
        "detection_method": "regex",
        "redaction_strategy": "masking",
    }

    with patch.object(client.session, "request", return_value=mock_response) as mock_req:
        result = client.post("/api/v1/sanitize", json=payload)

        mock_req.assert_called_once_with(
            method="POST",
            url="http://localhost:5000/api/v1/sanitize",
            timeout=client.timeout,
            headers={"X-Auth-Token": "auth_token_xyz"},
            json=payload,
            data=None,
        )
        assert result["status_code"] == 200
        assert "[PRENOM_1]" in result["data"]["txt_caviarde"]


def test_api_client_put_and_delete_methods():
    """Vérifier que les verbes PUT et DELETE transmettent les bonnes méthodes HTTP."""
    client = APIClient("http://localhost:5000")

    mock_resp_put = MagicMock()
    mock_resp_put.status_code = 200
    mock_resp_put.json.return_value = {"updated": True}

    mock_resp_del = MagicMock()
    mock_resp_del.status_code = 204
    mock_resp_del.json.side_effect = Exception("No content")
    mock_resp_del.text = ""

    with patch.object(
        client.session, "request", side_effect=[mock_resp_put, mock_resp_del]
    ) as mock_req:
        res_put = client.put("/admin/users/42", json={"role": "superviseur"})
        assert res_put["status_code"] == 200
        assert res_put["data"] == {"updated": True}

        res_del = client.delete("/admin/users/42")
        assert res_del["status_code"] == 204
        assert res_del["data"] == ""

        assert mock_req.call_count == 2
        assert mock_req.call_args_list[0][1]["method"] == "PUT"
        assert mock_req.call_args_list[1][1]["method"] == "DELETE"


def test_api_client_dynamic_timeout_from_session():
    """Vérifier le calcul dynamique du timeout lorsqu'un délai LLM est défini en session."""
    client = APIClient("http://localhost:5000", timeout=30)
    # GIVEN : un timeout de 90 secondes configuré par l'utilisateur pour le LLM
    st.session_state["llm_timeout"] = "90"

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"ok": True}

    with patch.object(client.session, "request", return_value=mock_response) as mock_req:
        client.get("/api/v1/config/llm")

        # THEN : le timeout effectif doit être max(30, 90 + 15) = 105.0 secondes
        used_timeout = mock_req.call_args[1]["timeout"]
        assert used_timeout == 105.0


def test_api_client_timeout_resilience():
    """Vérifier que le client intercepte Timeout sans provoquer de plantage de l'interface."""
    client = APIClient("http://localhost:5000")

    with patch.object(
        client.session, "request", side_effect=requests.exceptions.Timeout("Read timeout")
    ):
        result = client.post("/api/v1/sanitize", json={"text": "test"})

        assert result["status_code"] == 0
        assert result["data"] == "Timeout"


def test_api_client_connection_error_resilience():
    """Vérifier qu'une erreur de connexion (backend éteint) renvoie un statut 0 explicite."""
    client = APIClient("http://localhost:5000")

    with patch.object(
        client.session,
        "request",
        side_effect=requests.exceptions.ConnectionError("Connexion refusée"),
    ):
        result = client.get("/api/v1/config/llm")

        assert result["status_code"] == 0
        assert result["data"] == "Connection error"


def test_api_client_other_request_error_is_returned():
    """Les autres erreurs Requests sont converties en résultat exploitable par l'UI."""
    client = APIClient("http://localhost:5000")
    error = requests.exceptions.RequestException("invalid request")

    with patch.object(client.session, "request", side_effect=error):
        assert client.get("/health") == {"status_code": 0, "data": "invalid request"}


def test_api_client_merges_custom_headers_and_honors_explicit_timeout():
    """Le token complète les en-têtes fournis et un timeout explicite reste prioritaire."""
    client = APIClient("http://localhost:5000", timeout=30)
    st.session_state["access_token"] = "session-token"
    st.session_state["llm_timeout"] = "90"
    response = MagicMock(status_code=200, reason="OK", text="ok")
    response.json.side_effect = ValueError("not json")

    with patch.object(client.session, "request", return_value=response) as mock_request:
        result = client.get("/health", headers={"Accept": "application/json"}, timeout=4)

    assert result == {"status_code": 200, "data": "ok"}
    assert mock_request.call_args.kwargs["headers"] == {
        "Accept": "application/json",
        "X-Auth-Token": "session-token",
    }
    assert mock_request.call_args.kwargs["timeout"] == 4


def test_api_client_fallback_on_non_json_response():
    """Vérifier que le client retourne le corps textuel si la réponse n'est pas du JSON valide (ex: 502 Bad Gateway)."""
    client = APIClient("http://localhost:5000")

    mock_response = MagicMock()
    mock_response.status_code = 502
    mock_response.json.side_effect = ValueError("Invalid JSON")
    mock_response.text = "<html>502 Bad Gateway</html>"

    with patch.object(client.session, "request", return_value=mock_response):
        result = client.get("/health")

        assert result["status_code"] == 502
        assert result["data"] == "<html>502 Bad Gateway</html>"
