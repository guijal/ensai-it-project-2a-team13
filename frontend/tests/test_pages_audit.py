"""Tests Streamlit de la page 3_Historique_Audit.py avec AppTest."""

from datetime import date, datetime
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
    assert any(m.label == "Total PII neutralisées" for m in at.metric)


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
    assert any("Impossible de récuperer le registre d'audit" in str(err.value) for err in at.error)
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


def test_audit_page_detector_and_user_filters():
    """Les filtres de mode et d'utilisateur ne conservent que les lignes correspondantes."""
    detectors = [
        ("RegexDetector", "regex"),
        ("LlmDetector", "llm"),
        ("NerDetector", "ner"),
        ("RegexDetector, LlmDetector, NerDetector", "hybrid"),
    ]
    sample_data = [
        {
            "id": index,
            "date": "2026-10-27 10:00:00",
            "utilisateur": "admin@anonymia.ensai.fr" if index < 3 else "other@ensai.fr",
            "statut": "Succes",
            "nb_pii": 1,
            "types_pii": "EMAIL (1)",
            "detecteurs": names,
            "methode_detection": method,
        }
        for index, (names, method) in enumerate(detectors, start=1)
    ]
    at = AppTest.from_file(AUDIT_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_admin"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@anonymia.ensai.fr",
        "role": "administrateur",
    }

    with patch(
        "utils.api_client.api_client.get", return_value={"status_code": 200, "data": sample_data}
    ):
        at.run()
        detector = next(item for item in at.selectbox if "Filtrer par detecteur" in item.label)
        detector.set_value("Regex seules").run()
        assert len(at.dataframe[0].value) == 1
        assert at.dataframe[0].value.iloc[0]["id"] == 1

        detector = next(item for item in at.selectbox if "Filtrer par detecteur" in item.label)
        detector.set_value("Regex + NER (sans LLM)").run()
        assert len(at.dataframe[0].value) == 1
        assert at.dataframe[0].value.iloc[0]["id"] == 3

        detector = next(item for item in at.selectbox if "Filtrer par detecteur" in item.label)
        detector.set_value("Hybride (Regex + LLM + NER)").run()
        user = next(item for item in at.selectbox if "Filtrer par utilisateur" in item.label)
        user.set_value("other@ensai.fr").run()

    assert not at.exception
    assert len(at.dataframe[0].value) == 1
    assert at.dataframe[0].value.iloc[0]["id"] == 4


def test_audit_page_single_date_accepts_date_objects_and_excludes_missing_dates():
    """Une date unique accepte les objets date et exclut les enregistrements sans date."""
    today = date.today()
    sample_data = [
        {"id": 1, "date": today, "utilisateur": "a@ensai.fr", "types_pii": "Aucun"},
        {"id": 2, "date": None, "utilisateur": "a@ensai.fr"},
    ]
    at = AppTest.from_file(AUDIT_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_admin"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@ensai.fr",
        "role": "administrateur",
    }

    with patch(
        "utils.api_client.api_client.get", return_value={"status_code": 200, "data": sample_data}
    ):
        at.run()
        at.date_input[0].set_value(today).run()

    assert not at.exception
    assert set(at.dataframe[0].value["id"]) == {1}
    assert any("Aucune entité sensible neutralisée" in str(caption.value) for caption in at.caption)


def test_audit_page_preserves_unparseable_date_values():
    """Une date texte invalide reste affichée pour ne pas masquer silencieusement une ligne."""
    at = AppTest.from_file(AUDIT_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_admin"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@ensai.fr",
        "role": "administrateur",
    }

    with patch(
        "utils.api_client.api_client.get",
        return_value={"status_code": 200, "data": [{"id": 1, "date": "not-a-date"}]},
    ):
        at.run()

    assert not at.exception
    assert len(at.dataframe[0].value) == 1


def test_audit_page_preserves_non_string_date_values():
    """Les dates déjà normalisées par un autre type ne bloquent pas la consultation."""
    at = AppTest.from_file(AUDIT_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_admin"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@ensai.fr",
        "role": "administrateur",
    }

    with patch(
        "utils.api_client.api_client.get",
        return_value={"status_code": 200, "data": [{"id": 1, "date": 12345}]},
    ):
        at.run()

    assert not at.exception
    assert len(at.dataframe[0].value) == 1


def test_audit_page_accepts_datetime_values():
    """Les valeurs datetime sont ramenées à leur date avant le filtrage."""
    at = AppTest.from_file(AUDIT_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_admin"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@ensai.fr",
        "role": "administrateur",
    }
    today = date.today()

    with patch(
        "utils.api_client.api_client.get",
        return_value={
            "status_code": 200,
            "data": [{"id": 1, "date": datetime.combine(today, datetime.min.time())}],
        },
    ):
        at.run()
        at.date_input[0].set_value(today).run()

    assert not at.exception
    assert len(at.dataframe[0].value) == 1


