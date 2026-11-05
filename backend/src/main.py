"""
Main entry point for the FastAPI web service.

Initializes logging, loads environment variables, and registers the API routers.
"""

import sys
from pathlib import Path

# Assure que le dossier parent 'backend' est dans sys.path pour résoudre les imports 'src.*'
_backend_dir = str(Path(__file__).resolve().parent.parent)
if _backend_dir not in sys.path:
    sys.path.insert(0, _backend_dir)

# ruff: noqa: E402
from fastapi import Depends, FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse

from src.controller import admin_controller, auth_controller, redaction_controller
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

### Documentation interactive :
* **Swagger UI** : `/docs`
* **ReDoc** : `/redoc`
""",
    version="1.0.0",
    openapi_tags=tags_metadata,
)

app.add_middleware(LogMiddleware)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """
    Intercepts Pydantic 422 errors to log them safely without sensitive payload leakage.
    Conforms to CNIL logging recommendations and OWASP API8: never log or echo raw request body.
    """
    sanitized_errors = [{k: v for k, v in err.items() if k != "input"} for err in exc.errors()]
    logger.warning("Erreur de validation sur %s : %s", request.url.path, sanitized_errors)

    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": sanitized_errors},
    )


# ---------------------------------------------------------------------------
# Routers
#
# Register every router here, once, so that this file never has to be modified
# again while the application grows:
# ---------------------------------------------------------------------------

app.include_router(redaction_controller.router)
app.include_router(auth_controller.router)
app.include_router(admin_controller.router)


@app.get("/", include_in_schema=False)
async def redirect_to_docs():
    """Redirect to the API documentation"""
    return RedirectResponse(url="/docs")


@app.get(
    "/health",
    tags=["Système & Maintenance"],
    summary="Sonde de disponibilité (Healthcheck)",
    description="Vérifie la disponibilité et le bon fonctionnement du service web FastAPI.",
)
async def health():
    """Liveness probe"""
    return {"status": "ok"}


@app.get(
    "/reset_database",
    tags=["Système & Maintenance"],
    summary="Réinitialisation de la base de données",
    description="Réinitialise le schéma relationnel et recharge les tables de référence PostgreSQL.",
)
def reset_database(_admin=Depends(require_administrator)):
    """Reset the database"""
    logger.info("Database reset")
    success = ResetDatabase().run()

    return {"message": f"Database re-initialization - {'SUCCESS' if success else 'FAILURE'}"}


# Run the FastAPI application
if __name__ == "__main__":
    import os

    import uvicorn

    uvicorn.run(
        "src.main:app",
        reload=True,
        host=os.getenv("UVICORN_HOST", "127.0.0.1"),
        port=int(os.getenv("UVICORN_PORT", "5000")),
    )

    logger.info("Webservice stopped")
