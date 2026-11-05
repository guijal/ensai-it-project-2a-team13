import logging

from fastapi import APIRouter, Header, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field

from src.service.user_service import UserService

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Authentification"])
user_service = UserService()


class LoginRequest(BaseModel):
    """Corps de requête pour la connexion (ER2-4, ER3-4)."""

    email: EmailStr = Field(..., max_length=255, description="Adresse e-mail de l'utilisateur", examples=["admin@anonymia.ensai.fr"])
    password: str = Field(..., min_length=1, max_length=128, description="Mot de passe saisi par l'utilisateur")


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
    """Corps de requête pour la création d'un compte utilisateur avec validation (ER2-4, ER3-4)."""

    email: EmailStr = Field(..., max_length=255, description="Adresse e-mail professionnelle valide", examples=["agent.redaction@ensai.fr"])
    mdp_hash: str = Field(..., min_length=8, max_length=128, description="Mot de passe (8 caractères min) ; le serveur le hache avant stockage")
    prenom: str = Field(default="", max_length=100, description="Prénom")
    nom: str = Field(default="", max_length=100, description="Nom de famille")
    organisation: str = Field(default="ENSAI", max_length=100, description="Organisation de rattachement")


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
def login(request: LoginRequest, http_request: Request):
    """Vérifie les identifiants et renvoie la session."""
    session = user_service.authenticate(
        email=request.email,
        password=request.password,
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
def register(request: RegisterRequest):
    """Enregistre un nouvel utilisateur."""
    try:
        user = user_service.register(
            email=request.email,
            mdp_hash_or_plain=request.mdp_hash,
            prenom=request.prenom,
            nom=request.nom,
            organisation=request.organisation,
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
            detail="Impossible de finaliser l'inscription avec ces informations.",
        ) from exc


@router.post(
    "/auth/logout",
    status_code=status.HTTP_200_OK,
    summary="Déconnexion utilisateur",
    description="Révoque la session active en base et en mémoire (ER3-2).",
)
@router.post("/api/v1/auth/logout", status_code=status.HTTP_200_OK, include_in_schema=False)
def logout(x_auth_token: str | None = Header(default=None)):
    """Révoque le jeton d'authentification passé dans X-Auth-Token."""
    if x_auth_token:
        user_service.logout(x_auth_token)
    return {"message": "Session révoquée avec succès."}
