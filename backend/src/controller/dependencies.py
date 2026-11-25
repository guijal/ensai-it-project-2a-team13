"""Shared API authentication dependencies (GEN-4: respect strict controller -> service -> dao)."""

from fastapi import Depends, Header, HTTPException, status

from src.business_object.user import User
from src.service.user_service import UserService

user_service = UserService()
session_dao = user_service.session_dao
user_dao = user_service.dao


def require_authenticated_user(
    x_auth_token: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> User:
    """Resolve a valid, active, unexpired persisted session to its user via UserService (ER3-2, GEN-4)."""
    token = x_auth_token
    if not token and authorization:
        if authorization.lower().startswith("bearer "):
            token = authorization[7:].strip()
        else:
            token = authorization.strip()

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentification requise."
        )

    user = user_service.get_authenticated_user(token)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentification requise ou session expirée/révoquée.",
        )

    if not user.actif:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session invalide ou compte inactif.",
        )

    return user


def require_administrator(user: User = Depends(require_authenticated_user)) -> User:
    """Autorise uniquement les utilisateurs disposant du rôle administrateur."""
    if user.role != "administrateur":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Droits administrateur requis."
        )
    return user


def require_supervisor_or_admin(user: User = Depends(require_authenticated_user)) -> User:
    """Autorise l'accès aux superviseurs et aux administrateurs (GEN-2)."""
    if user.role not in {"superviseur", "administrateur"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Droits superviseur ou administrateur requis.",
        )
    return user
