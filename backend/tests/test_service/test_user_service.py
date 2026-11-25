from unittest.mock import MagicMock

import pytest
from src.business_object.user import User
from src.service.user_service import UserService

from utils.security import hash_password


def test_authenticate_success():
    mock_dao = MagicMock()
    hashed = hash_password("secret123")
    user = User(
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

    service = UserService(user_dao=mock_dao)
    session = service.authenticate("jean@ensai.fr", "secret123")

    assert session is not None
    assert session["user_id"] == 1
    assert session["email"] == "jean@ensai.fr"
    assert session["role"] == "utilisateur"
    assert session["access_token"].startswith("token_")
    mock_dao.update_derniere_connexion.assert_called_once_with(1)


def test_authenticate_rejects_client_side_password_hash():
    mock_dao = MagicMock()
    hashed = hash_password("secret123")
    user = User(
        id_utilisateur=1,
        email="jean@ensai.fr",
        mdp_hash=hashed,
        role="utilisateur",
        actif=True,
    )
    mock_dao.get_by_email.return_value = user

    service = UserService(user_dao=mock_dao)
    session = service.authenticate("jean@ensai.fr", hashed)

    assert session is None


def test_authenticate_wrong_password():
    mock_dao = MagicMock()
    user = User(
        id_utilisateur=1,
        email="jean@ensai.fr",
        mdp_hash=hash_password("secret123"),
        actif=True,
    )
    mock_dao.get_by_email.return_value = user

    service = UserService(user_dao=mock_dao)
    session = service.authenticate("jean@ensai.fr", "mauvais_mdp")

    assert session is None


def test_authenticate_inactive_user():
    mock_dao = MagicMock()
    user = User(
        id_utilisateur=2,
        email="inactif@ensai.fr",
        mdp_hash=hash_password("secret123"),
        actif=False,
    )
    mock_dao.get_by_email.return_value = user

    service = UserService(user_dao=mock_dao)
    session = service.authenticate("inactif@ensai.fr", "secret123")

    assert session is None


def test_authenticate_unknown_user():
    mock_dao = MagicMock()
    mock_dao.get_by_email.return_value = None

    service = UserService(user_dao=mock_dao)
    session = service.authenticate("inconnu@ensai.fr", "secret123")

    assert session is None


def test_register_success():
    mock_dao = MagicMock()
    mock_dao.get_by_email.return_value = None
    created = User(
        id_utilisateur=10,
        email="nouveau@ensai.fr",
        mdp_hash="hash",
        prenom="Nouveau",
        nom="User",
        role="utilisateur",
        organisation="ENSAI",
        actif=True,
    )
    mock_dao.create.return_value = created

    service = UserService(user_dao=mock_dao)
    res = service.register(
        email="nouveau@ensai.fr",
        mdp_hash_or_plain="plain_password",
        prenom="Nouveau",
        nom="User",
    )

    assert res.id_utilisateur == 10
    mock_dao.create.assert_called_once()


def test_register_already_exists():
    mock_dao = MagicMock()
    mock_dao.get_by_email.return_value = User(
        email="existant@ensai.fr",
        mdp_hash="hash",
    )

    service = UserService(user_dao=mock_dao)
    with pytest.raises(ValueError, match="Un compte existe déjà"):
        service.register(
            email="existant@ensai.fr",
            mdp_hash_or_plain="plain_password",
        )


def test_list_all_users():
    mock_dao = MagicMock()
    mock_dao.list_all.return_value = [
        User(id_utilisateur=1, email="u1@ensai.fr", mdp_hash="h1"),
        User(id_utilisateur=2, email="u2@ensai.fr", mdp_hash="h2"),
    ]

    service = UserService(user_dao=mock_dao)
    users = service.list_all_users()

    assert len(users) == 2
    assert users[0].id_utilisateur == 1


def test_update_user_role():
    mock_dao = MagicMock()
    mock_dao.update_role.return_value = True

    service = UserService(user_dao=mock_dao)
    assert service.update_user_role(1, "superviseur") is True

    with pytest.raises(ValueError, match="Rôle invalide"):
        service.update_user_role(1, "role_inconnu")


def test_er3_6_legacy_sha256_hash_rejected_by_default():
    """Un hachage SHA-256 non salé legacy est rejeté par défaut (fin de migration ER3-6)."""
    import hashlib
    from unittest.mock import patch

    import src.utils.security as sec

    legacy_hash = hashlib.sha256(b"oldpassword123").hexdigest()

    # 1. Par défaut, le hachage obsolète est strictement rejeté
    assert not sec.verify_password("oldpassword123", legacy_hash)

    # 2. Si temporairement réactivé par variable d'environnement, accepté
    with patch.object(sec, "ALLOW_LEGACY_PASSWORDS", True):
        assert sec.verify_password("oldpassword123", legacy_hash)


def test_user_service_list_and_toggle_status():
    """list_all_users and update_user_status delegate cleanly to UserDao."""
    mock_dao = MagicMock()
    mock_dao.list_all.return_value = [
        User(id_utilisateur=1, email="a@ensai.fr", mdp_hash="h", role="utilisateur")
    ]
    mock_dao.update_actif.return_value = True

    service = UserService(user_dao=mock_dao)
    users = service.list_all_users()
    assert len(users) == 1
    assert users[0].email == "a@ensai.fr"
    assert service.update_user_status(1, False) is True
    mock_dao.update_actif.assert_called_once_with(1, False)


def test_user_service_authenticate_failures():
    """authenticate returns None for unknown email, inactive user, or wrong password."""
    from src.utils.security import hash_password

    mock_dao = MagicMock()
    mock_session_dao = MagicMock()
    service = UserService(user_dao=mock_dao, session_dao=mock_session_dao)

    mock_dao.get_by_email.return_value = None
    assert service.authenticate("nobody@ensai.fr", "pass") is None

    mock_dao.get_by_email.return_value = User(
        id_utilisateur=2,
        email="off@ensai.fr",
        mdp_hash=hash_password("Secret123!"),
        actif=False,
    )
    assert service.authenticate("off@ensai.fr", "Secret123!") is None

    mock_dao.get_by_email.return_value = User(
        id_utilisateur=3,
        email="on@ensai.fr",
        mdp_hash=hash_password("Secret123!"),
        actif=True,
    )
    assert service.authenticate("on@ensai.fr", "WrongPass!") is None
    assert service.authenticate("on@ensai.fr", "Secret123!") is not None
