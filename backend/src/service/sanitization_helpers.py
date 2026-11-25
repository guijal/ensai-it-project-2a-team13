"""Shared orchestration helpers for document sanitization (standard and streaming)."""

import asyncio
import logging
import os

from src.business_object.document import Document, RedactionContext

logger = logging.getLogger(__name__)


def resolve_injection_enforcement(injection_filter: bool, user_role: str, user_email: str) -> bool:
    """Enforce prompt injection prefiltering for non-admin users (INJ-2)."""
    if not injection_filter and user_role != "administrateur":
        return True
    if not injection_filter and user_role == "administrateur":
        logger.warning(
            "Préfiltre d'injection explicitement désactivé par l'administrateur %s", user_email
        )
    return injection_filter


def resolve_document_timeout(dao, user_id: int | None) -> float:
    """Compute the global document processing timeout in seconds."""
    user_cfg = dao.get_by_user_id(user_id) if user_id else None
    configured_llm_timeout = (
        float(user_cfg.timeout)
        if user_cfg and user_cfg.timeout
        else float(os.getenv("LLM_TIMEOUT", "120.0"))
    )
    env_doc_timeout = os.getenv("DOCUMENT_PROCESSING_TIMEOUT")
    if env_doc_timeout is not None:
        return float(env_doc_timeout)
    return max(configured_llm_timeout + 15.0, 60.0)


async def run_regex_fallback_redaction(
    detection_service,
    redaction_service,
    text: str,
    filename: str,
    population_size: int | None,
    redaction_strategy: str,
) -> tuple[str, str, str, list[str]]:
    """Run degraded regex-only detection and redaction when LLM direct mode fails."""
    regex_entities = await asyncio.to_thread(detection_service.regex_detector.detect, text)
    detectors_used = [detection_service.regex_detector.name]
    doc = Document(
        content=text, context=RedactionContext(population_size=population_size), filename=filename
    )
    res_mask = redaction_service.redact(doc=doc, entities=regex_entities, strategy_name="masking")
    res_pseudo = redaction_service.redact(
        doc=doc, entities=regex_entities, strategy_name="pseudonymization"
    )
    active_txt = (
        res_pseudo.text
        if redaction_strategy in {"pseudonym", "pseudonymization"}
        else res_mask.text
    )
    return active_txt, res_mask.text, res_pseudo.text, detectors_used


def detect_prompt_injection_rules(
    injection_prefilter,
    text: str,
    injection_filter: bool,
    user_role: str,
    user_email: str,
    detection_method: str,
    stream: bool = False,
) -> list[str]:
    """Run Layer-2 prompt injection prefiltering when enforced for the caller."""
    enforce_filter = resolve_injection_enforcement(injection_filter, user_role, user_email)
    suspected_rules = injection_prefilter.matched_rules(text) if enforce_filter else []
    if suspected_rules:
        mode = " (stream)" if stream else ""
        logger.warning(
            "Tentative de Prompt Injection détectée par le préfiltre%s pour méthode %s : %s",
            mode,
            detection_method,
            sorted(suspected_rules),
        )
    return suspected_rules


async def build_regex_fallback_outcome(detection_service, text: str, reason: str, outcome_cls):
    """Build a degraded DetectionOutcome backed by the regex detector."""
    regex_entities = await asyncio.to_thread(detection_service.regex_detector.detect, text)
    return outcome_cls(
        entities=regex_entities,
        detectors_used=[detection_service.regex_detector.name],
        is_degraded=True,
        degraded_reason=reason,
    )


