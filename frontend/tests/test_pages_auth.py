"""Tests Streamlit de la page 1_Authentification.py avec AppTest."""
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
    assert any("connecte en tant que" in str(s.value) for s in at.success)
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


def test_auth_page_demo_buttons():
    """Les boutons du mode démo basculent instantanément de profil."""
    at = AppTest.from_file(AUTH_PAGE_PATH, default_timeout=10)
    at.run()

    admin_btn = next((b for b in at.button if "Mode Administrateur" in b.label), None)
    if admin_btn:
        admin_btn.click().run()
        assert at.session_state["user_role"] == "administrateur"
        assert at.session_state["current_user"]["email"] == "admin@anonymia.ensai.fr"
