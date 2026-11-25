"""API controller for sovereign LLM configuration, inspection, and connectivity testing."""

import asyncio
import logging
import time

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from src.controller import redaction_controller
from src.controller.dependencies import require_authenticated_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["Configuration LLM"])


class LlmConfigRequest(BaseModel):
    """Paramètres de configuration du service d'inférence LLM souverain."""

    provider: str = Field(
        default="Ollama (local)",
        description="Nom du fournisseur : 'Ollama (local)' ou 'SSPCloud (vLLM)'",
        examples=["Ollama (local)"],
    )
    base_url: str = Field(
        default="http://localhost:11434/v1",
        description="URL de base de l'API compatible OpenAI (Ollama local ou plateforme SSP Cloud)",
        examples=["http://localhost:11434/v1"],
    )
    model: str = Field(
        default="qwen3.5:2b",
        description="Identifiant ou tag du modèle de langage utilisé pour l'extraction de PII contextuelles",
        examples=["qwen3.5:2b"],
    )
    timeout: float = Field(
        default=30.0,
        ge=1.0,
        le=180.0,
        description="Délai d'attente maximal en secondes avant bascule en mode dégradé (1.0 à 180.0s)",
        examples=[30.0],
    )
    api_key: str | None = Field(
        default=None,
        description="Jeton d'authentification Bearer (obligatoire pour SSP Cloud / API distante, optionnel pour Ollama local)",
        examples=[None],
    )
    user_id: int | None = Field(
        default=None,
        description="Identifiant numérique de l'utilisateur cible (réservé aux administrateurs)",
        examples=[1],
    )
    is_global: bool = Field(
        default=False,
        description="Si True et exécuté par un administrateur, met à jour la configuration globale du système",
        examples=[False],
    )


class LlmConfigResponse(BaseModel):
    """État actuel de la configuration et de la disponibilité du service LLM."""

    provider: str = Field(default="Ollama (local)", description="Nom du fournisseur actif")
    base_url: str = Field(
        ..., description="URL de base active de l'API LLM", examples=["http://localhost:11434/v1"]
    )
    model: str = Field(..., description="Nom du modèle actuellement actif", examples=["qwen3.5:2b"])
    timeout: float = Field(..., description="Délai d'attente actif en secondes", examples=[30.0])
    is_available: bool = Field(
        ...,
        description="Indique si le modèle est actuellement opérationnel et joignable",
        examples=[True],
    )
    installed_models: list[str] = Field(
        default_factory=list,
        description="Liste des modèles installés et disponibles localement",
        examples=[["qwen3.5:2b", "gemma2:2b"]],
    )
    is_custom: bool = Field(
        default=False,
        description="Indique si la configuration est spécifique à l'utilisateur connecté",
    )
    has_api_key: bool = Field(default=False, description="Indique si une clé API est configurée")
    api_key_masked: str | None = Field(
        default=None, description="Représentation masquée de la clé API"
    )
    system_model: str | None = Field(
        default=None, description="Modèle global par défaut du système"
    )


class LlmTestResponse(BaseModel):
    """Résultat du test de connectivité et de latence."""

    success: bool = Field(..., description="Statut de la connexion au LLM", examples=[True])
    model: str = Field(..., description="Modèle testé", examples=["qwen3.5:2b"])
    latency_ms: int = Field(
        ..., description="Latence aller-retour mesurée en millisecondes", examples=[45]
    )
    message: str = Field(
        ...,
        description="Message d'information ou diagnostic d'erreur",
        examples=["Modèle 'qwen3.5:2b' opérationnel sur http://localhost:11434/v1."],
    )


@router.get(
    "/config/llm",
    response_model=LlmConfigResponse,
    summary="Consulter la configuration LLM",
    description="Récupère les paramètres actuels du modèle LLM souverain, son état de disponibilité et la liste des modèles installés.",
    responses={
        200: {
            "description": "Configuration LLM active et statut de disponibilité.",
        },
    },
)
async def get_llm_configuration(
    base_url: str | None = None,
    user_id: int | None = Query(None),
    current_user=Depends(require_authenticated_user),
):
    """Récupère la configuration actuelle du modèle LLM et la liste des modèles installés."""
    detection_service = redaction_controller.detection_service
    if base_url:
        from src.service.llm.llm_client import LlmClient
        from src.service.llm.url_validator import validate_llm_url

        is_admin = current_user.role == "administrateur"
        try:
            validate_llm_url(base_url, is_admin=is_admin)
        except ValueError as val_err:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(val_err)
            ) from val_err
        try:
            probe_client = LlmClient(base_url=base_url)
            models = await asyncio.to_thread(probe_client.list_models)
            is_avail = await asyncio.to_thread(probe_client.is_available)
            return LlmConfigResponse(
                provider="Ollama (local)"
                if "localhost" in probe_client.base_url or "127.0.0.1" in probe_client.base_url
                else "SSPCloud (vLLM)",
                base_url=probe_client.base_url,
                model=probe_client.model,
                timeout=probe_client.timeout,
                is_available=is_avail,
                installed_models=models,
            )
        except Exception as exc:
            logger.debug("Impossible de sonder l'URL LLM demandée (%s) : %s", base_url, exc)

    target_user_id = (
        user_id
        if (current_user.role == "administrateur" and user_id is not None)
        else current_user.id_utilisateur
    )
    is_owner = target_user_id == current_user.id_utilisateur
    config = await asyncio.to_thread(detection_service.get_llm_config, user_id=target_user_id)
    # ER2-5 : Un administrateur visualisant la configuration d'un tiers ne voit aucun extrait de clé
    if not is_owner and config.get("has_api_key"):
        config["api_key_masked"] = "********"
    return LlmConfigResponse(**config)


