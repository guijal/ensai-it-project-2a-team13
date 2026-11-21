"""Tests Streamlit de la page 1_Authentification.py avec AppTest."""

import os
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

AUTH_PAGE_PATH = str(
    Path(__file__).resolve().parents[1] / "src" / "pages" / "1_Authentification.py"
)


def test_auth_page_renders():
    """Vérifie que la page d'authentification se charge sans exception."""
    at = AppTest.from_file(AUTH_PAGE_PATH, default_timeout=10)
    at.run()
    assert not at.exception
    assert any("Espace Authentification" in str(t.value) for t in at.title)


def test_auth_page_already_authenticated():
    """Un utilisateur connecté voit son statut et le bouton de déconnexion."""
    at = AppTest.from_file(AUTH_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "valid_token"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@anonymia.ensai.fr",
        "role": "administrateur",
        "prenom": "Admin",
        "nom": "Principal",
        "organisation": "DSI ENSAI",
    }
    at.run()

    assert not at.exception
    assert any("connecté en tant que" in str(s.value) for s in at.success)
    assert any(b.label == "Se deconnecter" for b in at.button)


def test_auth_page_login_missing_fields():
    """Soumettre le formulaire sans identifiants affiche une erreur."""
    at = AppTest.from_file(AUTH_PAGE_PATH, default_timeout=10)
    at.run()

    # Soumettre le formulaire vide
    if at.button:
        login_btn = next((b for b in at.button if b.label == "Se connecter"), None)
        if login_btn:
            login_btn.click().run()
            assert any("email et votre mot de passe" in str(e.value) for e in at.error)


def test_auth_page_login_success():
    """Une connexion avec des identifiants valides authentifie l'utilisateur."""
    at = AppTest.from_file(AUTH_PAGE_PATH, default_timeout=10)
    at.run()

    at.text_input[0].input("admin@anonymia.ensai.fr")
    at.text_input[1].input("admin123")

    mock_resp = {
        "status_code": 200,
        "data": {
            "access_token": "token_real",
            "role": "administrateur",
            "user_id": 1,
            "prenom": "Admin",
            "nom": "Principal",
            "organisation": "ENSAI",
        },
    }
    login_btn = next(b for b in at.button if b.label == "Se connecter")
    with patch("utils.api_client.api_client.post", return_value=mock_resp):
        login_btn.click().run()

    assert not at.exception
    assert at.session_state["access_token"] == "token_real"
    assert at.session_state["user_role"] == "administrateur"
    assert at.session_state["current_user"]["email"] == "admin@anonymia.ensai.fr"


def test_auth_page_demo_login_calls_real_api():
    """La connexion rapide démo effectue un appel API réel avec les identifiants de pop_db.sql."""
    with patch.dict(os.environ, {"DEMO_MODE": "true"}):
        at = AppTest.from_file(AUTH_PAGE_PATH, default_timeout=10)
        at.run()

        demo_btn = next((b for b in at.button if "Connexion Administrateur" in b.label), None)
        assert demo_btn is not None

        mock_resp = {
            "status_code": 200,
            "data": {
                "access_token": "token_demo_admin",
                "role": "administrateur",
                "user_id": 1,
                "prenom": "Admin",
                "nom": "Principal",
                "organisation": "DSI ENSAI",
            },
        }
        with patch("utils.api_client.api_client.post", return_value=mock_resp) as mock_post:
            demo_btn.click().run()
            mock_post.assert_called_with(
                "/auth/login",
                json={"email": "admin@anonymia.ensai.fr", "password": "Anonymia!Admin2026#Secure"},
            )

    assert not at.exception
    assert at.session_state["access_token"] == "token_demo_admin"
    assert at.session_state["user_role"] == "administrateur"
    assert at.session_state["current_user"]["user_id"] == 1


def test_auth_page_demo_mode_disabled():
    """Lorsque DEMO_MODE est désactivé, l'onglet et les boutons démo ne sont pas affichés."""
    with patch.dict(os.environ, {"DEMO_MODE": "false"}):
        at = AppTest.from_file(AUTH_PAGE_PATH, default_timeout=10)
        at.run()

    assert not any("Connexion Administrateur" in b.label for b in at.button)
    assert not any("Connexion Utilisateur" in b.label for b in at.button)
    assert not any("Connexion Superviseur" in b.label for b in at.button)


