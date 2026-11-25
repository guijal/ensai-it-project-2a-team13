from datetime import datetime
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from src.business_object.user import User, Utilisateur
from src.controller.dependencies import require_administrator, require_supervisor_or_admin
from src.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def admin_session_override():
    admin_user = User(id_utilisateur=99, email="admin@test", mdp_hash="", role="administrateur")
    app.dependency_overrides[require_administrator] = lambda: admin_user
    app.dependency_overrides[require_supervisor_or_admin] = lambda: admin_user
    yield
    app.dependency_overrides.pop(require_administrator, None)
    app.dependency_overrides.pop(require_supervisor_or_admin, None)
    from src.controller.dependencies import require_authenticated_user

    app.dependency_overrides.pop(require_authenticated_user, None)


def test_auth_login_api_success():
    mock_session = {
        "access_token": "token_xyz123",
        "user_id": 1,
        "email": "admin@anonymia.ensai.fr",
        "role": "administrateur",
        "prenom": "Admin",
        "nom": "Principal",
        "organisation": "ENSAI",
    }
    with patch(
        "src.controller.auth_controller.user_service.authenticate", return_value=mock_session
    ):
        res = client.post(
            "/auth/login",
            json={"email": "admin@anonymia.ensai.fr", "password": "correct_password"},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["email"] == "admin@anonymia.ensai.fr"
        assert data["role"] == "administrateur"
        assert data["access_token"] == "token_xyz123"


def test_auth_login_api_failure():
    with patch("src.controller.auth_controller.user_service.authenticate", return_value=None):
        res = client.post(
            "/auth/login",
            json={"email": "inconnu@anonymia.ensai.fr", "password": "wrong"},
        )
        assert res.status_code == 401
        assert (
            "invalides" in res.json()["detail"].lower()
            or "incorrects" in res.json()["detail"].lower()
        )


def test_auth_register_api_success():
    fake_user = Utilisateur(
        id_utilisateur=5,
        email="nouveau@ensai.fr",
        mdp_hash="hash",
        role="utilisateur",
    )
    with patch("src.controller.auth_controller.user_service.register", return_value=fake_user):
        res = client.post(
            "/auth/register",
            json={
                "email": "nouveau@ensai.fr",
                "mdp_hash": "MonMotDePasse123",
                "prenom": "Nouveau",
                "nom": "Membre",
                "organisation": "ENSAI",
            },
        )
        assert res.status_code == 201
        assert res.json()["user_id"] == 5


def test_auth_register_api_duplicate():
    with patch(
        "src.controller.auth_controller.user_service.register",
        side_effect=ValueError("Un compte existe déjà"),
    ):
        res = client.post(
            "/auth/register",
            json={"email": "existant@ensai.fr", "mdp_hash": "password123"},
        )
        assert res.status_code == 400


def test_admin_list_users_api():
    mock_users = [
        User(
            id_utilisateur=1,
            email="admin@ensai.fr",
            mdp_hash="",
            prenom="Admin",
            nom="P",
            role="administrateur",
            organisation="ENSAI",
            actif=True,
            derniere_connexion=datetime(2026, 10, 15, 14, 10),
        )
    ]
    with patch(
        "src.controller.admin_controller.user_service.list_all_users", return_value=mock_users
    ):
        res = client.get("/admin/users")
        assert res.status_code == 200
        data = res.json()
        assert len(data) == 1
        assert data[0]["email"] == "admin@ensai.fr"


def test_admin_update_user_api():
    with patch("src.controller.admin_controller.user_service.update_user_role", return_value=True):
        res = client.put("/admin/users/1", json={"role": "superviseur"})
        assert res.status_code == 200

    with patch(
        "src.controller.admin_controller.user_service.update_user_status", return_value=True
    ):
        res = client.put("/admin/users/1", json={"actif": False})
        assert res.status_code == 200


def test_admin_self_lockout_prevention():
    """Un administrateur ne peut pas désactiver son propre compte ni révoquer son propre rôle admin."""
    # admin connecté = id_utilisateur 99 (défini dans admin_session_override)
    # 1. Tentative d'auto-désactivation -> HTTP 400
    res_deact = client.put("/admin/users/99", json={"actif": False})
    assert res_deact.status_code == 400
    assert "ne pouvez pas désactiver votre propre compte" in res_deact.json()["detail"]

    # 2. Tentative d'auto-rétrogradation de rôle -> HTTP 400
    res_demote = client.put("/admin/users/99", json={"role": "utilisateur"})
    assert res_demote.status_code == 400
    assert "ne pouvez pas révoquer vos propres privilèges" in res_demote.json()["detail"]

    # 3. L'administrateur peut toujours modifier les comptes des tiers (ex: user 10)
    with patch(
        "src.controller.admin_controller.user_service.update_user_status", return_value=True
    ):
        res_other = client.put("/admin/users/10", json={"actif": False})
        assert res_other.status_code == 200


def test_audit_logs_api():
    mock_logs = [
        {
            "id_audit": 1,
            "date_traitement": datetime(2026, 10, 15, 14, 22, 10),
            "email_utilisateur": "agent@ensai.fr",
            "organisation": "ENSAI",
            "doc_hash": "hash123",
            "statut": "Succes",
            "nb_pii": 2,
            "types_pii": "EMAIL (1), TEL (1)",
            "detecteurs": "RegexDetector",
            "nom_fichier": ".txt",
            "strategie": "masking",
            "methode_detection": "hybrid",
            "mode_degrade": False,
            "latence_ms": 50,
        }
    ]
    with patch("src.controller.admin_controller.audit_service.get_logs", return_value=mock_logs):
        res = client.get("/audit/logs")
        assert res.status_code == 200
        data = res.json()
        assert len(data) == 1
        assert data[0]["id"] == 1


def test_admin_db_info_api():
    mock_info = {
        "schema": "project",
        "tables": {"utilisateur": 4, "audit_log": 4},
    }
    with patch(
        "src.controller.admin_controller.db_metadata_service.get_database_info",
        return_value=mock_info,
    ):
        res = client.get("/admin/db/info")
        assert res.status_code == 200
        assert res.json()["schema"] == "project"


def test_admin_db_table_api_success():
    mock_rows = [{"id_utilisateur": 1, "email": "admin@anonymia.ensai.fr"}]
    with patch(
        "src.controller.admin_controller.db_metadata_service.get_table_data", return_value=mock_rows
    ):
        res = client.get("/admin/db/table/utilisateur")
        assert res.status_code == 200
        assert len(res.json()) == 1


def test_admin_db_table_api_invalid():
    res = client.get("/admin/db/table/table_interdite")
    assert res.status_code == 400


def test_admin_routes_reject_requests_without_a_session():
    override = app.dependency_overrides.pop(require_administrator)
    try:
        response = client.get("/admin/users")
        assert response.status_code == 401
    finally:
        app.dependency_overrides[require_administrator] = override


def test_er3_2_logout_endpoint():
    """L'endpoint /auth/logout révoque la session spécifiée par le jeton X-Auth-Token."""
    with patch("src.controller.auth_controller.user_service.logout") as mock_logout:
        res = client.post("/auth/logout", headers={"X-Auth-Token": "token_to_revoke_123"})
        assert res.status_code == 200
        assert res.json()["message"] == "Session révoquée avec succès."
        mock_logout.assert_called_once_with("token_to_revoke_123")


def test_er3_2_require_authenticated_user_enforces_active_and_dynamic_role():
    """require_authenticated_user refuse les comptes inactifs et reflète les changements de rôle."""
    from fastapi import HTTPException
    from src.controller.dependencies import require_authenticated_user
    from src.service.user_service import UserService

    token = "token_er3_2_dyn"
    UserService.register_session(
        token,
        {
            "access_token": token,
            "user_id": 42,
            "email": "agent@ensai.fr",
            "role": "utilisateur",
        },
    )

    # 1. Utilisateur désactivé en base -> doit lever HTTPException 401
    mock_inactive_user = User(
        id_utilisateur=42, email="agent@ensai.fr", mdp_hash="", role="utilisateur", actif=False
    )
    with (
        patch("src.controller.dependencies.session_dao.get_active_user_id", return_value=42),
        patch("src.controller.dependencies.user_dao.get_by_id", return_value=mock_inactive_user),
    ):
        with pytest.raises(HTTPException) as exc_info:
            require_authenticated_user(x_auth_token=token)
        assert exc_info.value.status_code == 401
        assert "inactif" in exc_info.value.detail.lower()

    # 2. Utilisateur promu superviseur en base -> le rôle renvoyé doit être 'superviseur' et non figé
    mock_promoted_user = User(
        id_utilisateur=42, email="agent@ensai.fr", mdp_hash="", role="superviseur", actif=True
    )
    with (
        patch("src.controller.dependencies.session_dao.get_active_user_id", return_value=42),
        patch("src.controller.dependencies.user_dao.get_by_id", return_value=mock_promoted_user),
    ):
        user = require_authenticated_user(x_auth_token=token)
        assert user.role == "superviseur"

    # 3. Jeton révoqué ou expiré en base -> doit lever HTTPException 401
    with (
        patch("src.controller.dependencies.session_dao.get_active_user_id", return_value=None),
        patch("src.service.user_service.SessionDao.is_token_revoked_or_expired", return_value=True),
    ):
        with pytest.raises(HTTPException) as exc_info:
            require_authenticated_user(x_auth_token=token)
        assert exc_info.value.status_code == 401


def test_er3_3_registration_duplicate_does_not_enumerate_account():
    """L'échec d'inscription renvoie un message neutre ne révélant pas la présence du compte."""
    with patch(
        "src.controller.auth_controller.user_service.register",
        side_effect=ValueError("Un compte existe déjà"),
    ):
        res = client.post(
            "/auth/register",
            json={"email": "agent@ensai.fr", "mdp_hash": "StrongPass123!"},
        )
        assert res.status_code == 400
        assert (
            res.json()["detail"] == "Impossible de finaliser l'inscription avec ces informations."
        )


def test_er3_4_password_policy_and_email_validation():
    """Vérifie le rejet des mots de passe faibles (<8 caractères ou sans chiffres) et e-mails invalides."""
    # 1. Mot de passe trop court
    res1 = client.post("/auth/register", json={"email": "valide@ensai.fr", "mdp_hash": "Abc1"})
    assert res1.status_code == 422

    # 2. Mot de passe sans chiffre
    res2 = client.post(
        "/auth/register", json={"email": "valide@ensai.fr", "mdp_hash": "MotDePasseSansChiffre"}
    )
    assert res2.status_code == 422

    # 3. Email mal formaté
    res3 = client.post(
        "/auth/register", json={"email": "pas-un-email", "mdp_hash": "Securise2026!"}
    )
    assert res3.status_code == 422


def test_er3_4_login_rate_limiting_lockout():
    """Vérifie le blocage (HTTP 429) après plusieurs échecs consécutifs d'authentification."""
    from src.controller.auth_controller import login_tracker

    test_email = "bruteforce_target@ensai.fr"
    # S'assurer d'un état propre
    for key in list(login_tracker._failures.keys()):
        if test_email in key:
            login_tracker.reset(key)

    with patch("src.controller.auth_controller.user_service.authenticate", return_value=None):
        for _ in range(5):
            r = client.post(
                "/auth/login", json={"email": test_email, "password": "wrong_password_1"}
            )
            assert r.status_code == 401

        # La 6ème tentative doit déclencher le limiteur de débit HTTP 429
        r6 = client.post("/auth/login", json={"email": test_email, "password": "wrong_password_1"})
        assert r6.status_code == 429
        assert "verrouill" in r6.json()["detail"].lower()


def test_gen_2_supervisor_can_access_audit_logs():
    """Un utilisateur avec le rôle superviseur peut consulter le journal d'audit F4 (GEN-2)."""
    mock_logs = [
        {
            "id_audit": 1,
            "date_traitement": datetime(2026, 11, 4, 10, 0, 0),
            "email_utilisateur": "agent@ensai.fr",
            "organisation": "ENSAI",
            "doc_hash": "hash1",
            "nom_fichier": "test.txt",
            "statut": "Succes",
            "nb_pii": 1,
            "types_pii": "EMAIL",
            "detecteurs": "Regex",
            "strategie": "masking",
            "methode_detection": "regex",
            "mode_degrade": False,
            "latence_ms": 10,
        }
    ]

    # 1. Le superviseur doit obtenir HTTP 200
    app.dependency_overrides[require_supervisor_or_admin] = lambda: User(
        id_utilisateur=50, email="superviseur@ensai.fr", mdp_hash="", role="superviseur"
    )
    try:
        with patch(
            "src.controller.admin_controller.audit_service.get_logs", return_value=mock_logs
        ):
            res = client.get("/audit/logs")
            assert res.status_code == 200
            assert len(res.json()) == 1

        # 2. Un simple utilisateur doit être rejeté avec HTTP 403
        from src.controller.dependencies import require_authenticated_user

        app.dependency_overrides.pop(require_supervisor_or_admin, None)
        app.dependency_overrides[require_authenticated_user] = lambda: User(
            id_utilisateur=51, email="simple@ensai.fr", mdp_hash="", role="utilisateur"
        )
        res_forbidden = client.get("/audit/logs")
        assert res_forbidden.status_code == 403
    finally:
        app.dependency_overrides.pop(require_authenticated_user, None)
        # Restaurer l'override admin par défaut
        app.dependency_overrides[require_supervisor_or_admin] = lambda: User(
            id_utilisateur=99, email="admin@test", mdp_hash="", role="administrateur"
        )


def test_gen7_limit_bounds_and_reset_database_post_only():
    """Vérifie le bornage du paramètre limit et la restriction de /reset_database à POST (GEN-7)."""
    # 1. limit supérieur à 1000 doit être rejeté avec 422
    res_overflow = client.get("/audit/logs?limit=5000")
    assert res_overflow.status_code == 422

    # 2. limit inférieur à 1 doit être rejeté avec 422
    res_underflow = client.get("/audit/logs?limit=0")
    assert res_underflow.status_code == 422

    # 3. GET /reset_database et /api/v1/reset_database doivent être rejetés (405 Method Not Allowed)
    res_get_reset = client.get("/reset_database")
    assert res_get_reset.status_code == 405
    res_get_reset_v1 = client.get("/api/v1/reset_database")
    assert res_get_reset_v1.status_code == 405

    # 4. POST /reset_database et /api/v1/reset_database avec mock sont acceptés
    with patch("src.main.ResetDatabase.run", return_value=True):
        res_post_reset = client.post("/reset_database")
        assert res_post_reset.status_code == 200
        assert "SUCCESS" in res_post_reset.json()["message"]

        res_post_reset_v1 = client.post("/api/v1/reset_database")
        assert res_post_reset_v1.status_code == 200
        assert "SUCCESS" in res_post_reset_v1.json()["message"]


def test_reset_database_rbac_enforcement():
    """Vérifie le contrôle d'accès strict (RBAC) sur /reset_database (GEN-7)."""
    # 1. Non-authentifié -> 401
    app.dependency_overrides.pop(require_administrator, None)
    res_unauth = client.post("/reset_database")
    assert res_unauth.status_code == 401

    res_unauth_v1 = client.post("/api/v1/reset_database")
    assert res_unauth_v1.status_code == 401

    # 2. Rôle non administrateur -> 403 Forbidden
    def _raise_forbidden():
        raise HTTPException(status_code=403, detail="Droits administrateur requis.")

    app.dependency_overrides[require_administrator] = _raise_forbidden
    res_user = client.post("/reset_database")
    assert res_user.status_code == 403

    res_sup = client.post("/api/v1/reset_database")
    assert res_sup.status_code == 403

    # 3. Administrateur -> 200 (isolé via mock)
    admin_user = User(id_utilisateur=99, email="admin@test.fr", mdp_hash="", role="administrateur")
    app.dependency_overrides[require_administrator] = lambda: admin_user
    with patch("src.main.ResetDatabase.run", return_value=True):
        res_admin = client.post("/reset_database")
        assert res_admin.status_code == 200
        assert "SUCCESS" in res_admin.json()["message"]


def test_gen7_parse_population_size_robustness():
    """Vérifie la robustesse de l'extraction de taille de population (GEN-7)."""
    from src.controller.redaction_controller import _parse_population_size

    assert _parse_population_size(None) is None
    assert _parse_population_size(5000) == 5000
    assert _parse_population_size("12000") == 12000
    assert _parse_population_size("Moins de 10 000 habitants") == 5000
    assert _parse_population_size("<10k") == 5000
    assert _parse_population_size("Plus de 10 000") == 15000
    assert _parse_population_size(">10k") == 15000


def test_setup_wizard_status_and_creation():
    """Vérifie le fonctionnement du Setup Wizard : statut et initialisation du premier administrateur."""
    # 1. Vérification du statut lorsque le système n'est pas encore initialisé
    with patch(
        "src.controller.auth_controller.user_service.is_system_initialized", return_value=False
    ):
        res_status = client.get("/api/v1/setup/status")
        assert res_status.status_code == 200
        assert res_status.json()["is_initialized"] is False

    # 2. Création réussie du premier administrateur via Setup Wizard
    mock_session = {
        "access_token": "token_setup_admin",
        "user_id": 1,
        "email": "nouveau.admin@anonymia.fr",
        "role": "administrateur",
        "prenom": "Master",
        "nom": "Admin",
        "organisation": "DSI",
    }
    with patch(
        "src.controller.auth_controller.user_service.setup_admin", return_value=mock_session
    ):
        res_setup = client.post(
            "/api/v1/setup/admin",
            json={
                "email": "nouveau.admin@anonymia.fr",
                "password": "SuperPassword2026!",
                "prenom": "Master",
                "nom": "Admin",
                "organisation": "DSI",
            },
        )
        assert res_setup.status_code == 201
        data = res_setup.json()
        assert data["email"] == "nouveau.admin@anonymia.fr"
        assert data["role"] == "administrateur"
        assert data["access_token"] == "token_setup_admin"

    # 3. Tentative de rejouer le Setup Wizard lorsque le système est déjà initialisé (doit être interdit HTTP 403)
    with patch(
        "src.controller.auth_controller.user_service.setup_admin",
        side_effect=ValueError("Le système a déjà été initialisé avec un compte administrateur."),
    ):
        res_forbidden = client.post(
            "/api/v1/setup/admin",
            json={
                "email": "pirate@test.fr",
                "password": "HackPassword2026!",
            },
        )
        assert res_forbidden.status_code == 403
        assert "déjà été initialisé" in res_forbidden.json()["detail"]


# ==============================================================================
# TESTS D'API : CONFIGURATION, INSPECTION ET BASCULE DU MOTEUR BDD
# ==============================================================================


def test_admin_db_endpoints_rbac():
    """Seuls les administrateurs ont accès aux endpoints /admin/db/* (401 non auth, 403 autres rôles)."""
    # Sauvegarde de l'override administrateur par défaut
    admin_override = app.dependency_overrides.pop(require_administrator, None)
    try:
        # 1. Non authentifié -> 401
        res_unauth = client.get("/api/v1/admin/db/config")
        assert res_unauth.status_code == 401

        # 2. Utilisateur standard ou superviseur -> 403 Forbidden
        def _raise_forbidden():
            raise HTTPException(status_code=403, detail="Droits administrateur requis.")

        app.dependency_overrides[require_administrator] = _raise_forbidden
        res_user = client.get("/api/v1/admin/db/config")
        assert res_user.status_code == 403

        # 3. Administrateur autorisé -> 200
        admin_user = User(
            id_utilisateur=99, email="admin@test.fr", mdp_hash="", role="administrateur"
        )
        app.dependency_overrides[require_administrator] = lambda: admin_user
        res_admin = client.get("/api/v1/admin/db/config")
        assert res_admin.status_code == 200
        data = res_admin.json()
        assert "engine" in data
        assert "tables" in data
    finally:
        if admin_override:
            app.dependency_overrides[require_administrator] = admin_override


def test_admin_db_inspect_api():
    """Validation de l'API /admin/db/inspect et rejet immédiat des requêtes SSRF."""
    # Requête valide
    with patch(
        "src.controller.admin_controller.db_config_service.inspect_target",
        return_value={"connected": True, "is_empty": True},
    ):
        res_ok = client.post(
            "/api/v1/admin/db/inspect",
            json={"engine": "sqlite", "sqlite_path": "data/anonymia.db"},
        )
        assert res_ok.status_code == 200
        assert res_ok.json()["connected"] is True

    # Rejet SSRF cloud metadata (HTTP 422)
    res_ssrf = client.post(
        "/api/v1/admin/db/inspect",
        json={"engine": "postgres", "host": "169.254.169.254", "port": 5432},
    )
    assert res_ssrf.status_code == 422


def test_admin_db_switch_api():
    """Validation de l'API /admin/db/switch avec contrôle du mot de passe administrateur."""
    # Mode destructif sans mot de passe -> HTTP 400
    res_no_pwd = client.post(
        "/api/v1/admin/db/switch",
        json={
            "engine": "postgres",
            "host": "localhost",
            "mode": "reset",
            "admin_password_confirm": None,
        },
    )
    assert res_no_pwd.status_code == 400
    assert "mot de passe" in res_no_pwd.json()["detail"].lower()

    # Bascule autorisée avec mot de passe valide
    with patch(
        "src.controller.admin_controller.db_config_service.apply_switch",
        return_value={
            "success": True,
            "engine": "sqlite",
            "mode": "preserve",
            "redirect_to_wizard": False,
        },
    ):
        res_switch = client.post(
            "/api/v1/admin/db/switch",
            json={"engine": "sqlite", "sqlite_path": "data/anonymia.db", "mode": "preserve"},
        )
        assert res_switch.status_code == 200
        assert res_switch.json()["success"] is True


def test_admin_db_sqlite_files_api():
    """Vérifie l'API de listage des bases SQLite locales."""
    mock_files = [
        {"filename": "anonymia.db", "size_bytes": 1024, "is_active": True},
        {"filename": "test.db", "size_bytes": 512, "is_active": False},
    ]
    with patch(
        "src.controller.admin_controller.db_config_service.list_sqlite_databases",
        return_value=mock_files,
    ):
        res = client.get("/api/v1/admin/db/sqlite/files")
        assert res.status_code == 200
        data = res.json()
        assert len(data) == 2
        assert data[0]["filename"] == "anonymia.db"
        assert data[0]["is_active"] is True


def test_admin_db_sqlite_create_api():
    """Vérifie l'API de création de base SQLite locale avec validation des noms."""
    # 1. Nom valide
    with patch(
        "src.controller.admin_controller.db_config_service.create_sqlite_database",
        return_value={"filename": "archive.db", "created": True},
    ):
        res = client.post("/api/v1/admin/db/sqlite/create", json={"filename": "archive.db"})
        assert res.status_code == 201
        assert res.json()["created"] is True

    # 2. Nom invalide (extension non supportée ou path traversal)
    res_bad = client.post("/api/v1/admin/db/sqlite/create", json={"filename": "../evil.exe"})
    assert res_bad.status_code == 422


def test_admin_db_reset_active_api():
    """Vérifie l'API de réinitialisation de la base de données active."""
    # 1. Confirmation réussie
    with patch(
        "src.controller.admin_controller.db_config_service.reset_active_database",
        return_value={"success": True, "redirect_to_wizard": True},
    ):
        res = client.post(
            "/api/v1/admin/db/reset_active",
            json={"admin_password": "admin_password_123"},
        )
        assert res.status_code == 200
        assert res.json()["success"] is True
        assert res.json()["redirect_to_wizard"] is True

    # 2. Mot de passe incorrect
    with patch(
        "src.controller.admin_controller.db_config_service.reset_active_database",
        side_effect=ValueError("Mot de passe administrateur incorrect."),
    ):
        res_fail = client.post(
            "/api/v1/admin/db/reset_active",
            json={"admin_password": "wrong_password"},
        )
        assert res_fail.status_code == 400
        assert "incorrect" in res_fail.json()["detail"].lower()
