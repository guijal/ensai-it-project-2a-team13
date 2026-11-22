"""Tests Streamlit de la page 5_Configuration.py avec AppTest."""

from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

CONFIG_PAGE_PATH = str(Path(__file__).resolve().parents[1] / "src" / "pages" / "5_Configuration.py")


def _set_authenticated_session(at: AppTest, role: str = "administrateur"):
    at.session_state["access_token"] = "valid_token"
    at.session_state["user_role"] = role
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@anonymia.ensai.fr",
        "role": role,
    }


def test_config_page_renders_with_ollama_backend():
    """Si le backend est configuré sur Ollama, le choix affiché est Ollama (local)."""
    at = AppTest.from_file(CONFIG_PAGE_PATH, default_timeout=10)
    _set_authenticated_session(at)

    mock_config = {
        "status_code": 200,
        "data": {
            "base_url": "http://127.0.0.1:11434",
            "model": "qwen3.5:2b",
            "timeout": 30.0,
            "is_available": True,
            "installed_models": ["qwen3.5:2b"],
            "is_custom": False,
        },
    }

    with patch("utils.api_client.api_client.get", return_value=mock_config):
        at.run()

    assert not at.exception
    radio = at.radio[0]
    assert radio.value == "Ollama (local)"
    assert at.session_state["llm_provider"] == "Ollama (local)"


def test_config_page_renders_with_sspcloud_backend():
    """Si le backend est configuré sur SSPCloud, la page sélectionne automatiquement SSPCloud."""
    at = AppTest.from_file(CONFIG_PAGE_PATH, default_timeout=10)
    _set_authenticated_session(at)

    mock_config = {
        "status_code": 200,
        "data": {
            "base_url": "https://llm.lab.sspcloud.fr/api",
            "model": "mistral-7b-instruct",
            "timeout": 45.0,
            "is_available": True,
            "installed_models": [],
            "is_custom": True,
            "has_api_key": True,
            "api_key_masked": "ssp...oken",
        },
    }

    with patch("utils.api_client.api_client.get", return_value=mock_config):
        at.run()

    assert not at.exception
    radio = at.radio[0]
    assert radio.value == "Cloud souverain"
    assert at.session_state["llm_provider"] == "Cloud souverain"

    # Vérifie que les champs textuels reprennent bien la config SSPCloud du backend
    text_values = [ti.value for ti in at.text_input]
    assert "https://llm.lab.sspcloud.fr/api" in text_values
    assert "mistral-7b-instruct" in text_values


def test_config_page_save_sspcloud():
    """Vérifie l'enregistrement d'une configuration SSPCloud."""
    at = AppTest.from_file(CONFIG_PAGE_PATH, default_timeout=10)
    _set_authenticated_session(at)

    mock_config = {
        "status_code": 200,
        "data": {
            "base_url": "https://llm.lab.sspcloud.fr/api",
            "model": "mistral-7b-instruct",
            "timeout": 45.0,
            "is_available": True,
            "installed_models": [],
            "is_custom": False,
        },
    }

    with patch("utils.api_client.api_client.get", return_value=mock_config):
        at.run()

        save_btn = next(b for b in at.button if "Enregistrer" in b.label)
        with patch("utils.api_client.api_client.post") as mock_post:
            mock_post.return_value = {
                "status_code": 200,
                "data": {
                    "base_url": "https://llm.lab.sspcloud.fr/api",
                    "model": "mistral-7b-instruct",
                    "timeout": 45.0,
                    "is_available": True,
                },
            }
            save_btn.click().run()

            assert mock_post.called
            payload = mock_post.call_args[1].get("json", {})
            assert payload.get("base_url") == "https://llm.lab.sspcloud.fr/api"
            assert payload.get("model") == "mistral-7b-instruct"

    assert not at.exception
    assert at.success
    assert at.session_state["llm_provider"] == "Cloud souverain"


