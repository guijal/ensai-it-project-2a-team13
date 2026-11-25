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
        logger.warning("Préfiltre d'injection explicitement désactivé par l'administrateur %s", user_email)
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
    doc = Document(content=text, context=RedactionContext(population_size=population_size), filename=filename)
    res_mask = redaction_service.redact(doc=doc, entities=regex_entities, strategy_name="masking")
    res_pseudo = redaction_service.redact(doc=doc, entities=regex_entities, strategy_name="pseudonymization")
    active_txt = (
        res_pseudo.text if redaction_strategy in {"pseudonym", "pseudonymization"} else res_mask.text
    )
    return active_txt, res_mask.text, res_pseudo.text, detectors_used
