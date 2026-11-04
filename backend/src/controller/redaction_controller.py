import logging
import time
from typing import Literal

from fastapi import APIRouter, Header, HTTPException, Query, status
from pydantic import BaseModel, Field

from src.business_object.document import Document, RedactionContext
from src.service.audit_service import AuditService
from src.service.detection_service import DetectionService
from src.service.llm.injection_prefilter import InjectionPrefilter
from src.service.redaction_service import RedactionService
from src.service.user_service import UserService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["Caviardage"])

# Singletons des services
detection_service = DetectionService()
redaction_service = RedactionService()
injection_prefilter = InjectionPrefilter()
audit_service = AuditService()


class SanitizeRequest(BaseModel):
    """Corps de la requête de caviardage de document."""

    text: str = Field(
        ...,
        description="Contenu textuel brut du document administratif à analyser et anonymiser",
        examples=["M. Jean Dupont, joignable au 06 12 34 56 78 ou jean.dupont@ensai.fr, réside à Paris."],
    )
    filename: str = Field(
        default="document.txt",
        description="Nom du fichier source pour la traçabilité",
        examples=["rapport_annuel.txt"],
    )
    detection_method: Literal["hybrid", "regex"] = Field(
        default="hybrid",
        description=(
            "Méthode de détection souhaitée : 'hybrid' combine détection Regex et LLM souverain, "
            "'regex' utilise uniquement les expressions régulières haute fidélité."
        ),
        examples=["hybrid"],
    )
    redaction_strategy: Literal["masking", "pseudonym"] = Field(
        default="masking",
        description=(
            "Stratégie de caviardage appliquée : 'masking' pour des balises indexées type [NOM_1], "
            "'pseudonym' pour des pseudonymes synthétiques et cohérents."
        ),
        examples=["masking"],
    )
    population_size: str | None = Field(
        default=None,
        description="Contexte d'échelle de l'organisation pour ajuster le risque de ré-identification",
        examples=["Petite structure (< 50)"],
    )
    injection_filter: bool = Field(
        default=True,
        description=(
            "Rejette le document si le préfiltre y repère une tentative d'injection (Couche 2). "
            "Désactivé, le document est analysé et le modèle reste averti de la tentative."
        ),
        examples=[True],
    )
    user_id: int | None = Field(
        default=None,
        description="Identifiant numérique de l'utilisateur effectuant le caviardage",
        examples=[1],
    )
    user_email: str | None = Field(
        default=None,
        description="Adresse e-mail ou nom d'utilisateur",
        examples=["agent.redaction@ensai.fr"],
    )
    user_organisation: str | None = Field(
        default="",
        description="Organisation de rattachement de l'utilisateur",
        examples=["ENSAI Admin"],
    )


class PiiEntityResponse(BaseModel):
    """Entité personnelle (PII) détectée dans le document."""

    type: str = Field(..., description="Type de l'entité PII (ex: EMAIL, NOM, TELEPHONE, IBAN)", examples=["EMAIL"])
    valeur: str = Field(..., description="Valeur originale du texte détecté", examples=["jean.dupont@ensai.fr"])
    masque: str = Field(..., description="Valeur de substitution appliquée", examples=["[EMAIL_1]"])
    debut: int = Field(..., description="Indice de début (caractère) dans le texte original", examples=[35])
    fin: int = Field(..., description="Indice de fin (caractère) dans le texte original", examples=[56])
    detecteur: str = Field(..., description="Nom du détecteur ayant repéré l'entité (RegexDetector ou LlmDetector)", examples=["RegexDetector"])
    confiance: float = Field(..., description="Indice de confiance de la détection (de 0.0 à 1.0)", examples=[1.0])


class SanitizeResponse(BaseModel):
    """Résultat complet du processus de détection et de caviardage."""

    txt_caviarde: str = Field(..., description="Texte intégral caviardé après masquage ou pseudonymisation")
    pii_detectees: list[PiiEntityResponse] = Field(..., description="Liste détaillée des entités PII détectées")
    detecteurs_utilises: list[str] = Field(..., description="Liste des détecteurs effectivement sollicités", examples=[["RegexDetector", "LlmDetector"]])
    mode_degrade: bool = Field(..., description="Indique si le système a basculé en mode dégradé (LLM indisponible, regex seules)", examples=[False])
    degraded_reason: str | None = Field(default=None, description="Motif de la bascule en mode dégradé, si applicable")
    doc_hash: str = Field(..., description="Empreinte SHA-256 du texte brut avant traitement pour le registre d'audit", examples=["a591a6d40bf420404a011733cfb7b190d62c65bf0bcda32b57b277d9ad9f146e"])


