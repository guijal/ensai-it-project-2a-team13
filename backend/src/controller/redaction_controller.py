import asyncio
import logging
import os
import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from src.business_object.document import Document, RedactionContext
from src.controller.dependencies import require_authenticated_user
from src.service.audit_service import AuditService
from src.service.detection_service import DetectionService
from src.service.llm.injection_prefilter import InjectionPrefilter
from src.service.ner_detector import NerDetector
from src.service.redaction_service import RedactionService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["Caviardage"])

# Singletons des services. Le modèle NER n'est chargé qu'à sa première utilisation.
detection_service = DetectionService(ner_detector=NerDetector())
redaction_service = RedactionService()
injection_prefilter = InjectionPrefilter()
audit_service = AuditService()


class SanitizeRequest(BaseModel):
    """Corps de la requête de caviardage de document."""

    text: str = Field(
        ...,
        min_length=1,
        max_length=100_000,
        description="Contenu textuel brut du document administratif à analyser et anonymiser (limité à 100 000 caractères max)",
        examples=["M. Jean Dupont, joignable au 06 12 34 56 78 ou jean.dupont@ensai.fr, réside à Paris."],
    )
    filename: str = Field(
        default="document.txt",
        max_length=255,
        description="Nom du fichier source pour la traçabilité (limité à 255 caractères)",
        examples=["rapport_annuel.txt"],
    )
    detection_method: Literal["hybrid", "ner", "regex", "llm"] = Field(
        default="hybrid",
        description=(
            "Méthode de détection souhaitée : 'hybrid' combine détection Regex, LLM souverain et "
            "NER local (si son modèle est installé), 'llm' combine Regex et LLM sans appeler le NER, 'ner' combine Regex et NER sans appeler le LLM, "
            "'regex' utilise uniquement les expressions régulières haute fidélité."
        ),
        examples=["hybrid"],
    )
    redaction_strategy: Literal["masking", "pseudonymization", "pseudonym"] = Field(
        default="masking",
        description=(
            "Stratégie de caviardage : 'masking' remplace par des balises indexées type [NOM_1], "
            "'pseudonymization' génère des faux profils réalistes et cohérents (ex: Michel Durand)."
        ),
        examples=["masking"],
    )
    injection_filter: bool = Field(
        default=True,
        description="Active le filtre de sécurité anti-injection de prompt (Couche 2)",
        examples=[True],
    )
    population_size: str | int | None = Field(
        default=None,
        description="Taille de la population de la commune pour le k-anonymat (entier ou description, GEN-7)",
        examples=["Moins de 10 000 habitants"],
    )
    user_id: int | None = Field(
        default=None,
        description="Identifiant de l'utilisateur effectuant l'action (pour l'audit)",
        examples=[1],
    )
    user_email: str | None = Field(
        default=None,
        description="Adresse e-mail de l'utilisateur (pour traçabilité dans l'audit)",
        examples=["agent.redaction@ensai.fr"],
    )
    user_organisation: str | None = Field(
        default=None,
        description="Organisation de rattachement de l'agent",
        examples=["ENSAI Admin"],
    )
    include_cleartext_pii: bool = Field(
        default=True,
        description="Si False, masque les valeurs originales des PII pour éviter l'exposition d'une table de dé-pseudonymisation",
        examples=[True],
    )


class PiiEntityResponse(BaseModel):
    """Entité personnelle détectée dans le document."""

    type: str = Field(..., description="Type de donnée personnelle détectée", examples=["EMAIL", "TELEPHONE", "NOM"])
    valeur: str = Field(..., description="Valeur textuelle brute trouvée dans le texte source", examples=["jean.dupont@ensai.fr"])
    masque: str = Field(..., description="Valeur de remplacement appliquée après caviardage (balise)", examples=["[EMAIL_1]"])
    pseudonyme: str = Field(default="", description="Pseudonyme crédible de remplacement", examples=["contact.anonymise@domaine-exemple.fr"])
    debut: int = Field(..., description="Indice de début (inclus) dans le texte brut", examples=[35])
    fin: int = Field(..., description="Indice de fin (exclus) dans le texte brut", examples=[56])
    detecteur: str = Field(..., description="Nom du moteur ayant identifié l'entité", examples=["RegexDetector", "LlmDetector", "NerDetector"])
    confiance: float = Field(..., description="Indice de confiance normalisé (0.0 à 1.0)", examples=[1.0])


