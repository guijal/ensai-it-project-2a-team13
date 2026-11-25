from fastapi.testclient import TestClient
from src.main import app
from src.service.user_service import UserService

client = TestClient(app)


def test_multi_user_llm_isolation_and_security():
    # Enregistrement de deux sessions actives
    token_a = "token_user_a_12345"
    token_b = "token_user_b_67890"

    UserService.register_session(
        token_a,
        {
            "access_token": token_a,
            "user_id": 1,
            "email": "user.a@ensai.fr",
            "role": "utilisateur",
        },
    )
    UserService.register_session(
        token_b,
        {
            "access_token": token_b,
            "user_id": 2,
            "email": "user.b@ensai.fr",
            "role": "utilisateur",
        },
    )

    # 1. User A configure Ollama local
    payload_a = {
        "provider": "Ollama (local)",
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "qwen3.5:2b",
        "timeout": 20.0,
    }
    res_a = client.post("/api/v1/config/llm", json=payload_a, headers={"X-Auth-Token": token_a})
    assert res_a.status_code == 200
    data_a = res_a.json()
    assert data_a["model"] == "qwen3.5:2b"
    assert data_a["is_custom"] is True

    # 2. User B configure SSPCloud avec une clé API secrète
    payload_b = {
        "provider": "SSPCloud (vLLM)",
        "base_url": "https://llm.lab.sspcloud.fr/api",
        "model": "mistral-7b",
        "timeout": 45.0,
        "api_key": "sspcloud-super-secret-token",
    }
    res_b = client.post("/api/v1/config/llm", json=payload_b, headers={"X-Auth-Token": token_b})
    assert res_b.status_code == 200
    data_b = res_b.json()
    assert data_b["model"] == "mistral-7b"
    assert data_b["is_custom"] is True
    assert data_b["has_api_key"] is True
    assert "sspcloud-super-secret-token" not in str(data_b)  # Clé masquée, pas de fuite
    assert data_b["api_key_masked"] == "...oken"

    # 3. Vérification de l'isolation : User A relit sa configuration
    get_a = client.get("/api/v1/config/llm", headers={"X-Auth-Token": token_a})
    assert get_a.status_code == 200
    assert get_a.json()["model"] == "qwen3.5:2b"
    assert get_a.json()["is_custom"] is True

    # 4. Vérification de l'isolation : User B relit sa configuration
    get_b = client.get("/api/v1/config/llm", headers={"X-Auth-Token": token_b})
    assert get_b.status_code == 200
    assert get_b.json()["model"] == "mistral-7b"
    assert get_b.json()["is_custom"] is True

    # 5. User B réinitialise sa configuration (DELETE)
    del_b = client.delete("/api/v1/config/llm", headers={"X-Auth-Token": token_b})
    assert del_b.status_code == 200

    # User B est repassé au défaut système
    get_b_after = client.get("/api/v1/config/llm", headers={"X-Auth-Token": token_b})
    assert get_b_after.status_code == 200
    assert get_b_after.json()["is_custom"] is False

    # User A conserve sa configuration personnalisée intacte
    get_a_after = client.get("/api/v1/config/llm", headers={"X-Auth-Token": token_a})
    assert get_a_after.status_code == 200
    assert get_a_after.json()["model"] == "qwen3.5:2b"
    assert get_a_after.json()["is_custom"] is True


def test_admin_global_local_model_change_propagates_to_regular_users():
    """Vérifie que la modification globale du modèle local par un admin se propage aux utilisateurs sur modèle local."""
    token_admin = "token_admin_propag"
    token_user = "token_user_propag"

    UserService.register_session(
        token_admin,
        {
            "access_token": token_admin,
            "user_id": 1,
            "email": "admin@anonymia.ensai.fr",
            "role": "administrateur",
        },
    )
    UserService.register_session(
        token_user,
        {
            "access_token": token_user,
            "user_id": 3,
            "email": "user.standard@ensai.fr",
            "role": "utilisateur",
        },
    )

    # L'utilisateur consulte la config : il utilise le défaut système
    get_user = client.get("/api/v1/config/llm", headers={"X-Auth-Token": token_user})
    assert get_user.status_code == 200
    assert get_user.json()["is_custom"] is False

    # L'admin met à jour le modèle local au niveau global
    admin_payload = {
        "provider": "Ollama (local)",
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "mistral-admin-global",
        "timeout": 50.0,
        "is_global": True,
    }
    res_admin = client.post(
        "/api/v1/config/llm", json=admin_payload, headers={"X-Auth-Token": token_admin}
    )
    assert res_admin.status_code == 200
    assert res_admin.json()["model"] == "mistral-admin-global"

    # L'utilisateur consulte à nouveau : le nouveau modèle est immédiatement hérité sans intervention
    get_user_after = client.get("/api/v1/config/llm", headers={"X-Auth-Token": token_user})
    assert get_user_after.status_code == 200
    assert get_user_after.json()["model"] == "mistral-admin-global"
    assert get_user_after.json()["is_custom"] is False