def _parse_population_size(raw_size: str | None) -> int | None:
    if not raw_size:
        return None
    if "< 50" in raw_size:
        return 30
    if "50 - 500" in raw_size:
        return 200
    return 10000


@router.post(
    "/sanitize",
    response_model=SanitizeResponse,
    tags=["Caviardage"],
    summary="Analyser et caviarder un document textuel",
    description=(
        "Traite et caviarde un document textuel conformément aux règles RGPD et de sécurité.\n\n"
        "1. **Sécurité (Couche 2)** : Interception préventive des motifs d'injection de prompt.\n"
        "2. **Détection parallèle** : Analyse concurrente via Regex haute fidélité et LLM souverain.\n"
        "3. **Résilience** : Bascule transparente en mode dégradé (Regex uniquement) si le LLM est indisponible.\n"
        "4. **Caviardage** : Application de la stratégie choisie (masquage par balises indexées ou pseudonymisation cohérente)."
    ),
    responses={
        200: {
            "description": "Document caviardé avec succès et rapport des entités PII détectées.",
        },
        400: {
            "description": "Alerte de sécurité : Tentative d'injection de prompt interceptée dans le document.",
        },
        422: {
            "description": "Erreur de validation du format de requête (champs obligatoires manquants ou invalides).",
        },
    },
)
async def sanitize_document(request: SanitizeRequest):
    """
    Traite et caviarde un document textuel conformément aux règles RGPD et de sécurité.
    1. Couche 2 : Contrôle anti-injection de prompt.
    2. Détection asynchrone concurrente (Regex + LLM).
    3. Caviardage selon la stratégie choisie (Masquage indexé ou Pseudonymisation).
    """
    t_start = time.perf_counter()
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
    suspected_rules = injection_prefilter.matched_rules(text) if request.injection_filter else []
    if suspected_rules:
        logger.warning(
            "Tentative de Prompt Injection interceptée : %s", sorted(suspected_rules)
        )
        try:
            audit_service.record(
                doc_hash=Document(text).sha256(),
                nom_fichier=request.filename,
                statut="Rejete (Prompt Injection)",
                nb_pii=0,
                types_pii="Aucun (interception couche 2)",
                detecteurs="InjectionPrefilter",
                strategie=request.redaction_strategy,
                methode_detection=request.detection_method,
                mode_degrade=False,
                latence_ms=int((time.perf_counter() - t_start) * 1000),
                id_utilisateur=request.user_id,
                email_utilisateur=request.user_email or "",
                organisation=request.user_organisation or "",
            )
        except Exception as exc:
            logger.debug("Échec journalisation audit injection : %s", exc)

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "ALERTE SECURITE - TENTATIVE D'INJECTION DETECTEE : "
                "Le document contient des motifs visant à détourner les instructions du système."
            ),
        )

    # 2. Détection parallèle avec gestion du mode dégradé
    outcome = await detection_service.detect_async(text, method=request.detection_method, user_id=request.user_id)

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

    latence = int((time.perf_counter() - t_start) * 1000)

    # 6. Enregistrement d'audit (métadonnées uniquement)
    try:
        types_summary = ", ".join(sorted({p.type for p in pii_responses}))
        audit_service.record(
            doc_hash=doc.sha256(),
            nom_fichier=request.filename,
            statut="Succes" if not outcome.degraded() else "Succes (Mode degrade)",
            nb_pii=len(pii_responses),
            types_pii=types_summary,
            detecteurs=", ".join(outcome.detectors_used),
            strategie=request.redaction_strategy,
            methode_detection=request.detection_method,
            mode_degrade=outcome.degraded(),
            latence_ms=latence,
            id_utilisateur=request.user_id,
            email_utilisateur=request.user_email or "",
            organisation=request.user_organisation or "",
        )
    except Exception as exc:
        logger.debug("Échec enregistrement audit_log : %s", exc)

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
        description="Identifiant numérique de l'utilisateur (optionnel, supplanté par le token de session si connecté)",
        examples=[1],
    )


