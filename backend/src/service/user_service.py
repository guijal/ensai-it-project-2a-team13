import logging
import secrets
from typing import Any

from src.business_object.user import User
from src.dao.user_dao import UserDao
from src.dao.session_dao import SessionDao
from utils.log_utils import log
from utils.security import hash_password, is_legacy_password_hash, verify_password

logger = logging.getLogger(__name__)


class UserService:
    """Service de gestion des utilisateurs et d'authentification."""

    def __init__(self, user_dao: UserDao | None = None, session_dao: SessionDao | None = None) -> None:
        self.dao = user_dao if user_dao is not None else UserDao()
        self.session_dao = session_dao if session_dao is not None else SessionDao()

    @log
    def authenticate(
        self, email: str, password: str, ip_address: str = "", user_agent: str = ""
    ) -> dict[str, Any] | None:
        """Authentifie un utilisateur par son email et son mot de passe (ou hash).

        Args:
            email: Adresse email.
            password: Mot de passe en clair reçu du client.

        Returns:
            Dictionnaire des informations de session de l'utilisateur, ou None si échec.
        """
        user = self.dao.get_by_email(email.strip().lower())
        if user is None or not user.actif:
            logger.warning("Authentification rejetée pour %s (inconnu ou inactif)", email)
            return None

        if not verify_password(password, user.mdp_hash):
            logger.warning("Mot de passe incorrect pour %s", email)
            return None

        if is_legacy_password_hash(user.mdp_hash):
            user.mdp_hash = hash_password(password)
            self.dao.update_password_hash(user.id_utilisateur, user.mdp_hash)

        # Mise à jour de la dernière connexion
        try:
            self.dao.update_derniere_connexion(user.id_utilisateur)
        except Exception as e:
            logger.warning("Impossible de mettre à jour derniere_connexion : %s", e)

        token = f"token_{secrets.token_urlsafe(32)}"
        self.session_dao.create(user.id_utilisateur, token, ip_address, user_agent)
        return {
            "access_token": token,
            "user_id": user.id_utilisateur,
            "email": user.email,
            "role": user.role,
            "prenom": user.prenom,
            "nom": user.nom,
            "organisation": user.organisation,
        }

    @log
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
        email = email.strip().lower()
        existing = self.dao.get_by_email(email)
        if existing is not None:
            raise ValueError(f"Un compte existe déjà pour l'adresse {email}")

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

    @log
    def create_user_with_role(
        self, email: str, password: str, prenom: str = "", nom: str = "",
        organisation: str = "", role: str = "utilisateur",
    ) -> User:
        """Create a user with an explicit role for a protected admin route."""
        if role not in {"utilisateur", "superviseur", "administrateur"}:
            raise ValueError(f"Rôle invalide : {role}")
        return self._create_user(email, password, prenom, nom, organisation, role)

    @log
    def list_all_users(self) -> list[dict[str, Any]]:
        """Liste tous les utilisateurs sous forme de dictionnaires."""
        users = self.dao.list_all()
        return [
            {
                "user_id": u.id_utilisateur,
                "email": u.email,
                "prenom": u.prenom,
                "nom": u.nom,
                "role": u.role,
                "organisation": u.organisation,
                "actif": u.actif,
                "derniere_connexion": (
                    u.derniere_connexion.strftime("%Y-%m-%d %H:%M")
                    if u.derniere_connexion
                    else "Jamais"
                ),
            }
            for u in users
        ]

    @log
    def update_user_role(self, user_id: int, new_role: str) -> bool:
        """Met à jour le rôle d'un utilisateur."""
        if new_role not in {"utilisateur", "superviseur", "administrateur"}:
            raise ValueError(f"Rôle invalide : {new_role}")
        return self.dao.update_role(user_id, new_role)

    @log
    def update_user_status(self, user_id: int, actif: bool) -> bool:
        """Active ou désactive un utilisateur."""
        updated = self.dao.update_actif(user_id, actif)
        if updated and not actif:
            self.session_dao.revoke_user_sessions(user_id)
        return updated


# Alias
UtilisateurService = UserService
