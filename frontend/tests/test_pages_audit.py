"""Tests Streamlit de la page 3_Historique_Audit.py avec AppTest."""
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

AUDIT_PAGE_PATH = str(
    Path(__file__).resolve().parents[1] / "src" / "pages" / "3_Historique_Audit.py"
)


def test_audit_page_unauthenticated():
    """Un utilisateur non authentifié ne doit pas accéder au registre d'audit."""
    at = AppTest.from_file(AUDIT_PAGE_PATH, default_timeout=10)
    at.run()

    # Doit afficher une erreur d'accès
    assert at.error
    assert any("Vous devez etre connecte" in str(err.value) for err in at.error)


def test_audit_page_unauthorized_role():
    """Un utilisateur standard ne peut pas consulter l'audit réservé aux superviseurs/admins."""
    at = AppTest.from_file(AUDIT_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_user"
    at.session_state["user_role"] = "utilisateur"
    at.session_state["current_user"] = {
        "user_id": 101,
        "email": "user@ensai.fr",
        "role": "utilisateur",
    }
    at.run()

    assert at.error
    assert any("Acces restreint" in str(err.value) for err in at.error)


def test_audit_page_empty_table():
    """Vérifie que la page gère élégamment une table vide sans lever d'exception."""
    at = AppTest.from_file(AUDIT_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_admin"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@anonymia.ensai.fr",
        "role": "administrateur",
    }

    with patch("utils.api_client.api_client.get") as mock_get:
        mock_get.return_value = {"status_code": 200, "data": []}
        at.run()

    assert not at.exception
    assert at.info
    assert any("Aucune operation de caviardage" in str(i.value) for i in at.info)


def test_audit_page_with_data_and_date_filter():
    """Vérifie l'affichage des logs et le calcul des métriques."""
    sample_data = [
        {
            "id": 1,
            "date": "2026-10-27 10:00:00",
            "utilisateur": "admin@anonymia.ensai.fr",
            "organisation": "DSI ENSAI",
            "doc_hash": "hash1",
            "nom_fichier": "doc1.txt",
            "statut": "Succes",
            "nb_pii": 2,
            "types_pii": "EMAIL (1), TEL (1)",
            "detecteurs": "RegexDetector",
            "strategie": "masking",
            "methode_detection": "regex",
            "mode_degrade": False,
            "latence_ms": 15,
        },
        {
            "id": 2,
            "date": "2026-09-01 09:00:00",
            "utilisateur": "autre@ensai.fr",
            "organisation": "ENSAI",
            "doc_hash": "hash2",
            "nom_fichier": "doc2.txt",
            "statut": "Rejete (Prompt Injection)",
            "nb_pii": 0,
            "types_pii": "Aucun (interception couche 2)",
            "detecteurs": "InjectionPrefilter",
            "strategie": "masking",
            "methode_detection": "hybrid",
            "mode_degrade": False,
            "latence_ms": 40,
        },
    ]

    at = AppTest.from_file(AUDIT_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_admin"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@anonymia.ensai.fr",
        "role": "administrateur",
    }

    with patch("utils.api_client.api_client.get") as mock_get:
        mock_get.return_value = {"status_code": 200, "data": sample_data}
        at.run()

    assert not at.exception
    # Le dataframe est affiché
    assert len(at.dataframe) >= 1
    # Les métriques sont calculées
    assert any(m.label == "Total PII neutralisees" for m in at.metric)


def test_audit_page_api_error():
    """Si l'API /audit/logs ne répond pas, la page doit afficher une erreur et ne pas inventer de données."""
    at = AppTest.from_file(AUDIT_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_admin"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@anonymia.ensai.fr",
        "role": "administrateur",
    }

    with patch("utils.api_client.api_client.get") as mock_get:
        mock_get.return_value = {"status_code": 500, "data": "Database connection lost"}
        at.run()

    assert not at.exception
    assert at.error
    assert any("Impossible de recuperer le registre d'audit" in str(err.value) for err in at.error)
    assert len(at.dataframe) == 0


def test_audit_page_filter_regex_llm():
    """Vérifie le filtrage spécifique sur le mode 'Regex + LLM (sans NER)'."""
    sample_data = [
        {
            "id": 1,
            "date": "2026-10-27 10:00:00",
            "utilisateur": "user1@ensai.fr",
            "statut": "Succes",
            "nb_pii": 1,
            "types_pii": "EMAIL (1)",
            "detecteurs": "RegexDetector, LlmDetector",
            "strategie": "masking",
            "methode_detection": "llm",
            "mode_degrade": False,
            "latence_ms": 20,
            "doc_hash": "hash1",
        },
        {
            "id": 2,
            "date": "2026-10-27 10:05:00",
            "utilisateur": "user2@ensai.fr",
            "statut": "Succes",
            "nb_pii": 2,
            "types_pii": "NOM (1), EMAIL (1)",
            "detecteurs": "RegexDetector, LlmDetector, NerDetector",
            "strategie": "masking",
            "methode_detection": "hybrid",
            "mode_degrade": False,
            "latence_ms": 35,
            "doc_hash": "hash2",
        },
    ]

    at = AppTest.from_file(AUDIT_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_admin"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@anonymia.ensai.fr",
        "role": "administrateur",
    }

    with patch("utils.api_client.api_client.get") as mock_get:
        mock_get.return_value = {"status_code": 200, "data": sample_data}
        at.run()
        sb = next(s for s in at.selectbox if "Filtrer par detecteur" in s.label)
        sb.set_value("Regex + LLM (sans NER)").run()

    assert not at.exception
    assert len(at.dataframe) == 1
    df = at.dataframe[0].value
    assert len(df) == 1
    assert df.iloc[0]["id"] == 1