def test_config_page_reset_button():
    """Vérifie le fonctionnement du bouton de réinitialisation."""
    at = AppTest.from_file(CONFIG_PAGE_PATH, default_timeout=10)
    _set_authenticated_session(at)

    mock_config = {
        "status_code": 200,
        "data": {
            "base_url": "https://llm.lab.sspcloud.fr/api",
            "model": "mistral-7b-instruct",
            "timeout": 45.0,
            "is_available": True,
            "is_custom": True,
        },
    }

    with patch("utils.api_client.api_client.get", return_value=mock_config):
        at.run()

        reset_btn = next(b for b in at.button if "Réinitialiser" in b.label)
        with patch("utils.api_client.api_client.delete") as mock_delete:
            mock_delete.return_value = {
                "status_code": 200,
                "data": {
                    "base_url": "http://127.0.0.1:11434",
                    "model": "qwen3.5:2b",
                    "timeout": 30.0,
                    "is_custom": False,
                },
            }
            reset_btn.click().run()
            assert mock_delete.called

    assert not at.exception


def test_config_page_save_error():
    """Une erreur API à l'enregistrement reste visible dans la page."""
    at = AppTest.from_file(CONFIG_PAGE_PATH, default_timeout=10)
    _set_authenticated_session(at)
    config = {
        "status_code": 200,
        "data": {"base_url": "http://127.0.0.1:11434", "model": "qwen3.5:2b", "timeout": 30},
    }

    with patch("utils.api_client.api_client.get", return_value=config):
        at.run()
        save = next(button for button in at.button if button.label == "Enregistrer pour mon profil")
        with patch(
            "utils.api_client.api_client.post",
            return_value={"status_code": 503, "data": "service down"},
        ):
            save.click().run()

    assert not at.exception
    assert any("Echec de la mise a jour" in str(error.value) for error in at.error)


def test_config_page_reset_error():
    """Un échec de réinitialisation ne doit pas annoncer un succès."""
    at = AppTest.from_file(CONFIG_PAGE_PATH, default_timeout=10)
    _set_authenticated_session(at)
    config = {
        "status_code": 200,
        "data": {"base_url": "http://127.0.0.1:11434", "model": "qwen3.5:2b", "timeout": 30},
    }

    with patch("utils.api_client.api_client.get", return_value=config):
        at.run()
        reset = next(button for button in at.button if button.label == "Réinitialiser")
        with patch(
            "utils.api_client.api_client.delete",
            return_value={"status_code": 500, "data": "backend error"},
        ):
            reset.click().run()

    assert not at.exception
    assert any("Échec de la réinitialisation" in str(error.value) for error in at.error)
    assert not any("Configuration réinitialisée" in str(success.value) for success in at.success)


def test_config_page_connectivity_success_and_unavailable():
    """Les diagnostics distinguent une connexion opérationnelle d'un modèle indisponible."""
    at = AppTest.from_file(CONFIG_PAGE_PATH, default_timeout=10)
    _set_authenticated_session(at)
    config = {
        "status_code": 200,
        "data": {"base_url": "http://127.0.0.1:11434", "model": "qwen3.5:2b", "timeout": 30},
    }

    with patch("utils.api_client.api_client.get", return_value=config):
        at.run()
        test_button = next(
            button for button in at.button if button.label == "Tester la connectivité LLM"
        )
        with patch(
            "utils.api_client.api_client.post",
            return_value={
                "status_code": 200,
                "data": {"success": True, "latency_ms": 12, "message": "pong"},
            },
        ):
            test_button.click().run()
        assert any("modèle en ligne" in str(success.value) for success in at.success)

        test_button = next(
            button for button in at.button if button.label == "Tester la connectivité LLM"
        )
        with patch(
            "utils.api_client.api_client.post",
            return_value={
                "status_code": 200,
                "data": {"success": False, "latency_ms": 40, "message": "model missing"},
            },
        ):
            test_button.click().run()

    assert not at.exception
    assert any("Modèle non joignable" in str(warning.value) for warning in at.warning)