@router.post(
    "/config/llm",
    response_model=LlmConfigResponse,
    summary="Mettre à jour la configuration LLM",
    description="Met à jour dynamiquement à chaud le fournisseur LLM (Ollama / SSP Cloud), le modèle sélectionné et les délais de temporisation.",
    responses={
        200: {
            "description": "Nouvelle configuration LLM appliquée avec succès.",
        },
        400: {
            "description": "Paramètres de configuration invalides ou rejetés.",
        },
    },
)
async def update_llm_configuration(
    request: LlmConfigRequest,
    current_user=Depends(require_authenticated_user),
):
    """Met à jour dynamiquement le modèle LLM et ses paramètres de connexion."""
    detection_service = redaction_controller.detection_service
    is_admin = current_user.role == "administrateur"
    if is_admin and request.is_global:
        target_user_id = None
    elif is_admin and request.user_id is not None:
        target_user_id = request.user_id
    else:
        target_user_id = current_user.id_utilisateur

    try:
        updated = await asyncio.to_thread(
            detection_service.configure_llm,
            base_url=request.base_url,
            model=request.model,
            timeout=request.timeout,
            api_key=request.api_key,
            provider=request.provider,
            user_id=target_user_id,
            is_admin=is_admin,
        )
        if target_user_id is None and is_admin:
            try:
                detection_service.dao.delete_by_user_id(current_user.id_utilisateur)
                detection_service.pool.invalidate(current_user.id_utilisateur)
            except Exception as exc:
                logger.debug("Invalidation config perso après maj globale : %s", exc)
        return LlmConfigResponse(**updated)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.delete(
    "/config/llm",
    response_model=LlmConfigResponse,
    summary="Réinitialiser la configuration LLM",
    description="Supprime la personnalisation LLM du compte actif pour rétablir la configuration par défaut du système.",
)
async def reset_llm_configuration(
    user_id: int | None = Query(None),
    current_user=Depends(require_authenticated_user),
):
    """Rétablit les paramètres LLM par défaut du système pour l'utilisateur."""
    detection_service = redaction_controller.detection_service
    target_user_id = (
        user_id
        if (current_user.role == "administrateur" and user_id is not None)
        else current_user.id_utilisateur
    )
    if target_user_id is not None:
        reset_cfg = detection_service.reset_llm_config(target_user_id)
        return LlmConfigResponse(**reset_cfg)
    return LlmConfigResponse(**detection_service.get_llm_config())


@router.post(
    "/config/llm/test",
    response_model=LlmTestResponse,
    summary="Tester la connectivité et la latence du LLM",
    description="Effectue une requête de diagnostic en direct vers le LLM configuré et mesure la latence réseau en millisecondes.",
    responses={
        200: {
            "description": "Résultat du diagnostic de connexion et mesure de latence.",
        },
    },
)
async def test_llm_connection(
    user_id: int | None = Query(None),
    current_user=Depends(require_authenticated_user),
):
    """Teste la connectivité réelle et mesure la latence avec le modèle actuellement configuré."""
    detection_service = redaction_controller.detection_service
    target_user_id = (
        user_id
        if (current_user.role == "administrateur" and user_id is not None)
        else current_user.id_utilisateur
    )
    t0 = time.perf_counter()
    config = await asyncio.to_thread(detection_service.get_llm_config, user_id=target_user_id)
    is_avail = config["is_available"]
    latency = int((time.perf_counter() - t0) * 1000)

    if is_avail:
        msg = f"Modèle '{config['model']}' opérationnel sur {config['base_url']}."
    else:
        msg = (
            f"Le modèle '{config['model']}' n'est pas joignable ou n'est pas encore téléchargé dans Ollama. "
            f"Vérifiez qu'Ollama est lancé ou exécutez dans un terminal : ollama run {config['model']}"
        )

    return LlmTestResponse(
        success=is_avail,
        model=config["model"],
        latency_ms=latency,
        message=msg,
    )