class SanitizeResponse(BaseModel):
    """Résultat complet du processus d'analyse et de caviardage."""

    txt_caviarde: str = Field(..., description="Texte entièrement caviardé et anonymisé")
    txt_masque: str = Field(default="", description="Texte caviardé avec balises indexées ([NOM_1], [EMAIL_1])")
    txt_pseudonymise: str = Field(default="", description="Texte caviardé avec données synthétiques crédibles")
    pii_detectees: list[PiiEntityResponse] = Field(default_factory=list, description="Liste exhaustive des entités PII isolées")
    detecteurs_utilises: list[str] = Field(default_factory=list, description="Moteurs d'analyse mobilisés", examples=[["RegexDetector", "LlmDetector"]])
    mode_degrade: bool = Field(default=False, description="Indique si le système a basculé en mode dégradé (détecteur requis indisponible : LLM en mode hybride, NER en mode ner)")
    degraded_reason: str | None = Field(default=None, description="Diagnostic technique motivant la bascule en mode dégradé")
    doc_hash: str = Field(..., description="Empreinte cryptographique SHA-256 du document d'origine")


def _parse_population_size(raw_size: str | int | None) -> int | None:
    """Convertit la sélection IHM ou API de taille de population en entier pour le k-anonymat (GEN-7)."""
    if raw_size is None:
        return None
    if isinstance(raw_size, int):
        return raw_size
    s = str(raw_size).strip().lower()
    if not s:
        return None
    if s.isdigit():
        return int(s)
    if "moins" in s or "<" in s or "less" in s or "small" in s:
        return 5000
    if "plus" in s or ">" in s or "more" in s or "large" in s:
        return 15000
    return None


