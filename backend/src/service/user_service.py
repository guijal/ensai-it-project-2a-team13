import logging
import secrets
from typing import Any

from src.business_object.user import User
from src.dao.user_dao import UserDao
from utils.log_utils import log
from utils.security import hash_password

logger = logging.getLogger(__name__)


class UserService:
    """Service de gestion des utilisateurs et d'authentification."""

    _sessions: dict[str, dict[str, Any]] = {}

    def __init__(self, user_dao: UserDao | None = None) -> None:
        self.dao = user_dao if user_dao is not None else UserDao()

    @classmethod
    def get_session(cls, token: str | None) -> dict[str, Any] | None:
        """Récupère les informations de session associées à un jeton d'accès."""
        if not token:
            return None
        return cls._sessions.get(token)

    @classmethod
    def register_session(cls, token: str, session: dict[str, Any]) -> None:
        """Enregistre une session active (utilisé lors du login ou des tests)."""
        cls._sessions[token] = session

    @log
    def authenticate(self, email: str, password_or_hash: str) -> dict[str, Any] | None:
        """Authentifie un utilisateur par son email et son mot de passe (ou hash).

        Args:
            email: Adresse email.
            password_or_hash: Mot de passe en clair ou déjà hashé en SHA-256.

        Returns:
            Dictionnaire des informations de session de l'utilisateur, ou None si échec.
        """
        user = self.dao.get_by_email(email.strip().lower())
        if user is None or not user.actif:
            logger.warning("Authentification rejetée pour %s (inconnu ou inactif)", email)
            return None

        # Le mot de passe peut être déjà hashé (depuis le frontend) ou en clair
        expected_hash = user.mdp_hash
        candidate_hash = password_or_hash
        if len(password_or_hash) != 64 or not all(c in "0123456789abcdefABCDEF" for c in password_or_hash):
            candidate_hash = hash_password(password_or_hash)

        if not secrets.compare_digest(candidate_hash.lower(), expected_hash.lower()):
            logger.warning("Mot de passe incorrect pour %s", email)
            return None

        # Mise à jour de la dernière connexion
        try:
            self.dao.update_derniere_connexion(user.id_utilisateur)
        except Exception as e:
            logger.warning("Impossible de mettre à jour derniere_connexion : %s", e)

        token = f"token_{secrets.token_hex(16)}"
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

    @log
    def register(
        self,
        email: str,
        mdp_hash_or_plain: str,
        prenom: str = "",
        nom: str = "",
        organisation: str = "",
        role: str = "utilisateur",
    ) -> User:
        """Enregistre un nouvel utilisateur.

        Args:
            email: Adresse email.
            mdp_hash_or_plain: Mot de passe en clair ou hashé SHA-256.
            prenom: Prénom de l'utilisateur.
            nom: Nom de l'utilisateur.
            organisation: Nom de l'organisation.
            role: Rôle attribué (par défaut 'utilisateur').

        Returns:
            L'utilisateur créé.

        Raises:
            ValueError: Si l'utilisateur existe déjà ou si les paramètres sont invalides.
        """
        email = email.strip().lower()
        existing = self.dao.get_by_email(email)
        if existing is not None:
            raise ValueError(f"Un compte existe déjà pour l'adresse {email}")

        if len(mdp_hash_or_plain) == 64 and all(c in "0123456789abcdefABCDEF" for c in mdp_hash_or_plain):
            final_hash = mdp_hash_or_plain.lower()
        else:
            final_hash = hash_password(mdp_hash_or_plain)

        valid_roles = {"utilisateur", "superviseur", "administrateur"}
        if role not in valid_roles:
            role = "utilisateur"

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
        return self.dao.update_actif(user_id, actif)


# Alias
UtilisateurService = UserService
