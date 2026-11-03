"""Tests Streamlit de app.py avec AppTest."""
from pathlib import Path
from unittest.mock import patch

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
    # Vérifier que le statut affiche bien SSPCloud
    assert any("SSPCloud (API ENSAI)" in str(i.value) for i in at.info)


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
