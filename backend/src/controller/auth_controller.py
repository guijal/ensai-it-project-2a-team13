import logging
import time
from collections import defaultdict

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from src.business_object.user import User
from src.controller.dependencies import require_authenticated_user
from src.service.user_service import UserService
from utils.security import validate_password_complexity

logger = logging.getLogger(__name__)


class LoginAttemptTracker:
    """Compteur en mémoire des tentatives de connexion pour limiter le bruteforce (ER3-4)."""

    def __init__(self, max_attempts: int = 5, lock_duration_sec: int = 900) -> None:
        """Configure max failed attempts and lockout duration in seconds."""
        self.max_attempts = max_attempts
        self.lock_duration_sec = lock_duration_sec
        self._failures: dict[str, list[float]] = defaultdict(list)

    def is_locked(self, key: str) -> bool:
        """Return True if the given key has reached the failed-attempt threshold."""
        now = time.time()
        attempts = [t for t in self._failures[key] if now - t < self.lock_duration_sec]
        self._failures[key] = attempts
        return len(attempts) >= self.max_attempts

    def record_failure(self, key: str) -> None:
        """Record a failed login timestamp for the given key."""
        now = time.time()
        attempts = [t for t in self._failures[key] if now - t < self.lock_duration_sec]
        attempts.append(now)
        self._failures[key] = attempts

    def reset(self, key: str) -> None:
        """Clear recorded login failures for the given key."""
        self._failures.pop(key, None)


login_tracker = LoginAttemptTracker()


router = APIRouter(tags=["Authentification"])
user_service = UserService()


class LoginRequest(BaseModel):
    """Corps de requête pour la connexion (ER2-4, ER3-4)."""

    email: EmailStr = Field(
        ...,
        max_length=255,
        description="Adresse e-mail de l'utilisateur",
        examples=["admin@anonymia.ensai.fr"],
    )
    password: str = Field(
        ..., min_length=1, max_length=128, description="Mot de passe saisi par l'utilisateur"
    )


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

    email: EmailStr = Field(
        ...,
        max_length=255,
        description="Adresse e-mail professionnelle valide",
        examples=["agent.redaction@ensai.fr"],
    )
    mdp_hash: str = Field(
        ...,
        min_length=8,
        max_length=128,
        description="Mot de passe (8 caractères min, lettre + chiffre) ; le serveur le hache avant stockage",
    )
    prenom: str = Field(default="", max_length=100, description="Prénom")
    nom: str = Field(default="", max_length=100, description="Nom de famille")
    organisation: str = Field(
        default="ENSAI", max_length=100, description="Organisation de rattachement"
    )

    @field_validator("mdp_hash")
    @classmethod
    def check_password_complexity(cls, v: str) -> str:
        """Valide la complexité minimale du mot de passe."""
        return validate_password_complexity(v)


class ChangePasswordRequest(BaseModel):
    """Corps de requête pour la modification du mot de passe (ER2-4, ER3-3)."""

    current_password: str = Field(
        ..., min_length=1, max_length=128, description="Mot de passe actuel de l'utilisateur"
    )
    new_password: str = Field(..., min_length=8, max_length=128, description="Nouveau mot de passe")
    confirm_password: str = Field(
        ..., min_length=8, max_length=128, description="Confirmation du nouveau mot de passe"
    )

    @field_validator("new_password")
    @classmethod
    def check_password_complexity(cls, v: str) -> str:
        """Valide la complexité minimale du nouveau mot de passe."""
        return validate_password_complexity(v, prefix="Le nouveau mot de passe")

    @model_validator(mode="after")
    def validate_matching_passwords(self) -> "ChangePasswordRequest":
        """Vérifie la correspondance des mots de passe et le changement effectif."""
        if self.new_password != self.confirm_password:
            raise ValueError("Le nouveau mot de passe et sa confirmation ne correspondent pas.")
        if self.current_password == self.new_password:
            raise ValueError("Le nouveau mot de passe doit être différent du mot de passe actuel.")
        return self


class SetupStatusResponse(BaseModel):
    """Indique si la plateforme a déjà été initialisée avec au moins un administrateur."""

    is_initialized: bool = Field(
        ..., description="Vrai si au moins un administrateur existe en base"
    )