class LlmConfigResponse(BaseModel):
    """État actuel de la configuration et de la disponibilité du service LLM."""

    provider: str = Field(default="Ollama (local)", description="Nom du fournisseur actif")
    base_url: str = Field(..., description="URL de base active de l'API LLM", examples=["http://localhost:11434/v1"])
    model: str = Field(..., description="Nom du modèle actuellement actif", examples=["qwen3.5:2b"])
    timeout: float = Field(..., description="Délai d'attente actif en secondes", examples=[30.0])
    is_available: bool = Field(..., description="Indique si le modèle est actuellement opérationnel et joignable", examples=[True])
    installed_models: list[str] = Field(default_factory=list, description="Liste des modèles installés et disponibles localement", examples=[["qwen3.5:2b", "gemma2:2b"]])
    is_custom: bool = Field(default=False, description="Indique si la configuration est spécifique à l'utilisateur connecté")
    has_api_key: bool = Field(default=False, description="Indique si une clé API est configurée")
    api_key_masked: str | None = Field(default=None, description="Représentation masquée de la clé API")


class LlmTestResponse(BaseModel):
    """Résultat du test de connectivité et de latence."""

    success: bool = Field(..., description="Statut de la connexion au LLM", examples=[True])
    model: str = Field(..., description="Modèle testé", examples=["qwen3.5:2b"])
    latency_ms: int = Field(..., description="Latence aller-retour mesurée en millisecondes", examples=[45])
    message: str = Field(..., description="Message d'information ou diagnostic d'erreur", examples=["Modèle 'qwen3.5:2b' opérationnel sur http://localhost:11434/v1."])


def _resolve_request_user_id(
    x_auth_token: str | None = None,
    explicit_user_id: int | None = None,
) -> int | None:
    """Résout l'identifiant utilisateur authentifié (priorité absolue au token de session)."""
    if x_auth_token:
        sess = UserService.get_session(x_auth_token)
        if sess:
            return sess.get("user_id")
    return explicit_user_id


@router.get(
    "/config/llm",
    response_model=LlmConfigResponse,
    tags=["Configuration LLM"],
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
    x_auth_token: str | None = Header(None, alias="X-Auth-Token"),
):
    """Récupère la configuration actuelle du modèle LLM et la liste des modèles installés."""
    if base_url:
        from src.service.llm.llm_client import LlmClient
        try:
            probe_client = LlmClient(base_url=base_url)
            models = probe_client.list_models()
            is_avail = probe_client.is_available()
            return LlmConfigResponse(
                provider="Ollama (local)" if "localhost" in probe_client.base_url or "127.0.0.1" in probe_client.base_url else "SSPCloud (vLLM)",
                base_url=probe_client.base_url,
                model=probe_client.model,
                timeout=probe_client.timeout,
                is_available=is_avail,
                installed_models=models,
            )
        except Exception as exc:
            logger.debug("Échec scan sonde LLM sur %s : %s", base_url, exc)

    target_user_id = _resolve_request_user_id(x_auth_token, user_id)
    config = detection_service.get_llm_config(user_id=target_user_id)
    return LlmConfigResponse(**config)


@router.post(
    "/config/llm",
    response_model=LlmConfigResponse,
    tags=["Configuration LLM"],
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
    x_auth_token: str | None = Header(None, alias="X-Auth-Token"),
):
    """Met à jour dynamiquement le modèle LLM et ses paramètres de connexion."""
    target_user_id = _resolve_request_user_id(x_auth_token, request.user_id)
    try:
        updated = detection_service.configure_llm(
            base_url=request.base_url,
            model=request.model,
            timeout=request.timeout,
            api_key=request.api_key,
            provider=request.provider,
            user_id=target_user_id,
        )
        return LlmConfigResponse(**updated)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.delete(
    "/config/llm",
    response_model=LlmConfigResponse,
    tags=["Configuration LLM"],
    summary="Réinitialiser la configuration LLM",
    description="Supprime la personnalisation LLM du compte actif pour rétablir la configuration par défaut du système.",
)
async def reset_llm_configuration(
    user_id: int | None = Query(None),
    x_auth_token: str | None = Header(None, alias="X-Auth-Token"),
):
    """Rétablit les paramètres LLM par défaut du système pour l'utilisateur."""
    target_user_id = _resolve_request_user_id(x_auth_token, user_id)
    if target_user_id is not None:
        reset_cfg = detection_service.reset_llm_config(target_user_id)
        return LlmConfigResponse(**reset_cfg)
    return LlmConfigResponse(**detection_service.get_llm_config())


@router.post(
    "/config/llm/test",
    response_model=LlmTestResponse,
    tags=["Configuration LLM"],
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
    x_auth_token: str | None = Header(None, alias="X-Auth-Token"),
):
    """Teste la connectivité réelle et mesure la latence avec le modèle actuellement configuré."""
    target_user_id = _resolve_request_user_id(x_auth_token, user_id)
    t0 = time.perf_counter()
    config = detection_service.get_llm_config(user_id=target_user_id)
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
