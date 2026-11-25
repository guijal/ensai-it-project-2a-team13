import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, EmailStr, Field, field_validator

from src.controller.dependencies import require_administrator, require_supervisor_or_admin
from src.service.audit_service import AuditService
from src.service.db_config_service import (
    DbConfigService,
    DbTargetConfig,
    ResetActiveDbRequest,
    SqliteDbCreateRequest,
)
from src.service.db_metadata_service import DbMetadataService
from src.service.user_service import UserService
from utils.security import validate_password_complexity

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Administration & Audit"])
user_service = UserService()
audit_service = AuditService()
db_metadata_service = DbMetadataService()
db_config_service = DbConfigService()


class UpdateUserRequest(BaseModel):
    """Mise à jour des informations d'un utilisateur par l'administrateur."""

    role: str | None = Field(
        default=None, description="Nouveau rôle : utilisateur, superviseur, administrateur"
    )
    actif: bool | None = Field(
        default=None, description="Statut actif (désactivation logique si False)"
    )


class CreateUserRequest(BaseModel):
    """Création d'un compte et attribution de rôle réservées à l'administration (ER3-4)."""

    email: EmailStr = Field(..., max_length=255, description="Adresse e-mail valide")
    mdp_hash: str = Field(
        ..., min_length=8, max_length=128, description="Mot de passe robuste (lettre + chiffre)"
    )
    prenom: str = Field(default="", max_length=100)
    nom: str = Field(default="", max_length=100)
    organisation: str = Field(default="ENSAI", max_length=100)
    role: Literal["utilisateur", "superviseur", "administrateur"] = "utilisateur"

    @field_validator("mdp_hash")
    @classmethod
    def check_password_complexity(cls, v: str) -> str:
        """Valide la complexité minimale du mot de passe."""
        return validate_password_complexity(v)


