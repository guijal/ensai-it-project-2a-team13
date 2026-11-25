"""Tests unitaires pour le script CLI de secours scripts/manage_admin.py."""

import argparse
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT_DIR = Path(__file__).resolve().parents[3]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

# ruff: noqa: E402
from scripts.manage_admin import (
    cmd_create,
    cmd_list,
    cmd_reset_password,
    validate_email_format,
    validate_password_complexity,
)
from src.business_object.user import User


def test_validate_password_complexity():
    """Valide les règles de robustesse du mot de passe."""
    # Valide
    validate_password_complexity("ValidPass123")

    # Trop court
    with pytest.raises(ValueError, match="au moins 8 caractères"):
        validate_password_complexity("Abc1")

    # Pas de chiffre
    with pytest.raises(ValueError, match="au moins une lettre et un chiffre"):
        validate_password_complexity("PasswordSansChiffre")

    # Pas de lettre
    with pytest.raises(ValueError, match="au moins une lettre et un chiffre"):
        validate_password_complexity("1234567890")


def test_validate_email_format():
    """Valide le format de l'adresse e-mail."""
    validate_email_format("admin@ensai.fr")
    validate_email_format("test.user+alias@domaine.co.uk")

    with pytest.raises(ValueError, match="invalide"):
        validate_email_format("not-an-email")

    with pytest.raises(ValueError, match="invalide"):
        validate_email_format("@domaine.fr")


def test_cmd_list_empty_and_populated():
    """Vérifie l'affichage de la liste des utilisateurs."""
    args = argparse.Namespace()

    # 1. Base vide
    with patch("scripts.manage_admin.UserDao.list_all", return_value=[]):
        res = cmd_list(args)
        assert res == 0

    # 2. Base avec utilisateurs
    sample_users = [
        User(
            id_utilisateur=1,
            email="admin@ensai.fr",
            role="administrateur",
            actif=True,
            prenom="A",
            nom="B",
            mdp_hash="",
        ),
    ]
    with patch("scripts.manage_admin.UserDao.list_all", return_value=sample_users):
        res = cmd_list(args)
        assert res == 0


def test_cmd_create_success():
    """Vérifie la création d'un administrateur par le CLI."""
    args = argparse.Namespace(
        email="new_admin@ensai.fr",
        password="SecurePass2026!",
        prenom="Super",
        nom="Admin",
        organisation="ENSAI",
    )

    with (
        patch("scripts.manage_admin.UserDao.get_by_email", return_value=None),
        patch("scripts.manage_admin.UserDao.create") as mock_create,
    ):
        mock_create.return_value = User(
            id_utilisateur=10,
            email="new_admin@ensai.fr",
            role="administrateur",
            actif=True,
            prenom="Super",
            nom="Admin",
            mdp_hash="",
        )
        res = cmd_create(args)

    assert res == 0
    mock_create.assert_called_once()


def test_cmd_reset_password_success_and_not_found():
    """Vérifie la réinitialisation de mot de passe par le CLI."""
    # 1. Succès
    args_ok = argparse.Namespace(email="admin@ensai.fr", password="NewPassword2026!")
    mock_user = User(
        id_utilisateur=1,
        email="admin@ensai.fr",
        role="administrateur",
        actif=False,
        prenom="A",
        nom="B",
        mdp_hash="",
    )

    with (
        patch("scripts.manage_admin.UserDao.get_by_email", return_value=mock_user),
        patch("scripts.manage_admin.UserDao.update_password") as mock_pwd,
        patch("scripts.manage_admin.UserDao.update_actif") as mock_actif,
    ):
        res = cmd_reset_password(args_ok)

    assert res == 0
    mock_pwd.assert_called_once()
    mock_actif.assert_called_once_with(1, True)

    # 2. Utilisateur non trouvé
    args_unknown = argparse.Namespace(email="inconnu@ensai.fr", password="NewPassword2026!")
    with patch("scripts.manage_admin.UserDao.get_by_email", return_value=None):
        res_fail = cmd_reset_password(args_unknown)

    assert res_fail == 1
