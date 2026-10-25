from unittest.mock import MagicMock

import pytest
from src.business_object.utilisateur import Utilisateur
from src.service.utilisateur_service import UtilisateurService

from utils.security import hash_password


def test_authenticate_success():
    mock_dao = MagicMock()
    hashed = hash_password("secret123")
    user = Utilisateur(
        id_utilisateur=1,
        email="jean@ensai.fr",
        mdp_hash=hashed,
        prenom="Jean",
        nom="Dupont",
        role="utilisateur",
        organisation="ENSAI",
        actif=True,
    )
    mock_dao.get_by_email.return_value = user

    service = UtilisateurService(utilisateur_dao=mock_dao)
    session = service.authenticate("jean@ensai.fr", "secret123")

    assert session is not None
    assert session["user_id"] == 1
    assert session["email"] == "jean@ensai.fr"
    assert session["role"] == "utilisateur"
    assert session["access_token"].startswith("token_")
    mock_dao.update_derniere_connexion.assert_called_once_with(1)


def test_authenticate_with_prehashed_password():
    mock_dao = MagicMock()
    hashed = hash_password("secret123")
    user = Utilisateur(
        id_utilisateur=1,
        email="jean@ensai.fr",
        mdp_hash=hashed,
        role="utilisateur",
        actif=True,
    )
    mock_dao.get_by_email.return_value = user

    service = UtilisateurService(utilisateur_dao=mock_dao)
    session = service.authenticate("jean@ensai.fr", hashed)

    assert session is not None
    assert session["user_id"] == 1


def test_authenticate_wrong_password():
    mock_dao = MagicMock()
    user = Utilisateur(
        id_utilisateur=1,
        email="jean@ensai.fr",
        mdp_hash=hash_password("secret123"),
        actif=True,
    )
    mock_dao.get_by_email.return_value = user

    service = UtilisateurService(utilisateur_dao=mock_dao)
    session = service.authenticate("jean@ensai.fr", "mauvais_mdp")

    assert session is None


def test_authenticate_inactive_user():
    mock_dao = MagicMock()
    user = Utilisateur(
        id_utilisateur=1,
        email="inactif@ensai.fr",
        mdp_hash=hash_password("secret123"),
        actif=False,
    )
    mock_dao.get_by_email.return_value = user

    service = UtilisateurService(utilisateur_dao=mock_dao)
    session = service.authenticate("inactif@ensai.fr", "secret123")

    assert session is None


def test_authenticate_unknown_user():
    mock_dao = MagicMock()
    mock_dao.get_by_email.return_value = None

    service = UtilisateurService(utilisateur_dao=mock_dao)
    session = service.authenticate("inconnu@ensai.fr", "secret123")

    assert session is None


def test_register_success():
    mock_dao = MagicMock()
    mock_dao.get_by_email.return_value = None

    def fake_create(u):
        u.id_utilisateur = 99
        return u

    mock_dao.create.side_effect = fake_create

    service = UtilisateurService(utilisateur_dao=mock_dao)
    created = service.register(
        email="nouveau@ensai.fr",
        mdp_hash_or_plain="plain_password",
        prenom="Nouveau",
        nom="User",
        role="superviseur",
    )

    assert created.id_utilisateur == 99
    assert created.email == "nouveau@ensai.fr"
    assert created.role == "superviseur"
    assert created.mdp_hash == hash_password("plain_password")


def test_register_already_exists():
    mock_dao = MagicMock()
    mock_dao.get_by_email.return_value = Utilisateur(
        id_utilisateur=1, email="existant@ensai.fr", mdp_hash="hash"
    )

    service = UtilisateurService(utilisateur_dao=mock_dao)
    with pytest.raises(ValueError, match="existe déjà"):
        service.register(email="existant@ensai.fr", mdp_hash_or_plain="pwd")


def test_list_all_users():
    mock_dao = MagicMock()
    mock_dao.list_all.return_value = [
        Utilisateur(
            id_utilisateur=1,
            email="u1@ensai.fr",
            mdp_hash="h1",
            role="utilisateur",
            prenom="A",
            nom="B",
        )
    ]

    service = UtilisateurService(utilisateur_dao=mock_dao)
    users = service.list_all_users()
    assert len(users) == 1
    assert users[0]["email"] == "u1@ensai.fr"


def test_update_user_role():
    mock_dao = MagicMock()
    mock_dao.update_role.return_value = True

    service = UtilisateurService(utilisateur_dao=mock_dao)
    ok = service.update_user_role(1, "administrateur")
    assert ok is True

    with pytest.raises(ValueError, match="Rôle invalide"):
        service.update_user_role(1, "hacker")
