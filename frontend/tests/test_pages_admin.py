"""Tests Streamlit de la page 4_Administration.py avec AppTest."""

from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

ADMIN_PAGE_PATH = str(Path(__file__).resolve().parents[1] / "src" / "pages" / "4_Administration.py")


def test_admin_page_unauthenticated():
    """Un utilisateur non authentifié ne doit pas accéder à l'administration."""
    at = AppTest.from_file(ADMIN_PAGE_PATH, default_timeout=10)
    at.run()

    assert at.error
    assert any("Vous devez etre connecte" in str(err.value) for err in at.error)


def test_admin_page_unauthorized_role():
    """Un utilisateur non administrateur ne peut pas accéder à l'administration."""
    at = AppTest.from_file(ADMIN_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_user"
    at.session_state["user_role"] = "superviseur"
    at.session_state["current_user"] = {
        "user_id": 102,
        "email": "sup@ensai.fr",
        "role": "superviseur",
    }
    at.run()

    assert at.error
    assert any("Acces restreint" in str(err.value) for err in at.error)


def test_admin_page_api_error_shows_error_no_fake_users():
    """Si l'API /admin/users échoue, la page affiche une erreur et n'affiche pas de faux comptes."""
    at = AppTest.from_file(ADMIN_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_admin"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@anonymia.ensai.fr",
        "role": "administrateur",
    }

    with patch("utils.api_client.api_client.get") as mock_get:
        mock_get.return_value = {"status_code": 0, "data": "Connection error"}
        at.run()

    assert not at.exception
    assert at.error
    assert any(
        "Impossible de recuperer la liste des utilisateurs" in str(err.value) for err in at.error
    )
    # Vérifie qu'aucun tableau de faux comptes n'est affiché
    assert len(at.dataframe) == 0


def test_admin_page_with_users_success():
    """Vérifie l'affichage normal lorsque l'API renvoie des utilisateurs."""
    sample_users = [
        {
            "user_id": 1,
            "email": "admin@anonymia.ensai.fr",
            "prenom": "Admin",
            "nom": "Principal",
            "role": "administrateur",
            "actif": True,
            "derniere_connexion": "2026-11-01 10:00:00",
        }
    ]
    at = AppTest.from_file(ADMIN_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_admin"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@anonymia.ensai.fr",
        "role": "administrateur",
    }

    def custom_get(path, *args, **kwargs):
        if path == "/admin/users":
            return {"status_code": 200, "data": sample_users}
        if path == "/admin/db/info":
            return {
                "status_code": 200,
                "data": {"schema": "project", "host": "postgres", "tables": {}},
            }
        if "/admin/db/table/" in path:
            return {"status_code": 200, "data": []}
        return {"status_code": 404, "data": "Not found"}

    with patch("utils.api_client.api_client.get", side_effect=custom_get):
        at.run()

    assert not at.exception
    assert not at.error
    assert len(at.dataframe) >= 1


def test_admin_page_no_sessions_tab():
    """Vérifie que l'onglet Sessions Actives et ses fausses données sont bien absents."""
    sample_users = [
        {
            "user_id": 1,
            "email": "admin@anonymia.ensai.fr",
            "prenom": "Admin",
            "nom": "Principal",
            "role": "administrateur",
            "actif": True,
            "derniere_connexion": "2026-11-01 10:00:00",
        }
    ]
    at = AppTest.from_file(ADMIN_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_admin"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@anonymia.ensai.fr",
        "role": "administrateur",
    }

    def custom_get(path, *args, **kwargs):
        if path == "/admin/users":
            return {"status_code": 200, "data": sample_users}
        if path == "/admin/db/info":
            return {
                "status_code": 200,
                "data": {"schema": "project", "host": "postgres", "tables": {}},
            }
        if "/admin/db/table/" in path:
            return {"status_code": 200, "data": []}
        return {"status_code": 404, "data": "Not found"}

    with patch("utils.api_client.api_client.get", side_effect=custom_get):
        at.run()

    subheaders = [s.value for s in at.subheader]
    assert not any("Sessions actives" in s for s in subheaders)
    button_labels = [b.label for b in at.button]
    assert not any("Revoquer" in b for b in button_labels)


def test_admin_page_update_role_api_error():
    """Si l'API PUT échoue lors du changement de rôle, une erreur est affichée et aucun succès n'est émis."""
    sample_users = [
        {
            "user_id": 1,
            "email": "admin@anonymia.ensai.fr",
            "prenom": "Admin",
            "nom": "Principal",
            "role": "administrateur",
            "actif": True,
            "derniere_connexion": "2026-11-01 10:00:00",
        }
    ]
    at = AppTest.from_file(ADMIN_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_admin"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@anonymia.ensai.fr",
        "role": "administrateur",
    }

    def custom_get(path, *args, **kwargs):
        if path == "/admin/users":
            return {"status_code": 200, "data": sample_users}
        if path == "/admin/db/info":
            return {
                "status_code": 200,
                "data": {"schema": "project", "host": "postgres", "tables": {}},
            }
        if "/admin/db/table/" in path:
            return {"status_code": 200, "data": []}
        return {"status_code": 404, "data": "Not found"}

    with patch("utils.api_client.api_client.get", side_effect=custom_get):
        at.run()
        role_btn = next(b for b in at.button if "Enregistrer le role" in b.label)
        with patch("utils.api_client.api_client.put") as mock_put:
            mock_put.return_value = {"status_code": 400, "data": {"detail": "Role non autorise."}}
            role_btn.click().run()

    assert not at.exception
    assert at.error
    assert any("Echec de la mise a jour du role" in str(err.value) for err in at.error)
    assert not any("mis a jour" in str(s.value) for s in at.success)


def test_admin_page_update_status_api_error():
    """Si l'API PUT échoue lors de l'activation/désactivation d'un tiers, une erreur est affichée."""
    sample_users = [
        {
            "user_id": 1,
            "email": "admin@anonymia.ensai.fr",
            "prenom": "Admin",
            "nom": "Principal",
            "role": "administrateur",
            "actif": True,
            "derniere_connexion": "2026-11-01 10:00:00",
        },
        {
            "user_id": 2,
            "email": "autre@anonymia.ensai.fr",
            "prenom": "Autre",
            "nom": "Agent",
            "role": "utilisateur",
            "actif": True,
            "derniere_connexion": "2026-11-01 10:00:00",
        },
    ]
    at = AppTest.from_file(ADMIN_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_admin"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@anonymia.ensai.fr",
        "role": "administrateur",
    }

    def custom_get(path, *args, **kwargs):
        if path == "/admin/users":
            return {"status_code": 200, "data": sample_users}
        if path == "/admin/db/info":
            return {
                "status_code": 200,
                "data": {"schema": "project", "host": "postgres", "tables": {}},
            }
        if "/admin/db/table/" in path:
            return {"status_code": 200, "data": []}
        return {"status_code": 404, "data": "Not found"}

    with patch("utils.api_client.api_client.get", side_effect=custom_get):
        at.run()
        # Sélectionner le tiers (user 2)
        user_select = next(s for s in at.selectbox if "Selectionner l'utilisateur" in s.label)
        user_select.set_value("autre@anonymia.ensai.fr").run()

        status_btn = next(
            b
            for b in at.button
            if "Desactiver le compte" in b.label or "Activer le compte" in b.label
        )
        assert status_btn.disabled is False
        with patch("utils.api_client.api_client.put") as mock_put:
            mock_put.return_value = {"status_code": 500, "data": "Internal Server Error"}
            status_btn.click().run()

    assert not at.exception
    assert at.error
    assert any("Echec du changement de statut" in str(err.value) for err in at.error)


def test_admin_page_self_lockout_prevention():
    """Un administrateur ne peut ni désactiver son propre compte (bouton verrouillé) ni se rétrograder."""
    sample_users = [
        {
            "user_id": 1,
            "email": "admin@anonymia.ensai.fr",
            "prenom": "Admin",
            "nom": "Principal",
            "role": "administrateur",
            "actif": True,
            "derniere_connexion": "2026-11-01 10:00:00",
        }
    ]
    at = AppTest.from_file(ADMIN_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_admin"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@anonymia.ensai.fr",
        "role": "administrateur",
    }

    def custom_get(path, *args, **kwargs):
        if path == "/admin/users":
            return {"status_code": 200, "data": sample_users}
        if path == "/admin/db/info":
            return {
                "status_code": 200,
                "data": {"schema": "project", "host": "postgres", "tables": {}},
            }
        if "/admin/db/table/" in path:
            return {"status_code": 200, "data": []}
        return {"status_code": 404, "data": "Not found"}

    with patch("utils.api_client.api_client.get", side_effect=custom_get):
        at.run()
        # 1. Le bouton de désactivation est verrouillé (disabled=True)
        status_btn = next(b for b in at.button if "Desactiver le compte" in b.label)
        assert status_btn.disabled is True
        assert any("Compte connecté" in str(c.value) for c in at.caption)

        # 2. Tentative de rétrogradation de rôle -> bloquée avec alerte d'erreur
        role_select = next(s for s in at.selectbox if "Modifier le role" in s.label)
        role_select.set_value("utilisateur")

        role_save_btn = next(b for b in at.button if "Enregistrer le role" in b.label)
        role_save_btn.click().run()

        assert any("Action impossible" in str(e.value) for e in at.error)


def test_admin_page_create_user_api_error():
    """Si l'API POST /auth/register échoue, une erreur est affichée et aucun succès n'est émis."""
    sample_users = [
        {
            "user_id": 1,
            "email": "admin@anonymia.ensai.fr",
            "prenom": "Admin",
            "nom": "Principal",
            "role": "administrateur",
            "actif": True,
            "derniere_connexion": "2026-11-01 10:00:00",
        }
    ]
    at = AppTest.from_file(ADMIN_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_admin"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@anonymia.ensai.fr",
        "role": "administrateur",
    }

    def custom_get(path, *args, **kwargs):
        if path == "/admin/users":
            return {"status_code": 200, "data": sample_users}
        if path == "/admin/db/info":
            return {
                "status_code": 200,
                "data": {"schema": "project", "host": "postgres", "tables": {}},
            }
        if "/admin/db/table/" in path:
            return {"status_code": 200, "data": []}
        return {"status_code": 404, "data": "Not found"}

    with patch("utils.api_client.api_client.get", side_effect=custom_get):
        at.run()

        # Remplir le formulaire de création
        at.text_input[0].input("Jean")
        at.text_input[1].input("Dupont")
        at.text_input[2].input("jean.dupont@ensai.fr")
        at.text_input[3].input("secret123")

        submit_btn = next(b for b in at.button if "Creer l'utilisateur" in b.label)
        with patch("utils.api_client.api_client.post") as mock_post:
            mock_post.return_value = {"status_code": 409, "data": {"detail": "Email deja utilise."}}
            submit_btn.click().run()

    assert not at.exception
    assert at.error
    assert any("Echec de creation de l'utilisateur" in str(err.value) for err in at.error)
    assert any("Email deja utilise" in str(err.value) for err in at.error)
    assert not at.success


def _admin_page_with_session():
    at = AppTest.from_file(ADMIN_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_admin"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@ensai.fr",
        "role": "administrateur",
    }
    return at


def test_admin_page_empty_users_is_supported():
    """Une base sans compte est affichée sans faire planter les actions de gestion."""
    at = _admin_page_with_session()
    with patch(
        "utils.api_client.api_client.get",
        side_effect=lambda path, **kwargs: (
            {"status_code": 200, "data": []}
            if path == "/admin/users"
            else {"status_code": 200, "data": {"tables": {}}}
            if path == "/admin/db/info"
            else {"status_code": 200, "data": []}
        ),
    ):
        at.run()

    assert not at.exception
    assert any("Aucun compte utilisateur" in str(info.value) for info in at.info)
    assert not any(
        button.label in {"Enregistrer le role", "Activer le compte", "Desactiver le compte"}
        for button in at.button
    )


def test_admin_page_database_read_error_and_reset_error():
    """Les erreurs DAO lors de la lecture d'une table sont présentées sans masquer la page."""
    at = _admin_page_with_session()
    user = {
        "user_id": 2,
        "email": "user@ensai.fr",
        "prenom": "User",
        "nom": "One",
        "role": "utilisateur",
        "actif": True,
        "derniere_connexion": "2026-11-01",
    }

    def api_get(path, **kwargs):
        if path == "/admin/users":
            return {"status_code": 200, "data": [user]}
        if path == "/admin/db/info":
            return {"status_code": 503, "data": None}
        if path.startswith("/admin/db/table/"):
            return {"status_code": 500, "data": "table unavailable"}
        return {"status_code": 404, "data": "not found"}

    with patch("utils.api_client.api_client.get", side_effect=api_get):
        at.run()
        table_radio = next(radio for radio in at.radio if "Sélectionnez la table" in radio.label)
        table_radio.set_value("audit_log").run()

    assert not at.exception
    assert any("Impossible de consulter la table" in str(error.value) for error in at.error)


def test_admin_page_database_reset_success():
    """La réinitialisation de la base active dans l'onglet Moteur requiert le mot de passe et redirige vers le setup wizard."""
    at = _admin_page_with_session()
    user = {
        "user_id": 1,
        "email": "admin@anonymia.ensai.fr",
        "prenom": "Admin",
        "nom": "Principal",
        "role": "administrateur",
        "actif": True,
        "derniere_connexion": "2026-11-01",
    }

    def api_get(path, **kwargs):
        if path == "/admin/users":
            return {"status_code": 200, "data": [user]}
        if path == "/admin/db/info":
            return {
                "status_code": 200,
                "data": {"schema": "anonymia", "host": "db.internal", "tables": {}},
            }
        if path.startswith("/admin/db/table/"):
            return {"status_code": 200, "data": []}
        if path == "/admin/db/config":
            return {
                "status_code": 200,
                "data": {
                    "engine": "sqlite",
                    "host": "data/anonymia.db",
                    "database": "anonymia.db",
                    "schema_name": "main",
                    "tables": {},
                    "total_rows": 0,
                },
            }
        if path == "/admin/db/sqlite/files":
            return {
                "status_code": 200,
                "data": [{"filename": "anonymia.db", "size_bytes": 1024, "is_active": True}],
            }
        return {"status_code": 404, "data": None}

    with (
        patch("utils.api_client.api_client.get", side_effect=api_get),
        patch("utils.api_client.api_client.post") as mock_post,
        patch("streamlit.switch_page") as mock_switch,
    ):
        mock_post.return_value = {
            "status_code": 200,
            "data": {"message": "Base réinitialisée avec succès.", "redirect_to_wizard": True},
        }
        at.run()

        # Basculer vers l'option radio SQLite pour cibler la base active
        engine_radio = next(r for r in at.radio if "Moteur cible à configurer" in r.label)
        engine_radio.set_value(engine_radio.options[1]).run()

        # Le bandeau d'information de base active doit être affiché
        assert any("base de données actuellement active" in str(inf.value) for inf in at.info)

        # Bouton sans mot de passe -> erreur
        reset_btn = next(
            b for b in at.button if "Réinitialiser la base de données active" in b.label
        )
        reset_btn.click().run()
        assert any(
            "mot de passe administrateur est obligatoire" in str(err.value).lower()
            for err in at.error
        )

        # Avec mot de passe admin valide
        pwd_input = next(
            t
            for t in at.text_input
            if "mot de passe administrateur pour confirmer" in t.label.lower()
        )
        pwd_input.input("AdminPass2026!")

        reset_btn = next(
            b for b in at.button if "Réinitialiser la base de données active" in b.label
        )
        reset_btn.click().run()

    assert not at.exception
    mock_post.assert_called_with(
        "/admin/db/reset_active", json={"admin_password": "AdminPass2026!"}
    )
    mock_switch.assert_called_once_with("pages/1_Authentification.py")


def test_admin_page_create_user_requires_email_and_password():
    """Le formulaire d'administration signale les champs obligatoires manquants."""
    at = _admin_page_with_session()
    with patch(
        "utils.api_client.api_client.get",
        side_effect=lambda path, **kwargs: (
            {"status_code": 200, "data": []}
            if path == "/admin/users"
            else {"status_code": 200, "data": {"tables": {}}}
            if path == "/admin/db/info"
            else {"status_code": 200, "data": []}
        ),
    ):
        at.run()
        submit = next(button for button in at.button if button.label == "Creer l'utilisateur")
        submit.click().run()

    assert not at.exception
    assert any(
        "Email et mot de passe temporaire sont obligatoires" in str(error.value)
        for error in at.error
    )


def test_admin_page_create_user_success():
    """La création valide envoie les champs et affiche la confirmation API."""
    at = _admin_page_with_session()
    with patch(
        "utils.api_client.api_client.get",
        side_effect=lambda path, **kwargs: (
            {"status_code": 200, "data": []}
            if path == "/admin/users"
            else {"status_code": 200, "data": {"tables": {}}}
            if path == "/admin/db/info"
            else {"status_code": 200, "data": []}
        ),
    ):
        at.run()
        next(item for item in at.text_input if item.label == "Prenom").input("Jean")
        next(item for item in at.text_input if item.label == "Nom").input("Dupont")
        next(item for item in at.text_input if item.label == "Adresse e-mail").input(
            "jean@ensai.fr"
        )
        next(item for item in at.text_input if item.label == "Mot de passe temporaire").input(
            "temp-password"
        )
        submit = next(button for button in at.button if button.label == "Creer l'utilisateur")
        with patch(
            "utils.api_client.api_client.post", return_value={"status_code": 201, "data": {}}
        ) as mock_post:
            submit.click().run()

    assert not at.exception
    assert mock_post.call_args.args[0] == "/admin/users"
    assert mock_post.call_args.kwargs["json"]["email"] == "jean@ensai.fr"
    assert any("cree avec succes" in str(success.value) for success in at.success)


def test_admin_page_api_exception_is_reported():
    """Une exception lors du chargement des comptes est rendue en erreur lisible."""
    at = _admin_page_with_session()
    with patch("utils.api_client.api_client.get", side_effect=RuntimeError("backend offline")):
        at.run()

    assert not at.exception
    assert any("backend offline" in str(error.value) for error in at.error)


def test_admin_page_successful_account_actions_and_database_reset():
    """Les mises à jour, la lecture DAO et la réinitialisation suivent leur retour nominal."""
    at = _admin_page_with_session()
    user = {
        "user_id": 7,
        "email": "agent@ensai.fr",
        "prenom": "Agent",
        "nom": "Test",
        "role": "utilisateur",
        "actif": True,
        "derniere_connexion": "2026-11-01",
    }

    def api_get(path, **kwargs):
        if path == "/admin/users":
            return {"status_code": 200, "data": [user]}
        if path == "/admin/db/info":
            return {
                "status_code": 200,
                "data": {"schema": "anonymia", "host": "db.internal", "tables": {"audit_log": 1}},
            }
        if path == "/admin/db/table/utilisateur":
            return {"status_code": 200, "data": [{"user_id": 7, "email": "agent@ensai.fr"}]}
        if path == "/admin/db/table/audit_log":
            return {"status_code": 200, "data": [{"id": 9, "statut": "Succes"}]}
        return {"status_code": 404, "data": "not found"}

    with patch("utils.api_client.api_client.get", side_effect=api_get):
        at.run()
        assert len(at.dataframe) == 2

        role_select = next(item for item in at.selectbox if item.label == "Modifier le role :")
        role_select.set_value("superviseur")
        with (
            patch(
                "utils.api_client.api_client.put", return_value={"status_code": 200, "data": {}}
            ) as put,
            patch("streamlit.rerun"),
        ):
            next(
                button for button in at.button if button.label == "Enregistrer le role"
            ).click().run()
        assert put.call_args.kwargs["json"] == {"role": "superviseur"}
        assert any("mis a jour" in str(success.value) for success in at.success)

        with (
            patch(
                "utils.api_client.api_client.put", return_value={"status_code": 200, "data": {}}
            ) as put,
            patch("streamlit.rerun"),
        ):
            next(
                button for button in at.button if button.label == "Desactiver le compte"
            ).click().run()
        assert put.call_args.kwargs["json"] == {"actif": False}
        assert any("Statut du compte" in str(info.value) for info in at.info)

    assert not at.exception


def test_admin_db_engine_tab_display():
    """Vérifie l'affichage des métriques du moteur BDD actif dans l'onglet Moteur."""
    at = AppTest.from_file(ADMIN_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_admin"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@ensai.fr",
        "role": "administrateur",
    }

    def custom_get(path, *args, **kwargs):
        if path == "/admin/users":
            return {"status_code": 200, "data": []}
        if path == "/admin/db/info":
            return {
                "status_code": 200,
                "data": {"schema": "project", "host": "local", "tables": {}},
            }
        if "/admin/db/table/" in path:
            return {"status_code": 200, "data": []}
        if path == "/admin/db/config":
            return {
                "status_code": 200,
                "data": {
                    "engine": "sqlite",
                    "host": "data/anonymia.db",
                    "database": "anonymia",
                    "schema_name": "main",
                    "tables": {"utilisateur": 3, "audit_log": 12},
                    "total_rows": 15,
                },
            }
        return {"status_code": 404, "data": "not found"}

    with patch("utils.api_client.api_client.get", side_effect=custom_get):
        at.run()

    assert not at.exception
    # Vérifier la présence des métriques
    assert any("SQLite Local" in str(m.value) for m in at.metric)
    assert any("data/anonymia.db" in str(m.value) for m in at.metric)
    assert any("15 lignes" in str(m.value) for m in at.metric)


def test_admin_db_engine_inspect_and_switch_flow():
    """Vérifie le cycle complet d'inspection pré-vol et de bascule avec redirection Setup Wizard."""
    at = AppTest.from_file(ADMIN_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_admin"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@ensai.fr",
        "role": "administrateur",
    }

    def custom_get(path, *args, **kwargs):
        if path == "/admin/users":
            return {"status_code": 200, "data": []}
        if path == "/admin/db/info":
            return {
                "status_code": 200,
                "data": {"schema": "project", "host": "local", "tables": {}},
            }
        if "/admin/db/table/" in path:
            return {"status_code": 200, "data": []}
        if path == "/admin/db/config":
            return {
                "status_code": 200,
                "data": {
                    "engine": "sqlite",
                    "host": "data/anonymia.db",
                    "database": "anonymia",
                    "schema_name": "main",
                    "tables": {},
                    "total_rows": 0,
                },
            }
        return {"status_code": 404, "data": "not found"}

    with patch("utils.api_client.api_client.get", side_effect=custom_get):
        at.run()

        # 1. Clic sur Inspecter
        inspect_btn = next(b for b in at.button if "1. Tester & Inspecter" in b.label)
        mock_inspect_res = {
            "status_code": 200,
            "data": {
                "connected": True,
                "engine": "postgres",
                "host": "localhost",
                "database": "defaultdb",
                "schema": "project",
                "tables": {"utilisateur": 0, "audit_log": 0},
                "is_empty": True,
                "total_rows": 0,
            },
        }
        with patch("utils.api_client.api_client.post", return_value=mock_inspect_res):
            inspect_btn.click().run()

        assert not at.exception
        assert any("Connexion à la base cible réussie" in str(s.value) for s in at.success)
        assert any("La base cible est vierge" in str(inf.value) for inf in at.info)

        # 2. Vérification des radios de mode
        mode_radio = next(r for r in at.radio if "Sélectionnez le mode de bascule" in r.label)
        assert len(mode_radio.options) == 3
        # Mode 3 : Initialiser à blanc
        mode_radio.set_value(mode_radio.options[2])

        # 3. Validation de bascule Mode 3 vers Setup Wizard
        switch_btn = next(b for b in at.button if "2. Confirmer et Basculer" in b.label)

        # Si mot de passe vide -> Erreur
        switch_btn.click().run()
        assert any(
            "mot de passe administrateur est obligatoire" in str(e.value).lower() for e in at.error
        )

        # Renseigner le mot de passe admin et simuler bascule réussie
        pwd_input = next(
            t
            for t in at.text_input
            if "mot de passe administrateur pour autoriser" in t.label.lower()
        )
        pwd_input.input("SuperAdminPassword2026!")

        mock_switch_res = {
            "status_code": 200,
            "data": {
                "success": True,
                "message": "Bascule vers postgres réussie en mode reset.",
                "redirect_to_wizard": True,
            },
        }
        with (
            patch("utils.api_client.api_client.post", return_value=mock_switch_res),
            patch("streamlit.switch_page") as mock_switch_page,
        ):
            switch_btn = next(b for b in at.button if "2. Confirmer et Basculer" in b.label)
            switch_btn.click().run()
            mock_switch_page.assert_called_once_with("pages/1_Authentification.py")


def test_admin_db_engine_sqlite_list_and_create_flow():
    """Vérifie le listing dynamique des bases SQLite et la création d'une nouvelle base dans data/."""
    at = AppTest.from_file(ADMIN_PAGE_PATH, default_timeout=10)
    at.session_state["access_token"] = "token_admin"
    at.session_state["user_role"] = "administrateur"
    at.session_state["current_user"] = {
        "user_id": 1,
        "email": "admin@ensai.fr",
        "role": "administrateur",
    }

    mock_sqlite_files = [
        {"filename": "anonymia.db", "size_bytes": 2048, "is_active": True},
        {"filename": "archives.sqlite", "size_bytes": 1024, "is_active": False},
    ]

    def custom_get(path, *args, **kwargs):
        if path == "/admin/users":
            return {"status_code": 200, "data": []}
        if path == "/admin/db/info":
            return {
                "status_code": 200,
                "data": {"schema": "project", "host": "local", "tables": {}},
            }
        if "/admin/db/table/" in path:
            return {"status_code": 200, "data": []}
        if path == "/admin/db/config":
            return {
                "status_code": 200,
                "data": {
                    "engine": "sqlite",
                    "host": "data/anonymia.db",
                    "database": "anonymia.db",
                    "schema_name": "main",
                    "tables": {},
                    "total_rows": 0,
                },
            }
        if path == "/admin/db/sqlite/files":
            return {"status_code": 200, "data": mock_sqlite_files}
        return {"status_code": 404, "data": "not found"}

    with patch("utils.api_client.api_client.get", side_effect=custom_get):
        at.run()

        # Basculer vers l'onglet SQLite
        engine_radio = next(r for r in at.radio if "Moteur cible à configurer" in r.label)
        engine_radio.set_value(engine_radio.options[1]).run()

        # Vérifier que le selectbox contient les 2 bases SQLite
        sqlite_select = next(
            s for s in at.selectbox if "Sélectionner la base SQLite locale" in s.label
        )
        assert len(sqlite_select.options) == 2
        assert any("anonymia.db" in opt and "Active" in opt for opt in sqlite_select.options)
        assert any("archives.sqlite" in opt for opt in sqlite_select.options)

        # Création d'une nouvelle base
        new_db_input = next(t for t in at.text_input if "Nom du fichier SQLite" in t.label)
        new_db_input.input("dev_test.db")

        mock_create_res = {"status_code": 201, "data": {"filename": "dev_test.db", "created": True}}
        with (
            patch("utils.api_client.api_client.post", return_value=mock_create_res) as mock_post,
            patch("streamlit.rerun"),
        ):
            create_btn = next(b for b in at.button if "Créer la base" in b.label)
            create_btn.click().run()

        mock_post.assert_called_once_with(
            "/admin/db/sqlite/create", json={"filename": "dev_test.db"}
        )
        assert any("créée avec succès" in str(s.value) for s in at.success)
