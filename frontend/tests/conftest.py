"""Fixtures pytest pour isoler les tests Streamlit du frontend."""

import logging
from unittest.mock import patch

import pytest

from utils.api_client import api_client

# Silence noisy bare-mode ScriptRunContext warnings emitted by Streamlit during unit tests
for _noisy_logger in (
    "streamlit.runtime.scriptrunner_utils.script_run_context",
    "streamlit.runtime.state.session_state_proxy",
):
    logging.getLogger(_noisy_logger).setLevel(logging.ERROR)


@pytest.fixture(autouse=True)
def default_setup_status_initialized():
    """Garantit l'étanchéité des tests frontend par rapport à un éventuel serveur backend local.

    Par défaut, la plateforme est considérée comme initialisée (is_initialized: True)
    afin que les formulaires de connexion standard soient testés de façon déterministe.
    Les tests dédiés au Setup Wizard surchargent explicitement ce mock avec is_initialized: False.
    """
    orig_get = api_client.get

    def safe_get(path, *args, **kwargs):
        if path in ("/api/v1/setup/status", "/setup/status"):
            return {"status_code": 200, "data": {"is_initialized": True}}
        return orig_get(path, *args, **kwargs)

    with patch.object(api_client, "get", side_effect=safe_get):
        yield
