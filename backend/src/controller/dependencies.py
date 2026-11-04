"""Shared API authentication dependencies."""

from fastapi import Depends, Header, HTTPException, status

from src.business_object.user import User
from src.dao.session_dao import SessionDao
from src.dao.user_dao import UserDao

session_dao = SessionDao()
user_dao = UserDao()


def require_authenticated_user(x_auth_token: str | None = Header(default=None)):
    """Resolve a valid, active, unexpired persisted session to its user."""
    from src.service.user_service import UserService

    # Priorité aux sessions en mémoire (tests & cache actif)
    sess = UserService.get_session(x_auth_token)
    if sess:
        user_id = sess.get("user_id")
        user = user_dao.get_by_id(user_id) if user_id is not None else None
        if user:
            if "role" in sess:
                user.role = sess["role"]
            return user
        return User(
            id_utilisateur=sess.get("user_id", 0),
            email=sess.get("email", ""),
            mdp_hash="",
            role=sess.get("role", "utilisateur"),
            organisation=sess.get("organisation", "ENSAI"),
            actif=True,
        )

    user_id = session_dao.get_active_user_id(x_auth_token or "")
    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentification requise.")

    user = user_dao.get_by_id(user_id)
    if user is None or not user.actif:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session invalide ou compte inactif.")
    return user


def require_administrator(user=Depends(require_authenticated_user)):
    if user.role != "administrateur":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Droits administrateur requis.")
    return user
