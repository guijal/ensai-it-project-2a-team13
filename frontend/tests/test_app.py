"""Tests Streamlit de app.py avec AppTest."""

from pathlib import Path
from unittest.mock import patch

import pytest
from streamlit.testing.v1 import AppTest

APP_PATH = str(Path(__file__).resolve().parents[1] / "src" / "app.py")


def test_app_renders_with_ollama():
    """Vérifie l'affichage de l'accueil lorsque le backend est sur Ollama."""
    at = AppTest.from_file(APP_PATH, default_timeout=10)

    def custom_get(path, *args, **kwargs):
        if path == "/health":
            return {"status_code": 200, "data": {"status": "ok"}}
        if path == "/api/v1/config/llm":
            return {
                "status_code": 200,
                "data": {
                    "base_url": "http://127.0.0.1:11434",
                    "model": "qwen3.5:2b",
                },
            }
        return {"status_code": 404, "data": "Not found"}

    with patch("utils.api_client.api_client.get", side_effect=custom_get):
        at.run()

    assert not at.exception
    assert any("Anonymia" in str(t.value) for t in at.title)
    # Vérifier que le statut affiche bien Ollama
    assert any("Ollama (local)" in str(i.value) for i in at.info)


def test_app_renders_with_sspcloud():
    """Vérifie l'affichage de l'accueil lorsque le backend est sur SSPCloud."""
    at = AppTest.from_file(APP_PATH, default_timeout=10)

    def custom_get(path, *args, **kwargs):
        if path == "/health":
            return {"status_code": 200, "data": {"status": "ok"}}
        if path == "/api/v1/config/llm":
            return {
                "status_code": 200,
                "data": {
                    "base_url": "https://llm.lab.sspcloud.fr/api",
                    "model": "mistral-7b-instruct",
                },
            }
        return {"status_code": 404, "data": "Not found"}

    with patch("utils.api_client.api_client.get", side_effect=custom_get):
        at.run()

    assert not at.exception
    # Vérifier que le statut affiche bien Cloud souverain
    assert any("Cloud souverain" in str(i.value) for i in at.info)


def test_app_quick_access_buttons_exist():
    """Vérifie la présence des 4 boutons d'accès rapide."""
    at = AppTest.from_file(APP_PATH, default_timeout=10)

    with patch("utils.api_client.api_client.get", return_value={"status_code": 200, "data": {}}):
        at.run()

    button_labels = [b.label for b in at.button]
    assert "Lancer un caviardage" in button_labels
    assert "Consulter l'historique d'audit" in button_labels
    assert "Configurer le modele" in button_labels
    assert "Panneau d'administration" in button_labels


def test_app_backend_and_llm_status_fallbacks():
    """L'accueil affiche une panne backend et conserve un fournisseur par défaut si la config échoue."""
    at = AppTest.from_file(APP_PATH, default_timeout=10)

    def failing_get(path, *args, **kwargs):
        if path == "/health":
            return {"status_code": 503, "data": "maintenance"}
        raise RuntimeError("configuration service unavailable")

    with patch("utils.api_client.api_client.get", side_effect=failing_get):
        at.run()

    assert not at.exception
    assert any(
        "API Backend" in str(error.value) and "maintenance" in str(error.value)
        for error in at.error
    )
    assert any("Ollama (local)" in str(info.value) for info in at.info)


def test_app_authenticated_session_and_invalid_llm_config_fallback():
    """La page d'accueil restitue l'identité en session et garde le fournisseur par défaut."""
    at = AppTest.from_file(APP_PATH, default_timeout=10)
    at.session_state["access_token"] = "token"
    at.session_state["current_user"] = {"email": "user@ensai.fr", "role": "utilisateur"}

    def custom_get(path, *args, **kwargs):
        if path == "/health":
            return {"status_code": 200, "data": {}}
        return {"status_code": 502, "data": "unavailable"}

    with patch("utils.api_client.api_client.get", side_effect=custom_get):
        at.run()

    assert not at.exception
    assert any(
        "Session active" in str(info.value) and "user@ensai.fr" in str(info.value)
        for info in at.info
    )
    assert any("Ollama (local)" in str(info.value) for info in at.info)


@pytest.mark.parametrize(
    ("label", "destination"),
    [
        ("Lancer un caviardage", "pages/2_Caviardage.py"),
        ("Consulter l'historique d'audit", "pages/3_Historique_Audit.py"),
        ("Configurer le modele", "pages/5_Configuration.py"),
        ("Panneau d'administration", "pages/4_Administration.py"),
    ],
)
def test_app_quick_access_navigation(label, destination):
    """Chaque raccourci de l'accueil ouvre la page qui lui correspond."""
    at = AppTest.from_file(APP_PATH, default_timeout=10)
    with patch("utils.api_client.api_client.get", return_value={"status_code": 200, "data": {}}):
        at.run()
        with patch("streamlit.switch_page") as switch_page:
            next(button for button in at.button if button.label == label).click().run()

    assert not at.exception
    switch_page.assert_called_once_with(destination)
