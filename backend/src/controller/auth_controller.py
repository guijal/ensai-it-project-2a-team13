import logging

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field

from src.service.user_service import UserService

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Authentification"])
user_service = UserService()


class LoginRequest(BaseModel):
    """Corps de requête pour la connexion."""

    email: str = Field(..., description="Adresse e-mail de l'utilisateur", examples=["admin@anonymia.ensai.fr"])
    password: str = Field(..., description="Mot de passe en clair ou condensat SHA-256")


class LoginResponse(BaseModel):
    """Informations renvoyées suite à une authentification réussie."""

    access_token: str
    user_id: int
    email: str
    role: str
    prenom: str
    nom: str
    organisation: str


class RegisterRequest(BaseModel):
    """Corps de requête pour la création d'un compte utilisateur."""

    email: str = Field(..., description="Adresse e-mail professionnelle", examples=["agent.redaction@ensai.fr"])
    mdp_hash: str = Field(..., description="Mot de passe en clair ou condensat SHA-256")
    prenom: str = Field(default="", description="Prénom")
    nom: str = Field(default="", description="Nom de famille")
    organisation: str = Field(default="ENSAI", description="Organisation de rattachement")
    role: str = Field(default="utilisateur", description="Rôle demandé (utilisateur, superviseur, administrateur)")


@router.post(
    "/auth/login",
    response_model=LoginResponse,
    summary="Connexion utilisateur",
    description="Authentifie un utilisateur et renvoie son profil ainsi qu'un jeton de session.",
    responses={
        200: {"description": "Connexion réussie."},
        401: {"description": "Identifiants invalides ou compte inactif."},
    },
)
@router.post("/api/v1/auth/login", response_model=LoginResponse, include_in_schema=False)
async def login(request: LoginRequest, http_request: Request):
    """Vérifie les identifiants et renvoie la session."""
    session = user_service.authenticate(
        email=request.email,
        password_or_hash=request.password,
        ip_address=http_request.client.host if http_request.client else "",
        user_agent=http_request.headers.get("user-agent", ""),
    )
    if not session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identifiants incorrects ou compte inactif.",
        )
    return LoginResponse(**session)


@router.post(
    "/auth/register",
    status_code=status.HTTP_201_CREATED,
    summary="Création de compte",
    description="Enregistre un nouvel utilisateur dans la base de données PostgreSQL.",
    responses={
        201: {"description": "Compte créé avec succès."},
        400: {"description": "Données invalides ou adresse e-mail déjà enregistrée."},
    },
)
@router.post("/api/v1/auth/register", status_code=status.HTTP_201_CREATED, include_in_schema=False)
async def register(request: RegisterRequest):
    """Enregistre un nouvel utilisateur."""
    try:
        user = user_service.register(
            email=request.email,
            mdp_hash_or_plain=request.mdp_hash,
            prenom=request.prenom,
            nom=request.nom,
            organisation=request.organisation,
            # Public registration must never grant elevated permissions.
            role="utilisateur",
        )
        return {
            "message": "Compte créé avec succès.",
            "user_id": user.id_utilisateur,
            "email": user.email,
            "role": user.role,
        }
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