@router.post("/admin/users", status_code=status.HTTP_201_CREATED)
@router.post("/api/v1/admin/users", status_code=status.HTTP_201_CREATED, include_in_schema=False)
def create_user(request: CreateUserRequest, _admin=Depends(require_administrator)):
    """Crée un compte utilisateur avec un rôle explicite (réservé aux administrateurs)."""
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
                    if user.derniere_connexion
                    else "Jamais"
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
    # Protection anti auto-verrouillage (Self-Lockout Prevention)
    if _admin.id_utilisateur == user_id:
        if request.actif is False:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Action interdite : vous ne pouvez pas désactiver votre propre compte administrateur.",
            )
        if request.role is not None and request.role != "administrateur":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Action interdite : vous ne pouvez pas révoquer vos propres privilèges administrateur.",
            )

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
def get_audit_logs(
    limit: int = Query(
        default=200, ge=1, le=1000, description="Nombre maximal d'enregistrements (1-1000)"
    ),
    _user=Depends(require_supervisor_or_admin),
):
    """Retourne la liste des opérations de caviardage enregistrées."""
    return [
        {
            "id": row["id_audit"],
            "date": row["date_traitement"].strftime("%Y-%m-%d %H:%M:%S")
            if row["date_traitement"]
            else "",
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
def get_table_data(
    table_name: str,
    limit: int = Query(
        default=200, ge=1, le=1000, description="Nombre maximal d'enregistrements (1-1000)"
    ),
    _admin=Depends(require_administrator),
):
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


@router.get(
    "/admin/db/config",
    summary="Configuration et état du moteur BDD (Administrateur)",
    description="Retourne le statut en temps réel et les métadonnées de connexion du moteur actif.",
    responses={200: {"description": "Statut du moteur de données."}},
)
@router.get("/api/v1/admin/db/config", include_in_schema=False)
def get_db_config(_admin=Depends(require_administrator)):
    """Retourne la configuration du moteur de base de données actuel."""
    return db_config_service.get_current_status()


@router.post(
    "/admin/db/inspect",
    summary="Inspecter et tester une base de données cible (Administrateur)",
    description="Sonde la base cible pour vérifier sa connectivité et dresser le bilan de pré-vol sans altération.",
    responses={
        200: {"description": "Rapport d'inspection de la base cible."},
        400: {"description": "Paramètres invalides."},
    },
)
@router.post("/api/v1/admin/db/inspect", include_in_schema=False)
def inspect_target_db(payload: DbTargetConfig, admin_user=Depends(require_administrator)):
    """Sonde la base cible sans modifier l'état actif."""
    try:
        return db_config_service.inspect_target(
            payload, current_admin_email=admin_user.email if hasattr(admin_user, "email") else None
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        logger.error("Erreur lors de l'inspection de la base cible : %s", exc)
        return {
            "connected": False,
            "error": "Échec d'inspection : vérifiez les paramètres réseau et les identifiants.",
        }


@router.post(
    "/admin/db/switch",
    summary="Basculer le moteur de base de données (Administrateur)",
    description="Exécute la bascule vers le nouveau moteur selon le mode sélectionné (Preserve, Clone, Reset).",
    responses={
        200: {"description": "Bascule réussie."},
        400: {"description": "Paramètres invalides ou mot de passe de confirmation erroné."},
        500: {"description": "Erreur serveur lors de la bascule."},
    },
)
@router.post("/api/v1/admin/db/switch", include_in_schema=False)
def switch_db(payload: DbTargetConfig, admin_user=Depends(require_administrator)):
    """Exécute la bascule du moteur de base de données."""
    try:
        return db_config_service.apply_switch(payload, current_admin=admin_user)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        logger.error("Erreur critique lors de la bascule de BDD : %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Échec de la bascule de base de données : {exc}",
        ) from exc


@router.get(
    "/admin/db/sqlite/files",
    summary="Lister les bases SQLite locales (Administrateur)",
    description="Retourne la liste des bases SQLite présentes dans data/ avec leur statut actif/inactif.",
    responses={200: {"description": "Liste des bases SQLite locales."}},
)
@router.get("/api/v1/admin/db/sqlite/files", include_in_schema=False)
def list_sqlite_files(_admin=Depends(require_administrator)):
    """Retourne la liste sécurisée des bases SQLite dans data/."""
    return db_config_service.list_sqlite_databases()


@router.post(
    "/admin/db/sqlite/create",
    summary="Créer une nouvelle base SQLite locale (Administrateur)",
    description="Crée une nouvelle base de données SQLite vierge dans data/ avec le schéma initialisé.",
    responses={
        201: {"description": "Base SQLite créée avec succès."},
        400: {"description": "Nom de fichier invalide ou fichier déjà existant."},
    },
    status_code=status.HTTP_201_CREATED,
)
@router.post(
    "/api/v1/admin/db/sqlite/create", status_code=status.HTTP_201_CREATED, include_in_schema=False
)
def create_sqlite_file(payload: SqliteDbCreateRequest, _admin=Depends(require_administrator)):
    """Crée une nouvelle base SQLite dans data/."""
    try:
        return db_config_service.create_sqlite_database(payload.filename)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Erreur lors de la création de la base SQLite : %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erreur serveur lors de la création de la base SQLite : {exc}",
        ) from exc


@router.post(
    "/admin/db/reset_active",
    summary="Réinitialiser la base de données active (Administrateur)",
    description="Remet à zéro la base de données active (schéma vierge, 0 utilisateur) après confirmation par mot de passe.",
    responses={
        200: {"description": "Base réinitialisée avec succès, redirection Setup Wizard."},
        400: {"description": "Mot de passe incorrect ou requête invalide."},
    },
)
@router.post("/api/v1/admin/db/reset_active", include_in_schema=False)
def reset_active_db(payload: ResetActiveDbRequest, admin_user=Depends(require_administrator)):
    """Réinitialise la base active après validation du mot de passe administrateur."""
    try:
        return db_config_service.reset_active_database(admin_user, payload.admin_password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Erreur lors de la réinitialisation de la base active : %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erreur lors de la réinitialisation : {exc}",
        ) from exc
