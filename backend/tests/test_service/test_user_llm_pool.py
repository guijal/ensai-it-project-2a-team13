import time
from unittest.mock import MagicMock, patch

import pytest
from src.business_object.user_llm_config import UserLlmConfig
from src.service.detection_service import DetectionService
from src.service.llm.llm_client_pool import UserLlmPool
from src.service.llm.llm_detector import LlmDetector
from src.service.llm.url_validator import validate_llm_url


def test_url_validator_rejects_ssrf():
    # Loopback non-standard port forbidden
    with pytest.raises(ValueError, match="Port local non autorisé"):
        validate_llm_url("http://127.0.0.1:5432/v1")

    # Cloud metadata forbidden
    with pytest.raises(ValueError, match="Accès interdit à l'adresse de métadonnées"):
        validate_llm_url("http://169.254.169.254/latest/meta-data/")

    # Empty url forbidden
    with pytest.raises(ValueError, match="ne peut pas être vide"):
        validate_llm_url("")

    # Valid loopback Ollama allowed
    validate_llm_url("http://127.0.0.1:11434")
    validate_llm_url("http://localhost:11434/v1")
    validate_llm_url("https://llm.lab.sspcloud.fr/api")


def test_user_llm_pool_lru_and_invalidation():
    mock_dao = MagicMock()
    mock_dao.get_by_user_id.side_effect = lambda uid: UserLlmConfig(
        id_utilisateur=uid,
        provider="Ollama (local)",
        base_url="http://127.0.0.1:11434",
        model=f"model-for-user-{uid}",
        timeout=30.0,
    )

    default_det = MagicMock(spec=LlmDetector)
    pool = UserLlmPool(default_detector=default_det, max_size=2, ttl_seconds=60.0, dao=mock_dao)

    # User None returns default
    assert pool.get_detector(None) == default_det

    # User 1 loaded
    det1 = pool.get_detector(1)
    assert det1.client.model == "model-for-user-1"
    assert len(pool._pool) == 1

    # User 2 loaded
    det2 = pool.get_detector(2)
    assert det2.client.model == "model-for-user-2"
    assert len(pool._pool) == 2

    # User 3 loaded -> User 1 evicted because max_size=2
    det3 = pool.get_detector(3)
    assert len(pool._pool) == 2
    assert 1 not in pool._pool
    assert 2 in pool._pool
    assert 3 in pool._pool

    # Invalidate user 2
    pool.invalidate(2)
    assert 2 not in pool._pool


def test_detection_service_with_user_id():
    mock_dao = MagicMock()
    mock_dao.get_by_user_id.return_value = UserLlmConfig(
        id_utilisateur=10,
        provider="SSPCloud (vLLM)",
        base_url="https://llm.lab.sspcloud.fr/api",
        model="custom-mistral",
        timeout=25.0,
        api_key="secret-token",
    )

    service = DetectionService(dao=mock_dao)

    cfg = service.get_llm_config(user_id=10)
    assert cfg["is_custom"] is True
    assert cfg["model"] == "custom-mistral"
    assert cfg["has_api_key"] is True
    assert cfg["api_key_masked"] == "sec...oken"

    # Reset configuration
    service.reset_llm_config(user_id=10)
    mock_dao.delete_by_user_id.assert_called_once_with(10)