@router.post(
    "/sanitize",
    response_model=SanitizeResponse,
    summary="Caviarder un document administratif",
    description=(
        "Point d'entrée principal orchestrant le pipeline d'anonymisation de bout en bout :\n\n"
        "1. **Sécurité (Couche 2)** : Interception préventive des motifs d'injection de prompt.\n"
        "2. **Détection parallèle** : Analyse concurrente via Regex haute fidélité, LLM souverain et NER local.\n"
        "3. **Résilience** : Bascule transparente en mode dégradé (Regex, et NER s'il est installé) si le LLM est indisponible.\n"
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
async def sanitize_document(request: SanitizeRequest, current_user=Depends(require_authenticated_user)):
    """
    Traite et caviarde un document textuel conformément aux règles RGPD et de sécurité.
    1. Couche 2 : Contrôle anti-injection de prompt.
    2. Détection asynchrone concurrente (Regex + LLM + NER).
    3. Caviardage selon la stratégie choisie (Masquage indexé ou Pseudonymisation).
    """
    t_start = time.perf_counter()
    # Never trust identity or organization fields supplied in the request body.
    request.user_id = current_user.id_utilisateur
    request.user_email = current_user.email
    request.user_organisation = current_user.organisation
    text = request.text
    if not text.strip():
        return SanitizeResponse(
            txt_caviarde="",
            txt_masque="",
            txt_pseudonymise="",
            pii_detectees=[],
            detecteurs_utilises=[],
            mode_degrade=False,
            doc_hash=Document("").sha256(),
        )

    # 1. Vérification sécurité Couche 2 : Interception des motifs d'injection
    # INJ-2: Le client standard ne peut pas désactiver le préfiltre d'injection côté serveur
    enforce_filter = request.injection_filter
    if not request.injection_filter and current_user.role != "administrateur":
        enforce_filter = True
    elif not request.injection_filter and current_user.role == "administrateur":
        logger.warning("Préfiltre d'injection explicitement désactivé par l'administrateur %s", current_user.email)

    suspected_rules = injection_prefilter.matched_rules(text) if enforce_filter else []
    if suspected_rules:
        if request.detection_method == "regex":
            logger.info(
                "Motifs d'injection détectés mais neutralisés sans blocage (mode regex déterministe sans LLM) : %s",
                sorted(suspected_rules),
            )
        else:
            logger.warning(
                "Tentative de Prompt Injection interceptée pour méthode %s : %s",
                request.detection_method,
                sorted(suspected_rules),
            )
            try:
                await asyncio.to_thread(
                    audit_service.record,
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
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Impossible d'enregistrer l'événement d'audit ; la requête n'a pas été traitée.",
                ) from exc

            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "ALERTE SECURITE - ANALYSE LLM BLOQUEE (INJECTION DETECTEE) : "
                    "Le document contient des motifs incompatibles avec l'analyse par un modèle de langage. "
                    "En cas de document légitime (faux positif), vous pouvez basculer en mode de détection 'Regex' pour "
                    "caviarder les données sensibles sans solliciter le modèle."
                ),
            )

    # 2. Détection parallèle avec délai global et gestion du mode dégradé (GEN-3)
    user_cfg = detection_service.dao.get_by_user_id(request.user_id) if request.user_id else None
    configured_llm_timeout = float(user_cfg.timeout) if user_cfg and user_cfg.timeout else float(os.getenv("LLM_TIMEOUT", "120.0"))
    env_doc_timeout = os.getenv("DOCUMENT_PROCESSING_TIMEOUT")
    if env_doc_timeout is not None:
        doc_timeout = float(env_doc_timeout)
    else:
        doc_timeout = max(configured_llm_timeout + 15.0, 60.0)
    try:
        outcome = await asyncio.wait_for(
            detection_service.detect_async(text, method=request.detection_method, user_id=request.user_id),
            timeout=doc_timeout,
        )
    except TimeoutError:
        logger.warning(
            "Délai global dépassé (%.1fs) pour le document %s, bascule en mode dégradé (GEN-3).",
            doc_timeout,
            request.filename,
        )
        regex_entities = await asyncio.to_thread(detection_service.regex_detector.detect, text)
        from src.service.detection_service import DetectionOutcome
        outcome = DetectionOutcome(
            entities=regex_entities,
            detectors_used=[detection_service.regex_detector.name],
            is_degraded=True,
            degraded_reason=f"Le traitement complet du document a dépassé le délai global imparti de {doc_timeout}s.",
        )

    # 3. Préparation du document et contexte
    pop_size = _parse_population_size(request.population_size)
    context = RedactionContext(population_size=pop_size)
    doc = Document(content=text, context=context, filename=request.filename)

    # 4. Caviardage simultané des deux représentations (Balises et Pseudonymes) en mémoire locale (< 0.1 ms)
    result_masking = redaction_service.redact(
        doc=doc,
        entities=outcome.entities,
        strategy_name="masking",
    )
    result_pseudo = redaction_service.redact(
        doc=doc,
        entities=outcome.entities,
        strategy_name="pseudonymization",
    )
    active_result = result_pseudo if request.redaction_strategy in {"pseudonym", "pseudonymization"} else result_masking

    # 5. Formatage de la réponse conforme à l'interface Streamlit
    pii_responses: list[PiiEntityResponse] = []
    for entity in outcome.entities:
        original_val = entity.get_text(text)
        mask_val = result_masking.mapping.get(original_val, "[MASQUE]")
        pseudo_val = result_pseudo.mapping.get(original_val, mask_val)
        displayed_val = original_val if request.include_cleartext_pii else (original_val[:1] + "***" if len(original_val) > 1 else "***")
        pii_responses.append(
            PiiEntityResponse(
                type=entity.pii_type.value,
                valeur=displayed_val,
                masque=mask_val,
                pseudonyme=pseudo_val,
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
        await asyncio.to_thread(
            audit_service.record,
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
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Le caviardage a échoué à être journalisé ; le résultat n'est pas confirmé.",
        ) from exc

    return SanitizeResponse(
        txt_caviarde=active_result.text,
        txt_masque=result_masking.text,
        txt_pseudonymise=result_pseudo.text,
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
        description="Identifiant numérique de l'utilisateur cible (réservé aux administrateurs)",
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
    current_user=Depends(require_authenticated_user),
):
    """Récupère la configuration actuelle du modèle LLM et la liste des modèles installés."""
    if base_url:
        from src.service.llm.llm_client import LlmClient
        from src.service.llm.url_validator import validate_llm_url
        is_admin = (current_user.role == "administrateur")
        try:
            validate_llm_url(base_url, is_admin=is_admin)
        except ValueError as val_err:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(val_err)) from val_err
        try:
            probe_client = LlmClient(base_url=base_url)
            models = await asyncio.to_thread(probe_client.list_models)
            is_avail = await asyncio.to_thread(probe_client.is_available)
            return LlmConfigResponse(
                provider="Ollama (local)" if "localhost" in probe_client.base_url or "127.0.0.1" in probe_client.base_url else "SSPCloud (vLLM)",
                base_url=probe_client.base_url,
                model=probe_client.model,
                timeout=probe_client.timeout,
                is_available=is_avail,
                installed_models=models,
            )
        except Exception as exc:
            logger.debug("Impossible de sonder l'URL LLM demandée (%s) : %s", base_url, exc)

    target_user_id = user_id if (current_user.role == "administrateur" and user_id is not None) else current_user.id_utilisateur
    is_owner = (target_user_id == current_user.id_utilisateur)
    config = await asyncio.to_thread(detection_service.get_llm_config, user_id=target_user_id)
    # ER2-5 : Un administrateur visualisant la configuration d'un tiers ne voit aucun extrait de clé
    if not is_owner and config.get("has_api_key"):
        config["api_key_masked"] = "********"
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
    current_user=Depends(require_authenticated_user),
):
    """Met à jour dynamiquement le modèle LLM et ses paramètres de connexion."""
    target_user_id = request.user_id if (current_user.role == "administrateur" and request.user_id is not None) else current_user.id_utilisateur
    is_admin = (current_user.role == "administrateur")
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
    current_user=Depends(require_authenticated_user),
):
    """Rétablit les paramètres LLM par défaut du système pour l'utilisateur."""
    target_user_id = user_id if (current_user.role == "administrateur" and user_id is not None) else current_user.id_utilisateur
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
    current_user=Depends(require_authenticated_user),
):
    """Teste la connectivité réelle et mesure la latence avec le modèle actuellement configuré."""
    target_user_id = user_id if (current_user.role == "administrateur" and user_id is not None) else current_user.id_utilisateur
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
