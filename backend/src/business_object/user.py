from dataclasses import dataclass
from datetime import datetime


@dataclass
class User:
    """Représente un utilisateur de la plateforme Anonymia."""

    email: str
    mdp_hash: str
    prenom: str = ""
    nom: str = ""
    role: str = "utilisateur"
    organisation: str = ""
    actif: bool = True
    id_utilisateur: int | None = None
    date_creation: datetime | None = None
    derniere_connexion: datetime | None = None


# Alias de rétro-compatibilité
Utilisateur = User
