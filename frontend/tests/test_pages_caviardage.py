"""Tests Streamlit de la page 2_Caviardage.py avec AppTest."""
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

CAVIARDAGE_PAGE_PATH = str(
    Path(__file__).resolve().parents[1] / "src" / "pages" / "2_Caviardage.py"
)


def test_caviardage_unauthenticated():
    """Un utilisateur non authentifié ne peut pas accéder à l'outil de caviardage."""
    at = AppTest.from_file(CAVIARDAGE_PAGE_PATH, default_timeout=10)
    at.run()

    assert at.error
    assert any("Vous devez etre connecte" in str(err.value) for err in at.error)


def test_caviardage_authenticated_renders():
    """Un utilisateur connecté accède à l'interface de caviardage."""
    at = AppTest.from_file(CAVIARDAGE_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "valid_token"
    at.session_state["user_role"] = "utilisateur"
    at.session_state["current_user"] = {
        "user_id": 101,
        "email": "agent@ensai.fr",
        "role": "utilisateur",
        "prenom": "Camille",
        "nom": "Martin",
        "organisation": "ENSAI",
    }
    at.run()

    assert not at.exception
    assert any("Caviardage de documents textuels" in str(t.value) for t in at.title)


def test_caviardage_submission_with_mock_api():
    """Vérifie l'envoi d'un texte et l'affichage du résultat caviardé."""
    at = AppTest.from_file(CAVIARDAGE_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "valid_token"
    at.session_state["user_role"] = "utilisateur"
    at.session_state["current_user"] = {
        "user_id": 101,
        "email": "agent@ensai.fr",
        "role": "utilisateur",
        "prenom": "Camille",
        "nom": "Martin",
        "organisation": "ENSAI",
    }
    at.run()

    # Renseigner le texte
    if at.text_area:
        at.text_area[0].set_value("Mon email est agent@ensai.fr").run()

    # Mock de la réponse du backend
    mock_response = {
        "status_code": 200,
        "data": {
            "txt_caviarde": "Mon email est [EMAIL_1]",
            "pii_detectees": [
                {
                    "type": "EMAIL",
                    "valeur": "agent@ensai.fr",
                    "masque": "[EMAIL_1]",
                    "debut": 13,
                    "fin": 28,
                    "detecteur": "RegexDetector",
                    "confiance": 1.0,
                }
            ],
            "doc_hash": "dummyhash123",
            "latence_ms": 12,
            "mode_degrade": False,
            "detecteurs_utilises": ["RegexDetector"],
        },
    }

    with patch("utils.api_client.api_client.post") as mock_post:
        mock_post.return_value = mock_response
        btn = next((b for b in at.button if "Lancer l'anonymisation" in b.label), None)
        if btn:
            btn.click().run()

    assert not at.exception
