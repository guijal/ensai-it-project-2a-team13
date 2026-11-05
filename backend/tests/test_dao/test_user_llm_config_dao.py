from unittest.mock import MagicMock, patch

import pytest
from src.business_object.user_llm_config import UserLlmConfig
from src.dao.user_llm_config_dao import UserLlmConfigDao
from src.utils.crypto_utils import decrypt_secret, encrypt_secret, mask_secret


def test_crypto_utils_encrypt_decrypt():
    plain = "sk-secret-token-123456789"
    encrypted = encrypt_secret(plain)
    assert encrypted is not None
    assert encrypted != plain
    decrypted = decrypt_secret(encrypted)
    assert decrypted == plain


def test_crypto_utils_mask_secret():
    assert mask_secret(None) is None
    assert mask_secret("") is None
    assert mask_secret("short") == "********"
    assert mask_secret("sk-123456789abcdef") == "sk-...cdef"


def test_user_llm_config_dao_get_by_user_id_found():
    encrypted_key = encrypt_secret("my-api-key")
    mock_row = {
        "id_config": 1,
        "id_utilisateur": 42,
        "provider": "SSPCloud (vLLM)",
        "base_url": "https://llm.lab.sspcloud.fr",
        "model": "mistral-7b",
        "timeout": 45.0,
        "api_key_encrypted": encrypted_key,
        "date_modification": None,
    }

    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = mock_row
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.user_llm_config_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = UserLlmConfigDao()
        config = dao.get_by_user_id(42)

        assert config is not None
        assert config.id_utilisateur == 42
        assert config.provider == "SSPCloud (vLLM)"
        assert config.base_url == "https://llm.lab.sspcloud.fr"
        assert config.model == "mistral-7b"
        assert config.timeout == 45.0
        assert config.api_key == "my-api-key"


def test_user_llm_config_dao_get_by_user_id_not_found():
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = None
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.user_llm_config_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = UserLlmConfigDao()
        config = dao.get_by_user_id(999)

        assert config is None


def test_user_llm_config_dao_delete():
    mock_cursor = MagicMock()
    mock_cursor.rowcount = 1
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("src.dao.user_llm_config_dao.DBConnection") as mock_db:
        mock_db.return_value.connection.__enter__.return_value = mock_conn
        dao = UserLlmConfigDao()
        result = dao.delete_by_user_id(42)

        assert result is True
        mock_cursor.execute.assert_called_once()


def test_user_llm_config_dao_upsert_retains_key_when_masked():
    dao = UserLlmConfigDao()
    existing = UserLlmConfig(
        id_utilisateur=10,
        provider="SSPCloud (vLLM)",
        base_url="https://llm.lab.sspcloud.fr",
        model="mistral-7b",
        timeout=30.0,
        api_key="real-secret-key-12345",
    )

    with patch.object(dao, "get_by_user_id") as mock_get:
        mock_get.side_effect = [
            existing,  # First call before upsert
            UserLlmConfig(
                id_utilisateur=10,
                provider="SSPCloud (vLLM)",
                base_url="https://llm.lab.sspcloud.fr",
                model="mistral-8b",
                timeout=40.0,
                api_key="real-secret-key-12345",
            ),
        ]
        with patch("src.dao.user_llm_config_dao.DBConnection") as mock_db:
            mock_cursor = MagicMock()
            mock_conn = MagicMock()
            mock_conn.cursor.return_value.__enter__.return_value = mock_cursor
            mock_db.return_value.connection.__enter__.return_value = mock_conn

            res = dao.upsert(
                id_utilisateur=10,
                provider="SSPCloud (vLLM)",
                base_url="https://llm.lab.sspcloud.fr",
                model="mistral-8b",
                timeout=40.0,
                api_key="rea...2345",  # Masked!
            )

            assert res.model == "mistral-8b"
            assert res.api_key == "real-secret-key-12345"


def test_er2_1_user_llm_config_repr_does_not_leak_key():
    """Vérifie que la représentation de UserLlmConfig ne fait pas fuiter la clé d'API (ER2-1)."""
    cfg = UserLlmConfig(
        id_utilisateur=42,
        provider="SSPCloud",
        base_url="https://llm.lab.sspcloud.fr",
        model="mistral-7b",
        api_key="sk-live-super-secret-key-12345",
    )
    repr_str = repr(cfg)
    str_str = str(cfg)
    assert "sk-live-super-secret-key-12345" not in repr_str
    assert "sk-live-super-secret-key-12345" not in str_str
    assert "api_key='***'" in repr_str


def test_er2_2_production_requires_db_encryption_key(monkeypatch):
    """Vérifie qu'en production, le démarrage échoue sans DB_ENCRYPTION_KEY (ER2-2)."""
    monkeypatch.setenv("ENV", "production")
    monkeypatch.delenv("DB_ENCRYPTION_KEY", raising=False)
    monkeypatch.delenv("SECRET_KEY", raising=False)

    from src.utils.crypto_utils import _get_fernet_key
    with pytest.raises(RuntimeError, match="DB_ENCRYPTION_KEY obligatoire"):
        _get_fernet_key()
