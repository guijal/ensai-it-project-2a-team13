import logging
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, EmailStr, Field, field_validator

from src.controller.dependencies import require_administrator, require_supervisor_or_admin
from src.service.audit_service import AuditService
from src.service.db_metadata_service import DbMetadataService
from src.service.user_service import UserService

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Administration & Audit"])
user_service = UserService()
audit_service = AuditService()
db_metadata_service = DbMetadataService()


class UpdateUserRequest(BaseModel):
    """Mise à jour des informations d'un utilisateur par l'administrateur."""

    role: str | None = Field(default=None, description="Nouveau rôle : utilisateur, superviseur, administrateur")
    actif: bool | None = Field(default=None, description="Statut actif (désactivation logique si False)")


class CreateUserRequest(BaseModel):
    """Création d'un compte et attribution de rôle réservées à l'administration (ER3-4)."""

    email: EmailStr = Field(..., max_length=255, description="Adresse e-mail valide")
    mdp_hash: str = Field(..., min_length=8, max_length=128, description="Mot de passe robuste (lettre + chiffre)")
    prenom: str = Field(default="", max_length=100)
    nom: str = Field(default="", max_length=100)
    organisation: str = Field(default="ENSAI", max_length=100)
    role: Literal["utilisateur", "superviseur", "administrateur"] = "utilisateur"

    @field_validator("mdp_hash")
    @classmethod
    def validate_password_complexity(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Le mot de passe doit comporter au moins 8 caractères.")
        if not re.search(r"[A-Za-z]", v) or not re.search(r"[0-9]", v):
            raise ValueError("Le mot de passe doit contenir au moins une lettre et un chiffre.")
        return v


@router.post("/admin/users", status_code=status.HTTP_201_CREATED)
@router.post("/api/v1/admin/users", status_code=status.HTTP_201_CREATED, include_in_schema=False)
def create_user(request: CreateUserRequest, _admin=Depends(require_administrator)):
    try:
        user = user_service.create_user_with_role(
            email=request.email,
            password=request.mdp_hash,
            prenom=request.prenom,
            nom=request.nom,
            organisation=request.organisation,
            role=request.role,
        )
        return {
            "message": "Compte créé avec succès.",
            "user_id": user.id_utilisateur,
            "email": user.email,
            "role": user.role,
        }
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get(
    "/admin/users",
    summary="Lister les utilisateurs (Administration)",
    description="Récupère la liste de tous les comptes utilisateurs avec leurs rôles et statuts.",
    responses={200: {"description": "Liste des utilisateurs."}},
)
@router.get("/api/v1/admin/users", include_in_schema=False)
def list_users(_admin=Depends(require_administrator)):
    """Retourne la liste complète des utilisateurs."""
    try:
        return [
            {
                "user_id": user.id_utilisateur,
                "email": user.email,
                "prenom": user.prenom,
                "nom": user.nom,
                "role": user.role,
                "organisation": user.organisation,
                "actif": user.actif,
                "derniere_connexion": (
                    user.derniere_connexion.strftime("%Y-%m-%d %H:%M")
                    if user.derniere_connexion else "Jamais"
                ),
            }
            for user in user_service.list_all_users()
        ]
    except Exception as exc:
        logger.error("Erreur lors de la récupération des utilisateurs : %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Impossible de récupérer les utilisateurs.",
        ) from exc


@router.put(
    "/admin/users/{user_id}",
    summary="Modifier un utilisateur (Rôle ou Statut actif)",
    description="Permet à l'administrateur de modifier le rôle d'un compte ou d'activer/désactiver ce compte.",
    responses={
        200: {"description": "Utilisateur mis à jour avec succès."},
        400: {"description": "Paramètres invalides."},
        404: {"description": "Utilisateur introuvable."},
    },
)
@router.put("/api/v1/admin/users/{user_id}", include_in_schema=False)
def update_user(user_id: int, request: UpdateUserRequest, _admin=Depends(require_administrator)):
    """Met à jour le rôle ou le statut actif d'un utilisateur."""
    updated = False
    if request.role is not None:
        try:
            ok = user_service.update_user_role(user_id, request.role)
            if not ok:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Utilisateur {user_id} introuvable.",
                )
            updated = True
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

    if request.actif is not None:
        ok = user_service.update_user_status(user_id, request.actif)
        if not ok:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Utilisateur {user_id} introuvable.",
            )
        updated = True

    if not updated:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Aucun champ à modifier fourni (role ou actif).",
        )

    return {"message": f"Utilisateur {user_id} mis à jour avec succès."}


@router.get(
    "/audit/logs",
    summary="Consulter le registre d'audit",
    description="Récupère l'historique et les métadonnées de caviardage sans stocker de texte brut.",
    responses={200: {"description": "Liste des entrées du journal d'audit."}},
)
@router.get("/api/v1/audit/logs", include_in_schema=False)
def get_audit_logs(limit: int = Query(default=200, ge=1, le=1000, description="Nombre maximal d'enregistrements (1-1000)"), _user=Depends(require_supervisor_or_admin)):
    """Retourne la liste des opérations de caviardage enregistrées."""
    return [
        {
            "id": row["id_audit"],
            "date": row["date_traitement"].strftime("%Y-%m-%d %H:%M:%S") if row["date_traitement"] else "",
            "utilisateur": row["email_utilisateur"] or "",
            "organisation": row["organisation"] or "",
            "doc_hash": row["doc_hash"],
            "nom_fichier": row["nom_fichier"] or "",
            "statut": row["statut"],
            "nb_pii": row["nb_pii"],
            "types_pii": row["types_pii"] or "",
            "detecteurs": row["detecteurs"] or "",
            "strategie": row["strategie"] or "masking",
            "methode_detection": row["methode_detection"] or "hybrid",
            "mode_degrade": row["mode_degrade"],
            "latence_ms": row["latence_ms"] or 0,
            "verdict_juge": row.get("verdict_juge") or "",
        }
        for row in audit_service.get_logs(limit=limit)
    ]


@router.get(
    "/admin/db/info",
    summary="Informations et volumétrie de la base de données",
    description="Récupère les informations techniques et le nombre de lignes par table.",
    responses={200: {"description": "Statistiques et informations de la base."}},
)
@router.get("/api/v1/admin/db/info", include_in_schema=False)
def get_database_info(_admin=Depends(require_administrator)):
    """Retourne le résumé technique de la base de données."""
    return db_metadata_service.get_database_info()


@router.get(
    "/admin/db/table/{table_name}",
    summary="Consulter une table de la base de données (Administrateur)",
    description="Permet à l'administrateur de consulter le contenu complet de n'importe quelle table de la BDD.",
    responses={
        200: {"description": "Contenu de la table sous forme de liste de dictionnaires."},
        400: {"description": "Nom de table non autorisé."},
    },
)
@router.get("/api/v1/admin/db/table/{table_name}", include_in_schema=False)
def get_table_data(table_name: str, limit: int = Query(default=200, ge=1, le=1000, description="Nombre maximal d'enregistrements (1-1000)"), _admin=Depends(require_administrator)):
    """Retourne les données brutes d'une table."""
    try:
        return db_metadata_service.get_table_data(table_name, limit=limit)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        logger.error("Erreur lors de la lecture de la table %s : %s", table_name, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Impossible de lire les données de la table.",
        ) from exc
