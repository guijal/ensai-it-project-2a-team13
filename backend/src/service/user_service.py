import logging
import secrets
import sqlite3
from typing import Any

import psycopg2

from src.business_object.user import User
from src.dao.session_dao import SessionDao
from src.dao.user_dao import UserDao
from utils.log_utils import log
from utils.security import hash_password, is_legacy_password_hash, verify_password

logger = logging.getLogger(__name__)

_PERSISTENCE_ERRORS = (sqlite3.Error, psycopg2.Error, OSError, RuntimeError, ValueError, TypeError)

# Precomputed dummy PBKDF2 hash to ensure constant-time response and prevent user enumeration (ER3-3)
_DUMMY_PBKDF2_HASH = hash_password("dummy_password_for_timing_protection_123456")


class UserService:
    """Service de gestion des utilisateurs et d'authentification."""

    _sessions: dict[str, dict[str, Any]] = {}

    def __init__(
        self, user_dao: UserDao | None = None, session_dao: SessionDao | None = None
    ) -> None:
        """Initialize the user service with optional DAO overrides for testing."""
        self.dao = user_dao if user_dao is not None else UserDao()
        self.session_dao = session_dao if session_dao is not None else SessionDao()

    def get_authenticated_user(self, token: str | None) -> User | None:
        """Résout un jeton d'accès en utilisateur actif et authentifié (GEN-4)."""
        if not token:
            return None

        # 1. Vérification session persistée active dans SessionDao
        try:
            user_id = self.session_dao.get_active_user_id(token)
        except _PERSISTENCE_ERRORS:
            user_id = None

        # 2. Support des sessions mémoire / tests si non trouvée en base
        if user_id is None:
            sess = self.get_session(token)
            if sess:
                user_id = sess.get("user_id")

        if user_id is None:
            return None

        # 3. Résolution dynamique de l'utilisateur pour garantir rôle frais et statut actif
        user = self.dao.get_by_id(user_id)
        if user is None:
            sess = self.get_session(token)
            if sess and sess.get("actif", True):
                return User(
                    id_utilisateur=sess.get("user_id", 0),
                    email=sess.get("email", ""),
                    mdp_hash="",
                    role=sess.get("role", "utilisateur"),
                    organisation=sess.get("organisation", "ENSAI"),
                    actif=sess.get("actif", True),
                )
            return None

        return user

    @classmethod
    def get_session(cls, token: str | None) -> dict[str, Any] | None:
        """Récupère les informations de session associées à un jeton d'accès (ER3-2)."""
        if not token:
            return None
        try:
            if SessionDao().is_token_revoked_or_expired(token):
                cls._sessions.pop(token, None)
                return None
        except _PERSISTENCE_ERRORS as exc:
            logger.debug("Vérification statut session en base impossible : %s", exc)

        if token in cls._sessions:
            sess = cls._sessions[token]
            user_id = sess.get("user_id")
            if user_id is not None:
                try:
                    user = UserDao().get_by_id(user_id)
                    if user:
                        if not user.actif:
                            cls._sessions.pop(token, None)
                            return None
                        sess["role"] = user.role
                except _PERSISTENCE_ERRORS as exc:
                    logger.debug("Impossible d'actualiser le rôle de session : %s", exc)
            return sess

        try:
            user_id = SessionDao().get_active_user_id(token)
            if user_id is not None:
                user = UserDao().get_by_id(user_id)
                if user and user.actif:
                    sess = {
                        "access_token": token,
                        "user_id": user.id_utilisateur,
                        "email": user.email,
                        "role": user.role,
                        "prenom": user.prenom,
                        "nom": user.nom,
                        "organisation": user.organisation,
                    }
                    cls._sessions[token] = sess
                    return sess
        except _PERSISTENCE_ERRORS as exc:
            logger.debug("Échec résolution session en base : %s", exc)
        return None

    @classmethod
    def register_session(cls, token: str, session: dict[str, Any]) -> None:
        """Enregistre une session active en mémoire (utilisé lors du login ou des tests)."""
        cls._sessions[token] = session

    @classmethod
    def revoke_session(cls, token: str) -> None:
        """Supprime une session active du cache mémoire."""
        cls._sessions.pop(token, None)

    @classmethod
    def revoke_user_sessions(cls, user_id: int) -> None:
        """Révoque toutes les sessions en mémoire pour un utilisateur donné."""
        to_del = [tok for tok, s in cls._sessions.items() if s.get("user_id") == user_id]
        for tok in to_del:
            cls._sessions.pop(tok, None)

    @classmethod
    def clear_all_sessions(cls) -> None:
        """Purger toutes les sessions actives en mémoire (utilisé lors du reset global)."""
        cls._sessions.clear()

    def logout(self, token: str) -> None:
        """Révoque une session à la fois en mémoire et en base de données (ER3-2)."""
        self.revoke_session(token)
        try:
            self.session_dao.revoke_session(token)
        except _PERSISTENCE_ERRORS as exc:
            logger.warning("Échec de la révocation de la session en base : %s", exc)

    def authenticate(
        self, email: str, password: str, ip_address: str = "", user_agent: str = ""
    ) -> dict[str, Any] | None:
        """Authentifie un utilisateur par son email et son mot de passe (ou hash).

        Args:
            email: Adresse email.
            password: Mot de passe en clair reçu du client.
            ip_address: Adresse IP du client.
            user_agent: User-Agent du navigateur ou client HTTP.

        Returns:
            Dictionnaire des informations de session de l'utilisateur, ou None si échec.
        """
        user = self.dao.get_by_email(email.strip().lower())
        if user is None or not user.actif:
            # Constant-time dummy verification to mitigate account enumeration via timing attacks (ER3-3, ER3-5)
            verify_password(password, _DUMMY_PBKDF2_HASH)
            logger.warning("Échec d'authentification (identifiants invalides ou compte inactif)")
            return None

        if not verify_password(password, user.mdp_hash):
            logger.warning("Échec d'authentification (identifiants invalides ou compte inactif)")
            return None

        if is_legacy_password_hash(user.mdp_hash):
            user.mdp_hash = hash_password(password)
            self.dao.update_password_hash(user.id_utilisateur, user.mdp_hash)

        # Mise à jour de la dernière connexion
        try:
            self.dao.update_derniere_connexion(user.id_utilisateur)
        except _PERSISTENCE_ERRORS as e:
            logger.warning("Impossible de mettre à jour derniere_connexion : %s", e)

        token = f"token_{secrets.token_urlsafe(32)}"
        try:
            self.session_dao.create(user.id_utilisateur, token, ip_address, user_agent)
        except _PERSISTENCE_ERRORS as exc:
            logger.warning("Impossible de persister la session en base : %s", exc)

        session_info = {
            "access_token": token,
            "user_id": user.id_utilisateur,
            "email": user.email,
            "role": user.role,
            "prenom": user.prenom,
            "nom": user.nom,
            "organisation": user.organisation,
        }
        self.register_session(token, session_info)
        return session_info

    def register(
        self,
        email: str,
        mdp_hash_or_plain: str,
        prenom: str = "",
        nom: str = "",
        organisation: str = "",
    ) -> User:
        """Enregistre un nouvel utilisateur.

        Args:
            email: Adresse email.
            mdp_hash_or_plain: Mot de passe en clair, haché côté serveur avec un sel aléatoire.
            prenom: Prénom de l'utilisateur.
            nom: Nom de l'utilisateur.
            organisation: Nom de l'organisation.

        Returns:
            L'utilisateur créé.

        Raises:
            ValueError: Si l'utilisateur existe déjà ou si les paramètres sont invalides.
        """
        return self._create_user(email, mdp_hash_or_plain, prenom, nom, organisation, "utilisateur")

    def _create_user(
        self, email: str, password: str, prenom: str, nom: str, organisation: str, role: str
    ) -> User:
        """Validate uniqueness, hash the password, and persist a new User record."""
        email = email.strip().lower()
        existing = self.dao.get_by_email(email)
        if existing is not None:
            raise ValueError("Un compte existe déjà avec ces informations.")

        final_hash = hash_password(password)

        user = User(
            email=email,
            mdp_hash=final_hash,
            prenom=prenom.strip(),
            nom=nom.strip(),
            role=role,
            organisation=organisation.strip(),
            actif=True,
        )
        return self.dao.create(user)

    def create_user_with_role(
        self,
        email: str,
        password: str,
        prenom: str = "",
        nom: str = "",
        organisation: str = "",
        role: str = "utilisateur",
    ) -> User:
        """Create a user with an explicit role for a protected admin route."""
        if role not in {"utilisateur", "superviseur", "administrateur"}:
            raise ValueError(f"Rôle invalide : {role}")
        return self._create_user(email, password, prenom, nom, organisation, role)

    def list_all_users(self) -> list[User]:
        """Return user domain objects; API serialization belongs to the controller."""
        return self.dao.list_all()

    @log
    def update_user_role(self, user_id: int, new_role: str) -> bool:
        """Met à jour le rôle d'un utilisateur et synchronise les sessions actives (ER3-2)."""
        if new_role not in {"utilisateur", "superviseur", "administrateur"}:
            raise ValueError(f"Rôle invalide : {new_role}")
        updated = self.dao.update_role(user_id, new_role)
        if updated:
            for s in self._sessions.values():
                if s.get("user_id") == user_id:
                    s["role"] = new_role
        return updated

    @log
    def update_user_status(self, user_id: int, actif: bool) -> bool:
        """Active ou désactive un utilisateur et révoque immédiatement ses sessions (ER3-2)."""
        updated = self.dao.update_actif(user_id, actif)
        if updated and not actif:
            self.session_dao.revoke_user_sessions(user_id)
            self.revoke_user_sessions(user_id)
        return updated

    @log
    def change_password(
        self,
        user_id: int,
        current_password: str,
        new_password: str,
        ip_address: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        """Modifie de manière sécurisée le mot de passe d'un utilisateur (ER3-2, ER3-3).

        1. Vérifie le mot de passe actuel en temps constant.
        2. Vérifie la non-réutilisation de l'ancien mot de passe.
        3. Hache le nouveau mot de passe avec un sel cryptographique unique et PBKDF2 (600 000 itérations).
        4. Met à jour le condensat en base de données.
        5. Révoque toutes les sessions existantes de l'utilisateur.
        6. Génère un nouveau jeton de session pour l'utilisateur sur le client appelant.

        Args:
            user_id: Identifiant de l'utilisateur.
            current_password: Mot de passe actuel fourni.
            new_password: Nouveau mot de passe.
            ip_address: Adresse IP du client.
            user_agent: User-Agent du client.

        Returns:
            Dictionnaire des informations de la nouvelle session active.

        Raises:
            ValueError: Si le mot de passe actuel est erroné ou si le compte est inactif.
        """
        user = self.dao.get_by_id(user_id)
        if user is None or not user.actif:
            verify_password(current_password, _DUMMY_PBKDF2_HASH)
            raise ValueError("Utilisateur introuvable ou compte inactif.")

        if not verify_password(current_password, user.mdp_hash):
            raise ValueError("Le mot de passe actuel est incorrect.")

        if current_password == new_password:
            raise ValueError("Le nouveau mot de passe doit être différent du mot de passe actuel.")

        new_hash = hash_password(new_password)
        updated = self.dao.update_password(user_id, new_hash)
        if not updated:
            raise ValueError("Échec de la mise à jour du mot de passe.")

        # Révoquer l'ensemble des sessions en cours pour forcer l'invalidation sur tous les devices (ER3-2)
        try:
            self.session_dao.revoke_user_sessions(user_id)
        except _PERSISTENCE_ERRORS as exc:
            logger.warning("Échec de la révocation des sessions en base : %s", exc)
        self.revoke_user_sessions(user_id)

        # Générer un nouveau jeton frais pour l'utilisateur appelant
        new_token = f"token_{secrets.token_urlsafe(32)}"
        try:
            self.session_dao.create(user.id_utilisateur, new_token, ip_address, user_agent)
        except _PERSISTENCE_ERRORS as exc:
            logger.warning("Impossible de persister la nouvelle session : %s", exc)

        session_info = {
            "access_token": new_token,
            "user_id": user.id_utilisateur,
            "email": user.email,
            "role": user.role,
            "prenom": user.prenom,
            "nom": user.nom,
            "organisation": user.organisation,
        }
        self.register_session(new_token, session_info)
        return session_info

    def is_system_initialized(self) -> bool:
        """Vérifie si la plateforme a déjà été initialisée avec au moins un administrateur actif."""
        return self.dao.count_admins() > 0

    def setup_admin(
        self,
        email: str,
        password: str,
        prenom: str = "",
        nom: str = "",
        organisation: str = "ENSAI",
        ip_address: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        """Crée le tout premier administrateur du système (Setup Wizard).

        Verrouillage strict : lève une ValueError si un administrateur existe déjà.
        """
        if self.is_system_initialized():
            raise ValueError("Le système a déjà été initialisé avec un compte administrateur.")

        norm_email = email.strip().lower()
        existing = self.dao.get_by_email(norm_email)
        if existing:
            raise ValueError("Cette adresse email est déjà utilisée.")

        mdp_hash = hash_password(password)
        admin_user = User(
            id_utilisateur=0,
            email=norm_email,
            mdp_hash=mdp_hash,
            prenom=prenom.strip(),
            nom=nom.strip(),
            role="administrateur",
            organisation=organisation.strip() or "ENSAI",
            actif=True,
        )
        created_user = self.dao.create(admin_user)

        session = self.authenticate(
            norm_email, password, ip_address=ip_address, user_agent=user_agent
        )
        if not session:
            token = f"token_{secrets.token_urlsafe(32)}"
            try:
                self.session_dao.create(created_user.id_utilisateur, token, ip_address, user_agent)
            except _PERSISTENCE_ERRORS as exc:
                logger.warning("Impossible de persister la session d'initialisation : %s", exc)
            session = {
                "access_token": token,
                "user_id": created_user.id_utilisateur,
                "email": created_user.email,
                "role": "administrateur",
                "prenom": created_user.prenom,
                "nom": created_user.nom,
                "organisation": created_user.organisation,
            }
            self.register_session(token, session)
        return session
