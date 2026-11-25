"""
Tests unitaires de l'initialisation des logs et du suivi de navigation inter-pages du Frontend.
"""

import logging
from unittest.mock import patch

import pytest
import streamlit as st

from utils.log_init import get_page_logger, initialize_logs


@pytest.fixture(autouse=True)
def clean_streamlit_session():
    """Nettoie la session Streamlit avant et après chaque test."""
    for key in ["last_navigated_page", "logger"]:
        if key in st.session_state:
            del st.session_state[key]
    yield
    for key in ["last_navigated_page", "logger"]:
        if key in st.session_state:
            del st.session_state[key]


def test_get_page_logger_initial_navigation():
    """Vérifier l'initialisation du logger de page et la mémorisation de la première page visitée."""
    logger = get_page_logger("Accueil")

    assert st.session_state.last_navigated_page == "Accueil"
    assert st.session_state.logger == logger
    assert isinstance(logger, logging.Logger)
    assert logger.name == "Accueil"


def test_get_page_logger_page_transition():
    """Vérifier la transition entre deux pages différentes et la mise à jour du logger de session."""
    # Première page
    get_page_logger("Accueil")
    assert st.session_state.last_navigated_page == "Accueil"

    # Transition vers la page de caviardage
    new_logger = get_page_logger("Caviardage")

    assert st.session_state.last_navigated_page == "Caviardage"
    assert st.session_state.logger == new_logger
    assert new_logger.name == "Caviardage"


def test_get_page_logger_same_page_idempotent():
    """Vérifier que réinterroger la même page ne réinitialise pas le logger inutilement."""
    logger_1 = get_page_logger("Configuration")
    logger_2 = get_page_logger("Configuration")

    assert logger_1 is logger_2
    assert st.session_state.last_navigated_page == "Configuration"


def test_initialize_logs():
    """Vérifier l'initialisation globale des logs avec le fichier YAML."""
    mock_config = {
        "version": 1,
        "formatters": {"simple": {"format": "%(message)s"}},
        "handlers": {"console": {"class": "logging.StreamHandler"}},
        "root": {"level": "INFO", "handlers": ["console"]},
    }

    with (
        patch("pathlib.Path.mkdir"),
        patch("yaml.safe_load", return_value=mock_config),
        patch("logging.config.dictConfig") as mock_dict_config,
        patch("logging.info") as mock_log,
        patch("builtins.open"),
    ):
        initialize_logs("StreamlitApp")

        mock_dict_config.assert_called_once_with(mock_config)
        assert any(
            "Launch FRONTEND : StreamlitApp" in str(call) for call in mock_log.call_args_list
        )