class SetupAdminRequest(BaseModel):
    """Corps de requête pour l'initialisation du premier compte administrateur (Setup Wizard)."""

    email: EmailStr = Field(
        ..., max_length=255, description="Adresse e-mail professionnelle de l'administrateur"
    )
    password: str = Field(
        ...,
        min_length=8,
        max_length=128,
        description="Mot de passe fort (8 caractères min, lettre + chiffre)",
    )
    prenom: str = Field(default="", max_length=100, description="Prénom")
    nom: str = Field(default="", max_length=100, description="Nom de famille")
    organisation: str = Field(
        default="ENSAI", max_length=100, description="Organisation de rattachement"
    )

    @field_validator("password")
    @classmethod
    def check_password_complexity(cls, v: str) -> str:
        """Valide la complexité minimale du mot de passe administrateur."""
        return validate_password_complexity(v)


@router.get(
    "/setup/status",
    response_model=SetupStatusResponse,
    summary="Statut d'initialisation de la plateforme",
    description="Indique si la plateforme a déjà été initialisée avec un compte administrateur.",
)
@router.get("/api/v1/setup/status", response_model=SetupStatusResponse, include_in_schema=False)
def setup_status():
    """Renvoie l'état d'initialisation de la plateforme (présence d'au moins un admin)."""
    return SetupStatusResponse(is_initialized=user_service.is_system_initialized())


@router.post(
    "/setup/admin",
    response_model=LoginResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Initialisation du premier compte administrateur (Setup Wizard)",
    description="Crée le premier compte administrateur. Verrouillé irrévocablement dès qu'un admin existe.",
    responses={
        201: {"description": "Premier administrateur initialisé avec succès et session connectée."},
        403: {"description": "Le système a déjà été initialisé avec un compte administrateur."},
        400: {"description": "Données d'initialisation invalides."},
    },
)
@router.post(
    "/api/v1/setup/admin",
    response_model=LoginResponse,
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
def setup_admin(request: SetupAdminRequest, http_request: Request):
    """Crée le premier administrateur du système."""
    client_ip = http_request.client.host if http_request.client else "127.0.0.1"
    user_agent = http_request.headers.get("user-agent", "")
    try:
        session = user_service.setup_admin(
            email=request.email,
            password=request.password,
            prenom=request.prenom,
            nom=request.nom,
            organisation=request.organisation,
            ip_address=client_ip,
            user_agent=user_agent,
        )
        return LoginResponse(**session)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc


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
    client_ip = http_request.client.host if http_request.client else "127.0.0.1"
    tracker_key = f"{client_ip}:{request.email.lower()}"
    if login_tracker.is_locked(tracker_key):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Trop de tentatives de connexion échouées. Compte temporairement verrouillé pendant 15 minutes.",
        )

    session = user_service.authenticate(
        email=request.email,
        password=request.password,
        ip_address=client_ip,
        user_agent=http_request.headers.get("user-agent", ""),
    )
    if not session:
        login_tracker.record_failure(tracker_key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identifiants incorrects ou compte inactif.",
        )
    login_tracker.reset(tracker_key)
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


@router.put(
    "/auth/password",
    status_code=status.HTTP_200_OK,
    summary="Modification sécurisée du mot de passe",
    description="Permet à l'utilisateur connecté de modifier son mot de passe après vérification de son mot de passe actuel (ER3-2, ER3-3).",
    responses={
        200: {"description": "Mot de passe modifié avec succès. Nouveau jeton émis."},
        400: {
            "description": "Mot de passe actuel incorrect ou réutilisation de l'ancien mot de passe."
        },
        401: {"description": "Authentification requise."},
        422: {"description": "Nouveau mot de passe non conforme ou confirmation divergente."},
        429: {"description": "Trop de tentatives échouées sur le mot de passe actuel."},
    },
)
@router.put("/api/v1/auth/password", status_code=status.HTTP_200_OK, include_in_schema=False)
def change_password(
    request: ChangePasswordRequest,
    raw_request: Request,
    current_user: User = Depends(require_authenticated_user),
):
    """Met à jour le mot de passe de l'utilisateur authentifié et renouvelle sa session."""
    client_ip = raw_request.client.host if raw_request.client else "127.0.0.1"
    tracker_key = f"pwd_change:{client_ip}:{current_user.email.lower()}"
    if login_tracker.is_locked(tracker_key):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Trop de tentatives échouées sur le mot de passe actuel. Modification temporairement verrouillée pendant 15 minutes.",
        )

    ip_address = raw_request.client.host if raw_request.client else ""
    user_agent = raw_request.headers.get("user-agent", "")
    try:
        new_session = user_service.change_password(
            user_id=current_user.id_utilisateur,
            current_password=request.current_password,
            new_password=request.new_password,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        login_tracker.reset(tracker_key)
        return {
            "message": "Mot de passe modifié avec succès.",
            "access_token": new_session["access_token"],
        }
    except ValueError as exc:
        login_tracker.record_failure(tracker_key)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