def test_audit_page_api_exception_is_reported():
    """Une exception de transport API devient une erreur utilisateur et n'interrompt pas Streamlit."""
    at = AppTest.from_file(AUDIT_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_admin"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@ensai.fr",
        "role": "administrateur",
    }

    with patch("utils.api_client.api_client.get", side_effect=RuntimeError("backend offline")):
        at.run()

    assert not at.exception
    assert any("backend offline" in str(error.value) for error in at.error)


def test_audit_page_filter_llm_seul_and_no_protection_active_delta():
    """Vérifie le filtre 'LLM seul' et l'absence de badge delta sous Injections bloquées."""
    sample_data = [
        {
            "id": 1,
            "date": "2026-10-27 10:00:00",
            "utilisateur": "user1@ensai.fr",
            "statut": "Succes",
            "nb_pii": 0,
            "types_pii": "Aucun",
            "detecteurs": "LlmDirectRedactor",
            "strategie": "masking",
            "methode_detection": "llm_direct",
            "mode_degrade": False,
            "latence_ms": 25,
            "doc_hash": "hash1",
        },
        {
            "id": 2,
            "date": "2026-10-27 10:05:00",
            "utilisateur": "user2@ensai.fr",
            "statut": "Succes",
            "nb_pii": 2,
            "types_pii": "NOM (1), EMAIL (1)",
            "detecteurs": "RegexDetector, LlmDetector",
            "strategie": "masking",
            "methode_detection": "llm",
            "mode_degrade": False,
            "latence_ms": 30,
            "doc_hash": "hash2",
        },
        {
            "id": 3,
            "date": "2026-10-27 10:10:00",
            "utilisateur": "user3@ensai.fr",
            "statut": "Rejete (Prompt Injection)",
            "nb_pii": 0,
            "types_pii": "Aucun",
            "detecteurs": "InjectionPrefilter",
            "strategie": "masking",
            "methode_detection": "hybrid",
            "mode_degrade": False,
            "latence_ms": 10,
            "doc_hash": "hash3",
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

        # Vérification 1 : Les métriques d'injections détectées par catégorie
        inj_pre = next(m for m in at.metric if m.label == "Injections détectées (Préfiltre)")
        inj_judge = next(m for m in at.metric if m.label == "Injections détectées (Juge IA)")
        assert inj_pre.value == "1"
        assert not inj_pre.delta
        assert inj_judge.value == "0"
        assert not inj_judge.delta

        # Vérification 2 : Sélection du filtre 'LLM seul'
        sb = next(s for s in at.selectbox if "Filtrer par detecteur" in s.label)
        assert "LLM seul" in sb.options
        sb.set_value("LLM seul").run()

    assert not at.exception
    assert len(at.dataframe) == 1
    df = at.dataframe[0].value
    assert len(df) == 1
    assert df.iloc[0]["id"] == 1
    assert df.iloc[0]["detecteurs"] == "LlmDirectRedactor"


def test_audit_page_injections_detected_prefilter_and_judge_categories():
    """Vérifie le comptage distinct et cumulé des injections préfiltre et Juge IA."""
    sample_data = [
        {
            "id": 1,
            "date": "2026-10-27 10:00:00",
            "utilisateur": "user1@ensai.fr",
            "statut": "Succes (Alerte injection)",
            "verdict_juge": "Sain",
            "nb_pii": 1,
            "types_pii": "EMAIL (1)",
            "detecteurs": "RegexDetector",
            "methode_detection": "regex",
        },
        {
            "id": 2,
            "date": "2026-10-27 10:05:00",
            "utilisateur": "user2@ensai.fr",
            "statut": "Succes",
            "verdict_juge": "Suspect",
            "nb_pii": 1,
            "types_pii": "NOM (1)",
            "detecteurs": "RegexDetector, LlmDetector",
            "methode_detection": "hybrid",
        },
        {
            "id": 3,
            "date": "2026-10-27 10:10:00",
            "utilisateur": "user3@ensai.fr",
            "statut": "Succes (Alerte injection)",
            "verdict_juge": "Suspect",
            "nb_pii": 0,
            "types_pii": "Aucun",
            "detecteurs": "RegexDetector",
            "methode_detection": "regex",
        },
        {
            "id": 4,
            "date": "2026-10-27 10:15:00",
            "utilisateur": "user4@ensai.fr",
            "statut": "Succes",
            "verdict_juge": "Sain",
            "nb_pii": 1,
            "types_pii": "TEL (1)",
            "detecteurs": "RegexDetector",
            "methode_detection": "regex",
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
    inj_pre = next(m for m in at.metric if m.label == "Injections détectées (Préfiltre)")
    inj_judge = next(m for m in at.metric if m.label == "Injections détectées (Juge IA)")

    assert inj_pre.value == "2"
    assert inj_judge.value == "2"
    assert any("Total injections détectées" in str(cap.value) for cap in at.caption)
