"""
Tests unitaires de la gestion et du masquage des variables d'environnement du Frontend.
"""

from unittest.mock import MagicMock, patch

from utils.env_variables import display_values, load_environment_variables, mask_value


def test_mask_value_sensitive_keys():
    """Vérifier que les clés sensibles (mot de passe, clé secrète, jeton) sont masquées."""
    assert mask_value("BACKEND_SECRET_KEY", "super_secret_123") == "*******"
    assert mask_value("DB_PASSWORD", "admin_pwd") == "*******"
    assert mask_value("JWT_TOKEN", "eyJhbGciOi...") == "*******"
    assert mask_value("API_KEY", "key_998877") == "*******"


def test_mask_value_non_sensitive_keys():
    """Vérifier que les variables standards restent lisibles en clair."""
    assert mask_value("BACKEND_URL", "http://localhost:5000") == "http://localhost:5000"
    assert mask_value("BACKEND_TIMEOUT", "120") == "120"
    assert mask_value("APP_ENV", "production") == "production"
    assert mask_value("PORT", "8000") == "8000"


def test_display_values_filtering():
    """Tester le filtrage par inclusion et exclusion de préfixes."""
    mock_env = {
        "BACKEND_URL": "http://localhost:5000",
        "BACKEND_TOKEN": "secret_token_123",
        "FRONTEND_PORT": "8000",
        "OTHER_VAR": "value",
    }

    with patch("dotenv.dotenv_values", return_value=mock_env), patch("logging.info") as mock_log:
        # 1. Filtre par include_prefix
        display_values(include_prefix="BACKEND_")
        logged_msgs = [call.args[0] for call in mock_log.call_args_list]
        assert "BACKEND_URL=http://localhost:5000" in logged_msgs
        assert "BACKEND_TOKEN=*******" in logged_msgs
        assert not any("FRONTEND" in msg for msg in logged_msgs)

    with patch("dotenv.dotenv_values", return_value=mock_env), patch("logging.info") as mock_log:
        # 2. Filtre par exclude_prefix
        display_values(exclude_prefix="BACKEND_")
        logged_msgs = [call.args[0] for call in mock_log.call_args_list]
        assert "FRONTEND_PORT=8000" in logged_msgs
        assert "OTHER_VAR=value" in logged_msgs
        assert not any("BACKEND_URL" in msg for msg in logged_msgs)


def test_load_environment_variables_success_and_failure():
    """Tester le chargement du fichier .env et la journalisation du statut."""
    with patch("dotenv.load_dotenv", return_value=True), patch("logging.info") as mock_log:
        load_environment_variables()
        mock_log.assert_called_with("Load environment variables: SUCCES")

    with patch("dotenv.load_dotenv", return_value=False), patch("logging.info") as mock_log:
        load_environment_variables()
        mock_log.assert_called_with("Load environment variables: FAIL")