def test_auth_page_register_duplicate_email_error():
    """Un échec d'inscription (ex: email déjà existant) doit afficher une erreur et non 'Création soumise'."""
    at = AppTest.from_file(AUTH_PAGE_PATH, default_timeout=10)
    at.run()

    reg_email = next(ti for ti in at.text_input if ti.label == "Adresse e-mail professionnelle")
    reg_email.input("admin@anonymia.ensai.fr")

    reg_pass = [ti for ti in at.text_input if ti.label == "Mot de passe"][1]
    reg_pass.input("MonMotDePasse123")

    reg_confirm = next(ti for ti in at.text_input if ti.label == "Confirmer le mot de passe")
    reg_confirm.input("MonMotDePasse123")

    mock_resp = {
        "status_code": 400,
        "data": {"detail": "Un compte existe deja avec cette adresse e-mail."},
    }
    submit_btn = next(b for b in at.button if b.label == "S'inscrire")
    with patch("utils.api_client.api_client.post", return_value=mock_resp):
        submit_btn.click().run()

    assert not at.exception
    assert at.error
    assert any("Echec de la création de compte" in str(e.value) for e in at.error)
    assert any("Un compte existe deja" in str(e.value) for e in at.error)
    assert not any("Creation soumise" in str(i.value) for i in at.info)


def test_auth_page_login_rejected_and_server_error():
    """La page distingue les identifiants invalides d'une erreur serveur détaillée."""
    at = AppTest.from_file(AUTH_PAGE_PATH, default_timeout=10)
    at.run()
    at.text_input[0].input("wrong@ensai.fr")
    at.text_input[1].input("bad-password")
    login = next(button for button in at.button if button.label == "Se connecter")

    with patch(
        "utils.api_client.api_client.post",
        return_value={"status_code": 401, "data": {"detail": "invalid credentials"}},
    ):
        login.click().run()
    assert any("Identifiants incorrects" in str(error.value) for error in at.error)

    login = next(button for button in at.button if button.label == "Se connecter")
    with patch(
        "utils.api_client.api_client.post",
        return_value={"status_code": 503, "data": {"detail": "maintenance"}},
    ):
        login.click().run()

    assert not at.exception
    assert any("maintenance" in str(error.value) for error in at.error)


def test_auth_page_demo_login_failure_is_reported():
    """Un échec du raccourci démo reste visible et ne crée pas de session."""
    with patch.dict(os.environ, {"DEMO_MODE": "true"}):
        at = AppTest.from_file(AUTH_PAGE_PATH, default_timeout=10)
        at.run()
        demo = next(button for button in at.button if "Connexion Administrateur" in button.label)

        with patch(
            "utils.api_client.api_client.post",
            return_value={"status_code": 503, "data": {"detail": "backend offline"}},
        ):
            demo.click().run()

        assert not at.exception
        assert "access_token" not in at.session_state
        assert any("backend offline" in str(error.value) for error in at.error)


def test_auth_page_registration_password_mismatch_does_not_call_api():
    """Une confirmation de mot de passe différente est rejetée avant l'appel API."""
    at = AppTest.from_file(AUTH_PAGE_PATH, default_timeout=10)
    at.run()
    next(item for item in at.text_input if item.label == "Adresse e-mail professionnelle").input(
        "new@ensai.fr"
    )
    passwords = [item for item in at.text_input if item.label == "Mot de passe"]
    passwords[1].input("password-one")
    next(item for item in at.text_input if item.label == "Confirmer le mot de passe").input(
        "password-two"
    )

    with patch("utils.api_client.api_client.post") as mock_post:
        next(button for button in at.button if button.label == "S'inscrire").click().run()

    assert not at.exception
    assert any("ne correspondent pas" in str(error.value) for error in at.error)
    mock_post.assert_not_called()


def test_auth_page_registration_success():
    """Une inscription validée affiche la confirmation renvoyée par le flux nominal."""
    at = AppTest.from_file(AUTH_PAGE_PATH, default_timeout=10)
    at.run()
    next(item for item in at.text_input if item.label == "Adresse e-mail professionnelle").input(
        "new@ensai.fr"
    )
    passwords = [item for item in at.text_input if item.label == "Mot de passe"]
    passwords[1].input("password-one")
    next(item for item in at.text_input if item.label == "Confirmer le mot de passe").input(
        "password-one"
    )

    with patch(
        "utils.api_client.api_client.post", return_value={"status_code": 201, "data": {}}
    ) as mock_post:
        next(button for button in at.button if button.label == "S'inscrire").click().run()

    assert not at.exception
    mock_post.assert_called_once()
    assert any("Compte créé avec succès" in str(success.value) for success in at.success)