def test_config_page_connectivity_backend_error():
    """Une erreur backend durant le test de connectivité est signalée clairement."""
    at = AppTest.from_file(CONFIG_PAGE_PATH, default_timeout=10)
    _set_authenticated_session(at)
    config = {
        "status_code": 200,
        "data": {"base_url": "http://127.0.0.1:11434", "model": "qwen3.5:2b", "timeout": 30},
    }

    with patch("utils.api_client.api_client.get", return_value=config):
        at.run()
        test_button = next(
            button for button in at.button if button.label == "Tester la connectivité LLM"
        )
        with patch(
            "utils.api_client.api_client.post",
            return_value={"status_code": 503, "data": "unavailable"},
        ):
            test_button.click().run()

    assert not at.exception
    assert any("Impossible de joindre l'API backend" in str(error.value) for error in at.error)


def test_config_page_renders_for_regular_user_with_ollama_description_only():
    """Un utilisateur standard n'a pas accès aux champs de saisie technique Ollama, mais voit la description."""
    at = AppTest.from_file(CONFIG_PAGE_PATH, default_timeout=10)
    _set_authenticated_session(at, role="utilisateur")
    config = {
        "status_code": 200,
        "data": {
            "base_url": "http://127.0.0.1:11434",
            "model": "qwen3.5:2b",
            "timeout": 30,
            "is_available": True,
            "is_custom": False,
        },
    }

    with patch("utils.api_client.api_client.get", return_value=config):
        at.run()

    assert not at.exception
    # Pas de champ d'URL ni de bouton actualiser pour un utilisateur
    labels = [ti.label for ti in at.text_input]
    assert "URL d'écoute Ollama :" not in labels
    assert not any("Actualiser" in b.label for b in at.button)
    # L'encadré informatif est présent
    assert any("Modèle souverain de l'organisation" in str(info.value) for info in at.info)


def test_config_page_supervisor_has_same_view_as_regular_user():
    """Un superviseur dispose de la même interface épurée qu'un utilisateur standard."""
    at = AppTest.from_file(CONFIG_PAGE_PATH, default_timeout=10)
    _set_authenticated_session(at, role="superviseur")
    config = {
        "status_code": 200,
        "data": {
            "base_url": "http://127.0.0.1:11434",
            "model": "qwen3.5:2b",
            "timeout": 30,
            "is_available": True,
            "is_custom": False,
        },
    }

    with patch("utils.api_client.api_client.get", return_value=config):
        at.run()

    assert not at.exception
    labels = [ti.label for ti in at.text_input]
    assert "URL d'écoute Ollama :" not in labels
    assert not any("Actualiser" in b.label for b in at.button)
    assert any("Modèle souverain de l'organisation" in str(info.value) for info in at.info)


def test_config_page_regular_user_save_and_test_connectivity():
    """Un utilisateur peut sauvegarder le modèle local et tester la connectivité."""
    at = AppTest.from_file(CONFIG_PAGE_PATH, default_timeout=10)
    _set_authenticated_session(at, role="utilisateur")
    config = {
        "status_code": 200,
        "data": {
            "base_url": "http://127.0.0.1:11434",
            "model": "qwen3.5:2b",
            "timeout": 30,
            "is_available": True,
            "is_custom": False,
        },
    }

    with patch("utils.api_client.api_client.get", return_value=config):
        at.run()

        # Sauvegarder
        save_btn = next(b for b in at.button if "Enregistrer" in b.label)
        with patch("utils.api_client.api_client.delete") as mock_del:
            mock_del.return_value = {
                "status_code": 200,
                "data": {
                    "base_url": "http://127.0.0.1:11434",
                    "model": "qwen3.5:2b",
                    "is_available": True,
                },
            }
            save_btn.click().run()
            assert mock_del.called

        # Tester la connectivité
        test_btn = next(b for b in at.button if "Tester la connectivité" in b.label)
        with patch("utils.api_client.api_client.post") as mock_test:
            mock_test.return_value = {
                "status_code": 200,
                "data": {"success": True, "latency_ms": 15, "message": "OK"},
            }
            test_btn.click().run()
            assert mock_test.called

    assert not at.exception
    assert any("modèle en ligne" in str(s.value) for s in at.success)