def apply_redactions_and_format(
    redaction_service,
    text: str,
    filename: str,
    population_size: int | None,
    redaction_strategy: str,
    include_cleartext_pii: bool,
    entities: list,
    entity_model_cls,
) -> tuple[Document, str, str, str, list]:
    """Apply masking and pseudonymization simultaneously and format PII response items."""
    doc = Document(
        content=text,
        context=RedactionContext(population_size=population_size),
        filename=filename,
    )
    result_masking = redaction_service.redact(doc=doc, entities=entities, strategy_name="masking")
    result_pseudo = redaction_service.redact(
        doc=doc, entities=entities, strategy_name="pseudonymization"
    )
    active_result = (
        result_pseudo if redaction_strategy in {"pseudonym", "pseudonymization"} else result_masking
    )

    pii_responses = []
    for entity in entities:
        original_val = entity.get_text(text)
        mask_val = result_masking.mapping.get(original_val, "[MASQUE]")
        pseudo_val = result_pseudo.mapping.get(original_val, mask_val)
        displayed_val = (
            original_val
            if include_cleartext_pii
            else (original_val[:1] + "***" if len(original_val) > 1 else "***")
        )
        pii_responses.append(
            entity_model_cls(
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
    return doc, active_result.text, result_masking.text, result_pseudo.text, pii_responses


async def record_sanitization_audit(
    audit_service,
    *,
    doc_hash: str,
    filename: str,
    is_degraded: bool,
    suspected_rules: list[str],
    nb_pii: int,
    types_pii: str,
    detectors_used: list[str],
    redaction_strategy: str,
    detection_method: str,
    latence_ms: int,
    user_id: int | None,
    user_email: str | None,
    user_organisation: str | None,
    judge_verdict: dict | None,
) -> None:
    """Persist metadata-only sanitization audit log in a worker thread."""
    verdict_str = judge_verdict.get("statut") if judge_verdict else None
    statut_base = "Succes (Mode degrade)" if is_degraded else "Succes"
    statut_final = f"{statut_base} (Alerte injection)" if suspected_rules else statut_base

    await asyncio.to_thread(
        audit_service.record,
        doc_hash=doc_hash,
        nom_fichier=filename,
        statut=statut_final,
        nb_pii=nb_pii,
        types_pii=types_pii,
        detecteurs=", ".join(detectors_used),
        strategie=redaction_strategy,
        methode_detection=detection_method,
        mode_degrade=is_degraded,
        latence_ms=latence_ms,
        id_utilisateur=user_id,
        email_utilisateur=user_email or "",
        organisation=user_organisation or "",
        verdict_juge=verdict_str,
    )


async def execute_llm_direct_redaction(
    detection_service,
    redaction_service,
    direct_redactor,
    *,
    text: str,
    filename: str,
    population_size: int | None,
    redaction_strategy: str,
    doc_timeout: float,
) -> tuple[str, str, str, list[str], bool, str | None]:
    """Run direct single-pass LLM redaction with availability check, timeout, and regex fallback."""
    is_avail = await asyncio.to_thread(direct_redactor.is_available)
    if not is_avail:
        logger.warning("LLM direct indisponible, bascule automatique en mode dégradé (Regex).")
        reason = (
            "Le service LLM est indisponible ou le modèle n'est pas encore téléchargé dans Ollama."
        )
        (
            active_txt,
            txt_masque,
            txt_pseudonymise,
            detectors_used,
        ) = await run_regex_fallback_redaction(
            detection_service,
            redaction_service,
            text,
            filename,
            population_size,
            redaction_strategy,
        )
        return active_txt, txt_masque, txt_pseudonymise, detectors_used, True, reason

    try:
        active_txt = await asyncio.wait_for(
            asyncio.to_thread(direct_redactor.redact, text, strategy=redaction_strategy),
            timeout=doc_timeout,
        )
        return active_txt, active_txt, active_txt, [direct_redactor.name], False, None
    except (TimeoutError, Exception) as exc:
        logger.warning("Échec de l'appel LLM direct (%s). Bascule en mode dégradé (Regex).", exc)
        reason = f"Délai dépassé ou erreur d'inférence directe LLM : {exc}"
        (
            active_txt,
            txt_masque,
            txt_pseudonymise,
            detectors_used,
        ) = await run_regex_fallback_redaction(
            detection_service,
            redaction_service,
            text,
            filename,
            population_size,
            redaction_strategy,
        )
        return active_txt, txt_masque, txt_pseudonymise, detectors_used, True, reason


async def evaluate_llm_judge_safe(judge, text: str) -> dict | None:
    """Run the LLM injection judge in a worker thread, returning None on error."""
    try:
        return await asyncio.to_thread(judge.evaluate, text)
    except Exception:
        return None


def build_sanitize_response(
    response_cls,
    *,
    txt_caviarde: str,
    txt_masque: str,
    txt_pseudonymise: str,
    pii_detectees: list,
    detecteurs_utilises: list[str],
    mode_degrade: bool,
    degraded_reason: str | None,
    doc_hash: str,
    verdict_juge: dict | None,
    suspected_rules: list[str],
):
    """Construct a SanitizeResponse instance from sanitization outputs."""
    return response_cls(
        txt_caviarde=txt_caviarde,
        txt_masque=txt_masque,
        txt_pseudonymise=txt_pseudonymise,
        pii_detectees=pii_detectees,
        detecteurs_utilises=detecteurs_utilises,
        mode_degrade=mode_degrade,
        degraded_reason=degraded_reason,
        doc_hash=doc_hash,
        verdict_juge=verdict_juge,
        alerte_injection=bool(suspected_rules),
        regles_injection=sorted(suspected_rules),
    )