def test_auth_page_authenticated_navigation_and_logout():
    """Les actions de la session connectée naviguent ou nettoient l'état utilisateur."""
    at = AppTest.from_file(AUTH_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "active-token"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@ensai.fr",
        "role": "administrateur",
    }
    at.run()

    with patch("streamlit.switch_page") as switch_page:
        next(button for button in at.button if button.label == "Aller au caviardage").click().run()
    switch_page.assert_called_once_with("pages/2_Caviardage.py")

    with patch("streamlit.rerun"):
        next(button for button in at.button if button.label == "Se deconnecter").click().run()
    assert "access_token" not in at.session_state
    assert "current_user" not in at.session_state


def test_auth_page_registration_requires_credentials():
    """Une inscription sans email ou mot de passe est refusée sans appel réseau."""
    at = AppTest.from_file(AUTH_PAGE_PATH, default_timeout=10)
    at.run()

    with patch("utils.api_client.api_client.post") as mock_post:
        next(button for button in at.button if button.label == "S'inscrire").click().run()

    assert not at.exception
    assert any(
        "email et le mot de passe sont obligatoires" in str(error.value) for error in at.error
    )
    mock_post.assert_not_called()


def test_auth_page_change_password_success_and_validation():
    """Vérifie le formulaire de modification du mot de passe en session connectée."""
    at = AppTest.from_file(AUTH_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "initial-token"
    at.session_state["user_role"] = "utilisateur"
    at.session_state["current_user"] = {
        "user_id": 10,
        "email": "user@ensai.fr",
        "role": "utilisateur",
    }
    at.run()

    # Les 3 champs du formulaire de changement de mot de passe
    curr_input = next(inp for inp in at.text_input if inp.label == "Mot de passe actuel")
    new_input = next(inp for inp in at.text_input if inp.label == "Nouveau mot de passe")
    confirm_input = next(inp for inp in at.text_input if inp.label == "Confirmer le nouveau mot de passe")
    submit_btn = next(b for b in at.button if b.label == "Mettre à jour le mot de passe")

    # 1. Validation : mot de passe divergent
    curr_input.input("OldPassword123!")
    new_input.input("NewPassword456!")
    confirm_input.input("Different456!")
    submit_btn.click().run()
    assert any("ne correspondent pas" in str(e.value) for e in at.error)

    # 2. Validation : succès avec mise à jour du token
    curr_input.input("OldPassword123!")
    new_input.input("NewPassword456!")
    confirm_input.input("NewPassword456!")
    mock_success = {
        "status_code": 200,
        "data": {"message": "Mot de passe modifié avec succès.", "access_token": "brand-new-token"},
    }
    with patch("utils.api_client.api_client.put", return_value=mock_success):
        submit_btn.click().run()

    assert not at.exception
    assert at.session_state["access_token"] == "brand-new-token"
    assert any("modifié avec succès" in str(s.value) for s in at.success)


def test_auth_page_setup_wizard_renders_and_submits():
    """Vérifie l'affichage du Setup Wizard en l'absence d'administrateur et son exécution réussie."""
    # 1. Rendu du Setup Wizard
    with patch(
        "utils.api_client.api_client.get",
        return_value={"status_code": 200, "data": {"is_initialized": False}},
    ):
        at = AppTest.from_file(AUTH_PAGE_PATH, default_timeout=10)
        at.run()

    assert not at.exception
    assert any("Initialisation du premier compte administrateur" in str(s.value) for s in at.subheader)
    assert any(b.label == "Initialiser la plateforme & Créer l'administrateur" for b in at.button)

    # 2. Remplissage et soumission
    with patch(
        "utils.api_client.api_client.get",
        return_value={"status_code": 200, "data": {"is_initialized": False}},
    ):
        at = AppTest.from_file(AUTH_PAGE_PATH, default_timeout=10)
        at.run()

        next(ti for ti in at.text_input if ti.label == "Prénom").input("Super")
        next(ti for ti in at.text_input if ti.label == "Nom").input("Admin")
        next(ti for ti in at.text_input if "Adresse e-mail" in ti.label).input("admin@mon-org.fr")
        next(ti for ti in at.text_input if ti.label == "Mot de passe administrateur").input("AdminSecure2026!")
        next(ti for ti in at.text_input if ti.label == "Confirmer le mot de passe").input("AdminSecure2026!")

        mock_setup_res = {
            "status_code": 201,
            "data": {
                "access_token": "token_wizard_success",
                "role": "administrateur",
                "user_id": 1,
                "email": "admin@mon-org.fr",
                "prenom": "Super",
                "nom": "Admin",
                "organisation": "ENSAI",
            },
        }
        with patch("utils.api_client.api_client.post", return_value=mock_setup_res):
            next(b for b in at.button if "Initialiser la plateforme" in b.label).click().run()

        assert not at.exception
        assert at.session_state["access_token"] == "token_wizard_success"
        assert at.session_state["user_role"] == "administrateur"

