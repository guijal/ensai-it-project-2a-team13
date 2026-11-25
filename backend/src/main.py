"""
Main entry point for the FastAPI web service.

Initializes logging, loads environment variables, and registers the API routers.
"""

import os
import sys
from pathlib import Path

# Assure que le dossier parent 'backend' est dans sys.path pour résoudre les imports 'src.*'
_backend_dir = str(Path(__file__).resolve().parent.parent)
if _backend_dir not in sys.path:
    sys.path.insert(0, _backend_dir)

# ruff: noqa: E402
from fastapi import Depends, FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.middleware.base import BaseHTTPMiddleware

from src.controller import (
    admin_controller,
    auth_controller,
    llm_config_controller,
    redaction_controller,
    redaction_stream_controller,
)
from src.controller.dependencies import require_administrator
from utils.env_variables import display_values, load_environment_variables
from utils.log_utils import LogMiddleware, get_logger, initialize_logs
from utils.reset_database import ResetDatabase

logger = get_logger(__name__)

# Initialization
initialize_logs("Webservice")

load_environment_variables()
display_values()


tags_metadata = [
    {
        "name": "Caviardage",
        "description": "Endpoints d'analyse, détection de PII (hybride Regex + LLM) et caviardage de documents textuels.",
    },
    {
        "name": "Authentification",
        "description": "Endpoints de connexion et d'inscription des utilisateurs.",
    },
    {
        "name": "Administration & Audit",
        "description": "Gestion des utilisateurs, habilitations et registre d'audit des caviardages.",
    },
    {
        "name": "Configuration LLM",
        "description": "Endpoints de consultation, modification dynamique et test du modèle LLM souverain.",
    },
    {
        "name": "Système & Maintenance",
        "description": "Endpoints d'état de santé du service et réinitialisation de la base de données.",
    },
]

# Activation conditionnelle de la documentation interactive (ER1-5)
_enable_docs = os.getenv("ENABLE_DOCS", "true").lower() in ("true", "1", "yes")

app = FastAPI(
    title="Anonymia API",
    description="""
API REST souveraine pour la détection et le caviardage automatique de données à caractère personnel (PII).

### Fonctionnalités principales :
* **Détection Hybride** : combinaison d'expressions régulières haute fidélité (emails, téléphones, IBAN, NIR, etc.) et de modèles de langage souverains (LLM) pour les entités contextuelles (noms, adresses, entreprises...).
* **Protection anti-injection (Couche 2)** : détection préventive et blocage immédiat des tentatives d'injection de prompt.
* **Stratégies de caviardage** : masquage structuré par balises indexées (`[NOM_1]`, `[EMAIL_1]`) ou pseudonymisation contextuelle avec conservation de cohérence.
* **Résilience & mode dégradé** : bascule automatique transparente sur les règles regex en cas d'indisponibilité du service LLM.
* **Configuration dynamique du LLM** : réglage en temps réel du fournisseur (Ollama local ou SSP Cloud), du modèle et des timeouts.
* **Administration & Audit (DAO)** : gestion des comptes et rôles utilisateurs, journalisation sécurisée des caviardages.
""",
    version="1.0.0",
    openapi_tags=tags_metadata,
    docs_url="/docs" if _enable_docs else None,
    redoc_url="/redoc" if _enable_docs else None,
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Injecte les en-têtes HTTP de sécurité recommandés par l'ANSSI et OWASP (ER1-5)."""

    async def dispatch(self, request: Request, call_next):
        """Inject security headers on every HTTP response."""
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        if request.url.scheme == "https":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response


# En-têtes de sécurité et CORS
app.add_middleware(SecurityHeadersMiddleware)

_raw_origins = os.getenv(
    "CORS_ORIGINS", "http://localhost:8501,http://127.0.0.1:8501,http://localhost:8000"
)
_allowed_origins = [o.strip() for o in _raw_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

app.add_middleware(LogMiddleware)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """
    Intercepts Pydantic 422 errors to log them safely without sensitive payload leakage.
    Conforms to CNIL logging recommendations and OWASP API8: never log or echo raw request body.
    """
    sanitized_errors = []
    for err in exc.errors():
        clean_err = {}
        for k, v in err.items():
            if k == "input":
                continue
            if k == "ctx" and isinstance(v, dict):
                clean_err[k] = {ck: str(cv) for ck, cv in v.items()}
            else:
                clean_err[k] = v
        sanitized_errors.append(clean_err)

    logger.warning("Erreur de validation sur %s : %s", request.url.path, sanitized_errors)

    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": sanitized_errors},
    )


# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------

app.include_router(redaction_controller.router)
app.include_router(redaction_stream_controller.router)
app.include_router(llm_config_controller.router)
app.include_router(auth_controller.router)
app.include_router(admin_controller.router)


@app.get("/", include_in_schema=False)
async def redirect_to_docs():
    """Redirection racine vers la documentation si activée, ou statut d'accueil."""
    if _enable_docs:
        return RedirectResponse(url="/docs")
    return {"message": "Anonymia Sovereign API", "status": "running"}


@app.get(
    "/health",
    tags=["Système & Maintenance"],
    summary="Sonde de disponibilité (Healthcheck)",
    description="Vérifie la disponibilité et le bon fonctionnement du service web FastAPI.",
)
async def health():
    """Liveness probe"""
    return {"status": "ok"}


@app.post(
    "/reset_database",
    tags=["Système & Maintenance"],
    summary="Réinitialisation de la base de données (Administrateur uniquement)",
    description="Réinitialise le schéma relationnel et recharge les tables de référence. Réservé aux administrateurs via méthode POST (GEN-7).",
)
@app.post(
    "/api/v1/reset_database",
    tags=["Système & Maintenance"],
    summary="Réinitialisation de la base de données (Alias v1)",
    include_in_schema=False,
)
def reset_database(_admin=Depends(require_administrator)):
    """Reset the database to clean uninitialized state for setup wizard."""
    logger.info("Database reset initiated by administrator.")
    from src.service.user_service import UserService

    success = ResetDatabase().run(seed=False)
    UserService.clear_all_sessions()

    return {"message": f"Database re-initialization - {'SUCCESS' if success else 'FAILURE'}"}


# Run the FastAPI application
if __name__ == "__main__":
    import uvicorn

    # ER1-5 : reload désactivé par défaut en environnement standard, activable via UVICORN_RELOAD=true
    reload_mode = os.getenv("UVICORN_RELOAD", "false").lower() in ("true", "1", "yes")

    uvicorn.run(
        "src.main:app",
        reload=reload_mode,
        host=os.getenv("UVICORN_HOST", "127.0.0.1"),
        port=int(os.getenv("UVICORN_PORT", "5000")),
    )

    logger.info("Webservice stopped")
