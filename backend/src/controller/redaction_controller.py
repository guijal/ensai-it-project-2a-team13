import asyncio
import logging
import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from src.business_object.document import Document
from src.controller.dependencies import require_authenticated_user
from src.service.audit_service import AuditService
from src.service.detection_service import DetectionOutcome, DetectionService
from src.service.llm.injection_prefilter import InjectionPrefilter
from src.service.llm.llm_direct_redactor import LlmDirectRedactor
from src.service.llm.llm_judge import LlmJudge
from src.service.ner_detector import NerDetector
from src.service.redaction_service import RedactionService
from src.service.sanitization_helpers import (
    apply_redactions_and_format,
    build_regex_fallback_outcome,
    build_sanitize_response,
    detect_prompt_injection_rules,
    evaluate_llm_judge_safe,
    execute_llm_direct_redaction,
    record_sanitization_audit,
    resolve_document_timeout,
)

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
        examples=[
            "M. Jean Dupont, joignable au 06 12 34 56 78 ou jean.dupont@ensai.fr, réside à Paris."
        ],
    )
    filename: str = Field(
        default="document.txt",
        max_length=255,
        description="Nom du fichier source pour la traçabilité (limité à 255 caractères)",
        examples=["rapport_annuel.txt"],
    )
    detection_method: Literal["hybrid", "ner", "regex", "llm", "llm_direct"] = Field(
        default="hybrid",
        description=(
            "Méthode de détection souhaitée : 'hybrid' combine détection Regex, LLM souverain et "
            "NER local (si son modèle est installé), 'llm' combine Regex et LLM sans appeler le NER, 'ner' combine Regex et NER sans appeler le LLM, "
            "'regex' utilise uniquement les expressions régulières haute fidélité, "
            "'llm_direct' caviarde directement le document en une seule passe via le LLM sans extraction intermédiaire de PII (FO2)."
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
    enable_llm_judge: bool = Field(
        default=True,
        description="Active l'arbitrage de sécurité par un Juge LLM en tâche de fond (FO3)",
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

    type: str = Field(
        ...,
        description="Type de donnée personnelle détectée",
        examples=["EMAIL", "TELEPHONE", "NOM"],
    )
    valeur: str = Field(
        ...,
        description="Valeur textuelle brute trouvée dans le texte source",
        examples=["jean.dupont@ensai.fr"],
    )
    masque: str = Field(
        ...,
        description="Valeur de remplacement appliquée après caviardage (balise)",
        examples=["[EMAIL_1]"],
    )
    pseudonyme: str = Field(
        default="",
        description="Pseudonyme crédible de remplacement",
        examples=["contact.anonymise@domaine-exemple.fr"],
    )
    debut: int = Field(
        ..., description="Indice de début (inclus) dans le texte brut", examples=[35]
    )
    fin: int = Field(..., description="Indice de fin (exclus) dans le texte brut", examples=[56])
    detecteur: str = Field(
        ...,
        description="Nom du moteur ayant identifié l'entité",
        examples=["RegexDetector", "LlmDetector", "NerDetector"],
    )
    confiance: float = Field(
        ..., description="Indice de confiance normalisé (0.0 à 1.0)", examples=[1.0]
    )


class SanitizeResponse(BaseModel):
    """Résultat complet du processus d'analyse et de caviardage."""

    txt_caviarde: str = Field(..., description="Texte entièrement caviardé et anonymisé")
    txt_masque: str = Field(
        default="", description="Texte caviardé avec balises indexées ([NOM_1], [EMAIL_1])"
    )
    txt_pseudonymise: str = Field(
        default="", description="Texte caviardé avec données synthétiques crédibles"
    )
    pii_detectees: list[PiiEntityResponse] = Field(
        default_factory=list, description="Liste exhaustive des entités PII isolées"
    )
    detecteurs_utilises: list[str] = Field(
        default_factory=list,
        description="Moteurs d'analyse mobilisés",
        examples=[["RegexDetector", "LlmDetector"]],
    )
    mode_degrade: bool = Field(
        default=False,
        description="Indique si le système a basculé en mode dégradé (détecteur requis indisponible : LLM en mode hybride, NER en mode ner)",
    )
    degraded_reason: str | None = Field(
        default=None, description="Diagnostic technique motivant la bascule en mode dégradé"
    )
    doc_hash: str = Field(
        ..., description="Empreinte cryptographique SHA-256 du document d'origine"
    )
    verdict_juge: dict | None = Field(
        default=None, description="Verdict d'analyse du Juge LLM de sécurité (FO3)"
    )
    alerte_injection: bool = Field(
        default=False,
        description="Indique si des motifs d'injection ont été détectés et neutralisés par le préfiltre (Couche 2)",
    )
    regles_injection: list[str] = Field(
        default_factory=list, description="Liste des motifs d'injection détectés par le préfiltre"
    )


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


async def _record_audit_or_503(
    *,
    doc_hash: str,
    request: SanitizeRequest,
    is_degraded: bool,
    suspected_rules: list[str],
    nb_pii: int,
    types_pii: str,
    detectors_used: list[str],
    latence_ms: int,
    judge_verdict: dict | None,
) -> None:
    """Persist audit metadata and fail closed (503) if the audit trail cannot be written."""
    try:
        await record_sanitization_audit(
            audit_service,
            doc_hash=doc_hash,
            filename=request.filename,
            is_degraded=is_degraded,
            suspected_rules=suspected_rules,
            nb_pii=nb_pii,
            types_pii=types_pii,
            detectors_used=detectors_used,
            redaction_strategy=request.redaction_strategy,
            detection_method=request.detection_method,
            latence_ms=latence_ms,
            user_id=request.user_id,
            user_email=request.user_email,
            user_organisation=request.user_organisation,
            judge_verdict=judge_verdict,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Le caviardage a échoué à être journalisé ; le résultat n'est pas confirmé.",
        ) from exc


async def _handle_llm_direct_sync(
    request: SanitizeRequest,
    text: str,
    suspected_rules: list[str],
    doc_timeout: float,
    t_start: float,
) -> SanitizeResponse:
    """Execute single-pass direct LLM redaction (FO2) and record its audit entry."""
    client = detection_service.resolve_llm_client(request.user_id)
    direct_redactor = LlmDirectRedactor(client=client)
    (
        active_txt,
        txt_masque,
        txt_pseudonymise,
        detectors_used,
        is_degraded,
        degraded_reason,
    ) = await execute_llm_direct_redaction(
        detection_service,
        redaction_service,
        direct_redactor,
        text=text,
        filename=request.filename,
        population_size=_parse_population_size(request.population_size),
        redaction_strategy=request.redaction_strategy,
        doc_timeout=doc_timeout,
    )

    judge_verdict = (
        await evaluate_llm_judge_safe(LlmJudge(client=client), text)
        if (not is_degraded and request.enable_llm_judge)
        else None
    )

    latence = int((time.perf_counter() - t_start) * 1000)
    doc_hash = Document(text).sha256()

    await _record_audit_or_503(
        doc_hash=doc_hash,
        request=request,
        is_degraded=is_degraded,
        suspected_rules=suspected_rules,
        nb_pii=0,
        types_pii=(
            "Aucun (Caviardage direct sans PII)" if not is_degraded else "Partiel (Mode degrade)"
        ),
        detectors_used=detectors_used,
        latence_ms=latence,
        judge_verdict=judge_verdict,
    )

    return build_sanitize_response(
        SanitizeResponse,
        txt_caviarde=active_txt,
        txt_masque=txt_masque,
        txt_pseudonymise=txt_pseudonymise,
        pii_detectees=[],
        detecteurs_utilises=detectors_used,
        mode_degrade=is_degraded,
        degraded_reason=degraded_reason,
        doc_hash=doc_hash,
        verdict_juge=judge_verdict,
        suspected_rules=suspected_rules,
    )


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
async def sanitize_document(
    request: SanitizeRequest, current_user=Depends(require_authenticated_user)
):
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
    suspected_rules = detect_prompt_injection_rules(
        injection_prefilter,
        text,
        request.injection_filter,
        current_user.role,
        current_user.email,
        request.detection_method,
    )

    # 2. Détection parallèle avec délai global et gestion du mode dégradé (GEN-3)
    doc_timeout = resolve_document_timeout(detection_service.dao, request.user_id)

    if request.detection_method == "llm_direct":
        return await _handle_llm_direct_sync(request, text, suspected_rules, doc_timeout, t_start)

    try:
        outcome = await asyncio.wait_for(
            detection_service.detect_async(
                text,
                method=request.detection_method,
                user_id=request.user_id,
                enable_judge=request.enable_llm_judge,
            ),
            timeout=doc_timeout,
        )
    except TimeoutError:
        logger.warning(
            "Délai global dépassé (%.1fs) pour le document %s, bascule en mode dégradé (GEN-3).",
            doc_timeout,
            request.filename,
        )
        outcome = await build_regex_fallback_outcome(
            detection_service,
            text,
            f"Le traitement complet du document a dépassé le délai global imparti de {doc_timeout}s.",
            DetectionOutcome,
        )

    # 3 & 4. Caviardage simultané des deux représentations (Balises et Pseudonymes)
    doc, txt_caviarde, txt_masque, txt_pseudonymise, pii_responses = apply_redactions_and_format(
        redaction_service=redaction_service,
        text=text,
        filename=request.filename,
        population_size=_parse_population_size(request.population_size),
        redaction_strategy=request.redaction_strategy,
        include_cleartext_pii=request.include_cleartext_pii,
        entities=outcome.entities,
        entity_model_cls=PiiEntityResponse,
    )

    latence = int((time.perf_counter() - t_start) * 1000)

    # 5. Enregistrement d'audit (métadonnées uniquement)
    types_summary = ", ".join(sorted({p.type for p in pii_responses}))
    await _record_audit_or_503(
        doc_hash=doc.sha256(),
        request=request,
        is_degraded=outcome.degraded(),
        suspected_rules=suspected_rules,
        nb_pii=len(pii_responses),
        types_pii=types_summary,
        detectors_used=outcome.detectors_used,
        latence_ms=latence,
        judge_verdict=outcome.judge_verdict,
    )

    return build_sanitize_response(
        SanitizeResponse,
        txt_caviarde=txt_caviarde,
        txt_masque=txt_masque,
        txt_pseudonymise=txt_pseudonymise,
        pii_detectees=pii_responses,
        detecteurs_utilises=outcome.detectors_used,
        mode_degrade=outcome.degraded(),
        degraded_reason=outcome.degraded_reason,
        doc_hash=doc.sha256(),
        verdict_juge=outcome.judge_verdict,
        suspected_rules=suspected_rules,
    )
