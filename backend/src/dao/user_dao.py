import logging

from src.business_object.user import User
from src.dao.db_connection import DBConnection
from utils.log_utils import log

logger = logging.getLogger(__name__)


class UserDao:
    """Data Access Object pour la table utilisateur."""

    def get_by_email(self, email: str) -> User | None:
        """Recherche un utilisateur par son adresse e-mail.

        Args:
            email: Adresse e-mail de l'utilisateur.

        Returns:
            L'utilisateur correspondant ou None s'il n'existe pas.
        """
        try:
            with DBConnection().connection as connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT * FROM utilisateur WHERE email = %(email)s",
                        {"email": email},
                    )
                    row = cursor.fetchone()
        except Exception as e:
            logger.error("Erreur lors de la recherche par email : %s", e)
            raise

        if row is None:
            return None
        return self._row_to_utilisateur(row)

    def get_by_id(self, id_utilisateur: int) -> User | None:
        """Recherche un utilisateur par son identifiant.

        Args:
            id_utilisateur: Identifiant numérique de l'utilisateur.

        Returns:
            L'utilisateur correspondant ou None.
        """
        try:
            with DBConnection().connection as connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT * FROM utilisateur WHERE id_utilisateur = %(id)s",
                        {"id": id_utilisateur},
                    )
                    row = cursor.fetchone()
        except Exception as e:
            logger.error("Erreur lors de la recherche par id : %s", e)
            raise

        if row is None:
            return None
        return self._row_to_utilisateur(row)

    def list_all(self) -> list[User]:
        """Retourne la liste de tous les utilisateurs.

        Returns:
            Liste des utilisateurs enregistrés.
        """
        try:
            with DBConnection().connection as connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT * FROM utilisateur ORDER BY id_utilisateur"
                    )
                    rows = cursor.fetchall()
        except Exception as e:
            logger.error("Erreur lors du listing des utilisateurs : %s", e)
            raise

        return [self._row_to_utilisateur(row) for row in rows]

    def create(self, utilisateur: User) -> User:
        """Insère un nouvel utilisateur en base de données.

        Args:
            utilisateur: Objet User à insérer.

        Returns:
            L'utilisateur créé avec son identifiant généré.
        """
        try:
            with DBConnection().connection as connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        INSERT INTO utilisateur
                            (email, mdp_hash, prenom, nom, role, organisation, actif)
                        VALUES
                            (%(email)s, %(mdp_hash)s, %(prenom)s, %(nom)s,
                             %(role)s, %(organisation)s, %(actif)s)
                        RETURNING id_utilisateur, date_creation
                        """,
                        {
                            "email": utilisateur.email,
                            "mdp_hash": utilisateur.mdp_hash,
                            "prenom": utilisateur.prenom,
                            "nom": utilisateur.nom,
                            "role": utilisateur.role,
                            "organisation": utilisateur.organisation,
                            "actif": utilisateur.actif,
                        },
                    )
                    row = cursor.fetchone()
                    utilisateur.id_utilisateur = row["id_utilisateur"]
                    utilisateur.date_creation = row["date_creation"]
        except Exception as e:
            logger.error("Erreur lors de la création de l'utilisateur : %s", e)
            raise

        return utilisateur

    @log
    def update_role(self, id_utilisateur: int, role: str) -> bool:
        """Met à jour le rôle d'un utilisateur.

        Args:
            id_utilisateur: Identifiant de l'utilisateur.
            role: Nouveau rôle ('utilisateur', 'superviseur', 'administrateur').

        Returns:
            True si la mise à jour a été effectuée.
        """
        try:
            with DBConnection().connection as connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        UPDATE utilisateur
                           SET role = %(role)s
                         WHERE id_utilisateur = %(id)s
                        """,
                        {"id": id_utilisateur, "role": role},
                    )
                    return cursor.rowcount > 0
        except Exception as e:
            logger.error("Erreur lors de la mise à jour du rôle : %s", e)
            raise

    @log
    def update_actif(self, id_utilisateur: int, actif: bool) -> bool:
        """Active ou désactive un compte utilisateur (suppression logique).

        Args:
            id_utilisateur: Identifiant de l'utilisateur.
            actif: True pour activer, False pour désactiver.

        Returns:
            True si la mise à jour a été effectuée.
        """
        try:
            with DBConnection().connection as connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        UPDATE utilisateur
                           SET actif = %(actif)s
                         WHERE id_utilisateur = %(id)s
                        """,
                        {"id": id_utilisateur, "actif": actif},
                    )
                    return cursor.rowcount > 0
        except Exception as e:
            logger.error("Erreur lors de la mise à jour du statut actif : %s", e)
            raise

    @log
    def update_derniere_connexion(self, id_utilisateur: int) -> bool:
        """Met à jour l'horodatage de dernière connexion.

        Args:
            id_utilisateur: Identifiant de l'utilisateur.

        Returns:
            True si la mise à jour a été effectuée.
        """
        try:
            with DBConnection().connection as connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        UPDATE utilisateur
                           SET derniere_connexion = CURRENT_TIMESTAMP
                         WHERE id_utilisateur = %(id)s
                        """,
                        {"id": id_utilisateur},
                    )
                    return cursor.rowcount > 0
        except Exception as e:
            logger.error("Erreur lors de la mise à jour de dernière connexion : %s", e)
            raise

    @log
    def update_password_hash(self, id_utilisateur: int, password_hash: str) -> bool:
        """Replace a legacy password hash after successful authentication."""
        try:
            with DBConnection().connection as connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "UPDATE utilisateur SET mdp_hash = %(mdp_hash)s WHERE id_utilisateur = %(id)s",
                        {"id": id_utilisateur, "mdp_hash": password_hash},
                    )
                    return cursor.rowcount > 0
        except Exception as e:
            logger.error("Erreur lors de la mise à niveau du mot de passe : %s", e)
            raise

    @log
    def update_password(self, id_utilisateur: int, password_hash: str) -> bool:
        """Met à jour le mot de passe (condensat PBKDF2) d'un utilisateur."""
        return self.update_password_hash(id_utilisateur, password_hash)

    def count_admins(self) -> int:
        """Compte le nombre d'administrateurs actifs en base."""
        try:
            with DBConnection().connection as connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT COUNT(*) AS cnt FROM utilisateur WHERE role = 'administrateur' AND actif = TRUE"
                    )
                    row = cursor.fetchone()
                    if row is None:
                        return 0
                    if isinstance(row, dict):
                        return int(row.get("cnt", 0))
                    return int(list(dict(row).values())[0])
        except Exception as e:
            logger.error("Erreur lors du comptage des administrateurs : %s", e)
            raise

    @staticmethod
    def _row_to_utilisateur(row: dict) -> User:
        """Convertit une ligne de résultat PostgreSQL en objet User."""
        return User(
            id_utilisateur=row["id_utilisateur"],
            email=row["email"],
            mdp_hash=row["mdp_hash"],
            prenom=row["prenom"],
            nom=row["nom"],
            role=row["role"],
            organisation=row["organisation"],
            actif=row["actif"],
            date_creation=row.get("date_creation"),
            derniere_connexion=row.get("derniere_connexion"),
        )