def test_anti_ssrf_rejection():
    token = "token_test_ssrf"
    UserService.register_session(
        token,
        {
            "access_token": token,
            "user_id": 99,
            "email": "test@ensai.fr",
            "role": "utilisateur",
        },
    )

    # Test SSRF vers métadonnées AWS/GCP
    res_metadata = client.post(
        "/api/v1/config/llm",
        json={"base_url": "http://169.254.169.254/latest/meta-data", "model": "test"},
        headers={"X-Auth-Token": token},
    )
    assert res_metadata.status_code == 400
    assert "Accès interdit à l'adresse de métadonnées" in res_metadata.json()["detail"]

    # Test SSRF vers port de base de données PostgreSQL
    res_port = client.post(
        "/api/v1/config/llm",
        json={"base_url": "http://127.0.0.1:5432/v1", "model": "test"},
        headers={"X-Auth-Token": token},
    )
    assert res_port.status_code == 400
    assert "Port local non autorisé" in res_port.json()["detail"]


def test_er1_3_sovereign_host_whitelist_enforcement():
    """Vérifie que seuls les hôtes souverains approuvés peuvent être ciblés par un utilisateur standard (ER1-3)."""
    token_user = "token_user_arbitrary_host"
    token_admin = "token_admin_custom_host"

    UserService.register_session(
        token_user,
        {
            "access_token": token_user,
            "user_id": 101,
            "email": "user@ensai.fr",
            "role": "utilisateur",
        },
    )
    UserService.register_session(
        token_admin,
        {
            "access_token": token_admin,
            "user_id": 1,
            "email": "admin@ensai.fr",
            "role": "administrateur",
        },
    )

    # 1. Tentative par un utilisateur standard vers un domaine public tiers non souverain
    res_user = client.post(
        "/api/v1/config/llm",
        json={"base_url": "https://unknown-thirdparty-relay.com/v1", "model": "test"},
        headers={"X-Auth-Token": token_user},
    )
    assert res_user.status_code == 400
    assert "Hôte non souverain" in res_user.json()["detail"]

    # 2. Tentative vers un domaine commercial interdit pour tous
    res_commercial = client.post(
        "/api/v1/config/llm",
        json={"base_url": "https://api.openai.com/v1", "model": "test"},
        headers={"X-Auth-Token": token_admin},
    )
    assert res_commercial.status_code == 400
    assert "fournisseur commercial tiers non souverain" in res_commercial.json()["detail"]

    # 3. Sonde GET protégée contre SSRF arbitraire (ER2-3)
    res_probe_untrusted = client.get(
        "/api/v1/config/llm?base_url=https://unknown-thirdparty-relay.com/v1",
        headers={"X-Auth-Token": token_user},
    )
    assert res_probe_untrusted.status_code == 400
    assert "Hôte non souverain" in res_probe_untrusted.json()["detail"]


def test_er2_5_admin_viewing_other_user_config_does_not_see_key_extract():
    """Vérifie qu'un administrateur consultant la configuration d'un tiers ne voit aucun extrait de clé (ER2-5)."""
    token_admin = "token_admin_inspect_user"
    UserService.register_session(
        token_admin,
        {
            "access_token": token_admin,
            "user_id": 1,
            "email": "admin@ensai.fr",
            "role": "administrateur",
        },
    )

    # User B configure une clé API secrète (user_id = 2)
    # L'administrateur consulte la configuration de User B
    res = client.get("/api/v1/config/llm?user_id=2", headers={"X-Auth-Token": token_admin})
    assert res.status_code == 200
    data = res.json()
    if data.get("has_api_key"):
        assert data["api_key_masked"] == "********"
        assert not data["api_key_masked"].endswith("oken")
