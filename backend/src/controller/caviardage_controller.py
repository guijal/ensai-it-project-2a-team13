import logging
import time
from typing import Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from src.business_object.document import Document, RedactionContext
from src.service.detection_service import DetectionService
from src.service.llm.injection_prefilter import InjectionPrefilter
from src.service.redaction_service import RedactionService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["Caviardage"])

# Singletons des services
detection_service = DetectionService()
redaction_service = RedactionService()
injection_prefilter = InjectionPrefilter()


class SanitizeRequest(BaseModel):
    """Corps de la requête de caviardage de document."""

    text: str = Field(..., description="Contenu textuel du document à anonymiser")
    filename: str = Field(default="document.txt", description="Nom du fichier source")
    detection_method: Literal["hybrid", "regex"] = Field(
        default="hybrid", description="Méthode de détection ('hybrid' ou 'regex')"
    )
    redaction_strategy: Literal["masking", "pseudonym"] = Field(
        default="masking", description="Stratégie de substitution ('masking' ou 'pseudonym')"
    )
    population_size: str | None = Field(
        default=None, description="Contexte de taille de population (ex: 'Petite structure (< 50)')"
    )


class PiiEntityResponse(BaseModel):
    type: str
    valeur: str
    masque: str
    debut: int
    fin: int
    detecteur: str
    confiance: float


class SanitizeResponse(BaseModel):
    txt_caviarde: str
    pii_detectees: list[PiiEntityResponse]
    detecteurs_utilises: list[str]
    mode_degrade: bool
    degraded_reason: str | None = None
    doc_hash: str


def _parse_population_size(raw_size: str | None) -> int | None:
    if not raw_size:
        return None
    if "< 50" in raw_size:
        return 30
    if "50 - 500" in raw_size:
        return 200
    return 10000


@router.post("/sanitize", response_model=SanitizeResponse)
async def sanitize_document(request: SanitizeRequest):
    """
    Traite et caviarde un document textuel conformément aux règles RGPD et de sécurité.
    1. Couche 2 : Contrôle anti-injection de prompt.
    2. Détection asynchrone concurrente (Regex + LLM).
    3. Caviardage selon la stratégie choisie (Masquage indexé ou Pseudonymisation).
    """
    text = request.text
    if not text.strip():
        return SanitizeResponse(
            txt_caviarde="",
            pii_detectees=[],
            detecteurs_utilises=[],
            mode_degrade=False,
            doc_hash=Document("").sha256(),
        )

    # 1. Vérification sécurité Couche 2 : Interception des motifs d'injection
    suspected_rules = injection_prefilter.matched_rules(text)
    if suspected_rules:
        logger.warning(
            "Tentative de Prompt Injection interceptée : %s", sorted(suspected_rules)
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "ALERTE SECURITE - TENTATIVE D'INJECTION DETECTEE : "
                "Le document contient des motifs visant à détourner les instructions du système."
            ),
        )

    # 2. Détection parallèle avec gestion du mode dégradé
    outcome = await detection_service.detect_async(text, method=request.detection_method)

    # 3. Préparation du document et contexte
    pop_size = _parse_population_size(request.population_size)
    context = RedactionContext(population_size=pop_size)
    doc = Document(content=text, context=context, filename=request.filename)

    # 4. Caviardage
    result = redaction_service.redact(
        doc=doc,
        entities=outcome.entities,
        strategy_name=request.redaction_strategy,
    )

    # 5. Formatage de la réponse conforme à l'interface Streamlit
    pii_responses: list[PiiEntityResponse] = []
    for entity in outcome.entities:
        original_val = entity.get_text(text)
        mask = result.mapping.get(original_val, "[MASQUE]")
        pii_responses.append(
            PiiEntityResponse(
                type=entity.pii_type.value,
                valeur=original_val,
                masque=mask,
                debut=entity.start,
                fin=entity.end,
                detecteur=entity.detector,
                confiance=entity.confidence,
            )
        )

    return SanitizeResponse(
        txt_caviarde=result.text,
        pii_detectees=pii_responses,
        detecteurs_utilises=outcome.detectors_used,
        mode_degrade=outcome.degraded(),
        degraded_reason=outcome.degraded_reason,
        doc_hash=doc.sha256(),
    )


# ---------------------------------------------------------------------------
# Endpoints de Configuration LLM (Ollama & SSPCloud)
# ---------------------------------------------------------------------------


class LlmConfigRequest(BaseModel):
    base_url: str = Field(default="http://localhost:11434/v1")
    model: str = Field(default="qwen3.5:2b")
    timeout: float = Field(default=30.0, ge=1.0)
    api_key: str | None = None


class LlmConfigResponse(BaseModel):
    base_url: str
    model: str
    timeout: float
    is_available: bool
    installed_models: list[str]


class LlmTestResponse(BaseModel):
    success: bool
    model: str
    latency_ms: int
    message: str


@router.get("/config/llm", response_model=LlmConfigResponse)
async def get_llm_configuration():
    """Récupère la configuration actuelle du modèle LLM et la liste des modèles installés."""
    config = detection_service.get_llm_config()
    return LlmConfigResponse(**config)


@router.post("/config/llm", response_model=LlmConfigResponse)
async def update_llm_configuration(request: LlmConfigRequest):
    """Met à jour dynamiquement le modèle LLM et ses paramètres de connexion."""
    try:
        updated = detection_service.configure_llm(
            base_url=request.base_url,
            model=request.model,
            timeout=request.timeout,
            api_key=request.api_key,
        )
        return LlmConfigResponse(**updated)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post("/config/llm/test", response_model=LlmTestResponse)
async def test_llm_connection():
    """Teste la connectivité réelle et mesure la latence avec le modèle actuellement configuré."""
    t0 = time.perf_counter()
    config = detection_service.get_llm_config()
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

