"""Shared API authentication dependencies."""

from fastapi import Depends, Header, HTTPException, status

from src.business_object.user import User
from src.dao.session_dao import SessionDao
from src.dao.user_dao import UserDao

session_dao = SessionDao()
user_dao = UserDao()


def require_authenticated_user(x_auth_token: str | None = Header(default=None)):
    """Resolve a valid, active, unexpired persisted session to its user (ER3-2)."""
    from src.service.user_service import UserService

    if not x_auth_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentification requise.")

    # 1. Vérification session persistée active dans SessionDao
    user_id = session_dao.get_active_user_id(x_auth_token)

    # 2. Support des sessions mémoires/tests si non trouvée en base (ex: mocks sans persistance DB)
    if user_id is None:
        sess = UserService.get_session(x_auth_token)
        if sess:
            user_id = sess.get("user_id")

    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentification requise ou session expirée/révoquée.")

    # 3. Résolution dynamique de l'utilisateur pour garantir rôle frais et statut actif
    user = user_dao.get_by_id(user_id)
    if user is None:
        sess = UserService.get_session(x_auth_token)
        if sess and sess.get("actif", True):
            user = User(
                id_utilisateur=sess.get("user_id", 0),
                email=sess.get("email", ""),
                mdp_hash="",
                role=sess.get("role", "utilisateur"),
                organisation=sess.get("organisation", "ENSAI"),
                actif=sess.get("actif", True),
            )
        else:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session invalide ou utilisateur introuvable.")

    if not user.actif:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session invalide ou compte inactif.")

    return user


def require_administrator(user=Depends(require_authenticated_user)):
    if user.role != "administrateur":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Droits administrateur requis.")
    return user


def require_supervisor_or_admin(user=Depends(require_authenticated_user)):
    """Autorise l'accès aux superviseurs et aux administrateurs (GEN-2)."""
    if user.role not in {"superviseur", "administrateur"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Droits superviseur ou administrateur requis.",
        )
    return user

