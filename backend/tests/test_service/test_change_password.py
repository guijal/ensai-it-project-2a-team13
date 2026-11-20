"""Tests de sécurité et de robustesse pour la modification du mot de passe (ER3-2, ER3-3)."""

from fastapi.testclient import TestClient
from src.main import app

client = TestClient(app)


def test_change_password_full_lifecycle():
    """Vérifie le cycle complet de changement de mot de passe, l'invalidation des anciennes sessions et la reconnexion."""
    user_email = "test.pwd.lifecycle@anonymia.ensai.fr"
    initial_pwd = "InitialPassword2026!"
    new_pwd = "NewSecurePassword2026#Updated"

    # 1. Inscription
    reg_res = client.post(
        "/api/v1/auth/register",
        json={"email": user_email, "mdp_hash": initial_pwd, "prenom": "User", "nom": "Test"},
    )
    assert reg_res.status_code == 201

    # 2. Connexion initiale
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": user_email, "password": initial_pwd},
    )
    assert login_res.status_code == 200
    old_token = login_res.json()["access_token"]
    old_headers = {"X-Auth-Token": old_token}

    # 3. Changement réussi du mot de passe
    change_res = client.put(
        "/api/v1/auth/password",
        json={
            "current_password": initial_pwd,
            "new_password": new_pwd,
            "confirm_password": new_pwd,
        },
        headers=old_headers,
    )
    assert change_res.status_code == 200
    change_data = change_res.json()
    assert "succès" in change_data["message"].lower()
    new_token = change_data["access_token"]
    assert new_token != old_token

    # 4. L'ancien token doit être révoqué (ER3-2)
    old_token_check = client.get("/api/v1/config/llm", headers=old_headers)
    assert old_token_check.status_code == 401

    # 5. Le nouveau token émis fonctionne immédiatement
    new_token_check = client.get("/api/v1/config/llm", headers={"X-Auth-Token": new_token})
    assert new_token_check.status_code == 200

    # 6. L'ancien mot de passe ne permet plus de se connecter
    old_pwd_login = client.post(
        "/api/v1/auth/login",
        json={"email": user_email, "password": initial_pwd},
    )
    assert old_pwd_login.status_code == 401

    # 7. Le nouveau mot de passe permet de se connecter avec succès
    new_pwd_login = client.post(
        "/api/v1/auth/login",
        json={"email": user_email, "password": new_pwd},
    )
    assert new_pwd_login.status_code == 200


def test_change_password_wrong_current_password():
    """Rejet 400 si le mot de passe actuel fourni est erroné."""
    user_email = "test.pwd.wrong@anonymia.ensai.fr"
    actual_pwd = "RealPassword2026!"

    client.post(
        "/api/v1/auth/register",
        json={"email": user_email, "mdp_hash": actual_pwd, "prenom": "User", "nom": "Test"},
    )
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": user_email, "password": actual_pwd},
    )
    headers = {"X-Auth-Token": login_res.json()["access_token"]}

    # Tentative avec un mot de passe actuel faux
    bad_res = client.put(
        "/api/v1/auth/password",
        json={
            "current_password": "WrongPassword123!",
            "new_password": "BrandNewPassword2026!",
            "confirm_password": "BrandNewPassword2026!",
        },
        headers=headers,
    )
    assert bad_res.status_code == 400
    assert "incorrect" in bad_res.json()["detail"].lower()

    # Le mot de passe initial reste inchangé et fonctionnel
    relogin = client.post(
        "/api/v1/auth/login",
        json={"email": user_email, "password": actual_pwd},
    )
    assert relogin.status_code == 200


def test_change_password_validation_rejections():
    """Vérifie tous les contrôles de validation Pydantic (422) et règles métier (422/400)."""
    user_email = "test.pwd.validation@anonymia.ensai.fr"
    current_pwd = "ValidCurrentPassword2026!"

    client.post(
        "/api/v1/auth/register",
        json={"email": user_email, "mdp_hash": current_pwd, "prenom": "User", "nom": "Test"},
    )
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": user_email, "password": current_pwd},
    )
    headers = {"X-Auth-Token": login_res.json()["access_token"]}

    # 1. Confirmation divergente
    mismatch_res = client.put(
        "/api/v1/auth/password",
        json={
            "current_password": current_pwd,
            "new_password": "NewPassword2026!",
            "confirm_password": "DifferentPassword2026!",
        },
        headers=headers,
    )
    assert mismatch_res.status_code == 422

    # 2. Réutilisation du même mot de passe
    same_res = client.put(
        "/api/v1/auth/password",
        json={
            "current_password": current_pwd,
            "new_password": current_pwd,
            "confirm_password": current_pwd,
        },
        headers=headers,
    )
    assert same_res.status_code == 422

    # 3. Nouveau mot de passe trop court (< 8 caractères)
    short_res = client.put(
        "/api/v1/auth/password",
        json={
            "current_password": current_pwd,
            "new_password": "Court1!",
            "confirm_password": "Court1!",
        },
        headers=headers,
    )
    assert short_res.status_code == 422

    # 4. Nouveau mot de passe sans chiffre
    no_digit_res = client.put(
        "/api/v1/auth/password",
        json={
            "current_password": current_pwd,
            "new_password": "SansChiffreMaisLong!",
            "confirm_password": "SansChiffreMaisLong!",
        },
        headers=headers,
    )
    assert no_digit_res.status_code == 422


def test_change_password_unauthenticated():
    """Rejet 401 si non authentifié ou token invalide."""
    unauth_res = client.put(
        "/api/v1/auth/password",
        json={
            "current_password": "OldPassword1!",
            "new_password": "NewPassword1!",
            "confirm_password": "NewPassword1!",
        },
    )
    assert unauth_res.status_code == 401
