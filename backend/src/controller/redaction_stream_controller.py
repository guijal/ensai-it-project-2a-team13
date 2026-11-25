"""Streaming NDJSON redaction controller for long-running document sanitization."""

import asyncio
import json
import logging
import time

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from src.business_object.document import Document
from src.controller import redaction_controller
from src.controller.dependencies import require_authenticated_user
from src.service.detection_service import DetectionOutcome
from src.service.llm.llm_direct_redactor import LlmDirectRedactor
from src.service.llm.llm_judge import LlmJudge
from src.service.sanitization_helpers import (
    apply_redactions_and_format,
    build_regex_fallback_outcome,
    build_sanitize_response,
    detect_prompt_injection_rules,
    execute_llm_direct_redaction,
    record_sanitization_audit,
    resolve_document_timeout,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["Caviardage"])


def _ndjson(payload: dict) -> str:
    """Serialize a stream event dictionary as a single NDJSON line."""
    return json.dumps(payload) + "\n"


def _safe_judge_result(task: asyncio.Task) -> dict:
    """Extract the LLM judge verdict from a completed task, falling back to an error dict."""
    try:
        return task.result()
    except Exception as exc:
        return {
            "est_suspect": False,
            "confiance": 0.0,
            "motif": str(exc),
            "statut": "Erreur",
        }


async def _record_stream_audit_safe(
    *,
    doc_hash: str,
    request: redaction_controller.SanitizeRequest,
    is_degraded: bool,
    suspected_rules: list[str],
    nb_pii: int,
    types_pii: str,
    detectors_used: list[str],
    latence_ms: int,
    judge_verdict: dict | None,
) -> None:
    """Persist audit metadata for a streamed redaction without breaking the active stream on error."""
    try:
        await record_sanitization_audit(
            redaction_controller.audit_service,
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
        logger.error("Erreur enregistrement audit stream: %s", exc)


async def _stream_llm_direct_branch(
    request: redaction_controller.SanitizeRequest,
    text: str,
    suspected_rules: list[str],
    doc_timeout: float,
    t_start: float,
):
    """Stream NDJSON events for single-pass direct LLM redaction (FO2) with optional parallel judge."""
    detection_service = redaction_controller.detection_service
    redaction_service = redaction_controller.redaction_service
    client = detection_service.resolve_llm_client(request.user_id)
    direct_redactor = LlmDirectRedactor(client=client)

    direct_task = asyncio.create_task(
        execute_llm_direct_redaction(
            detection_service,
            redaction_service,
            direct_redactor,
            text=text,
            filename=request.filename,
            population_size=redaction_controller._parse_population_size(request.population_size),
            redaction_strategy=request.redaction_strategy,
            doc_timeout=doc_timeout,
        )
    )
    judge_task = (
        asyncio.create_task(asyncio.to_thread(LlmJudge(client=client).evaluate, text))
        if request.enable_llm_judge
        else None
    )

    pending: set[asyncio.Task] = {direct_task}
    if judge_task:
        pending.add(judge_task)
    else:
        yield _ndjson({"event": "step_judge", "status": "desactive"})

    judge_verdict = None
    direct_result = None

    # Await tasks as they finish so the UI receives judge or detection progress immediately.
    try:
        while pending:
            done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                if task is judge_task:
                    judge_verdict = _safe_judge_result(task)
                    yield _ndjson({"event": "step_judge", "verdict": judge_verdict})
                elif task is direct_task:
                    direct_result = task.result()
                    dur_d = time.perf_counter() - t_start
                    _, _, _, detectors_used, is_degraded, degraded_reason = direct_result
                    yield _ndjson(
                        {
                            "event": "step_detection",
                            "nb_pii": 0,
                            "detectors": detectors_used,
                            "is_degraded": is_degraded,
                            "degraded_reason": degraded_reason,
                            "duration_s": round(dur_d, 2),
                        }
                    )
    finally:
        for task in pending:
            if not task.done():
                task.cancel()

    active_txt, txt_masque, txt_pseudonymise, detectors_used, is_degraded, degraded_reason = (
        direct_result
    )
    yield _ndjson({"event": "step_validation", "status": "completed"})

    latence = int((time.perf_counter() - t_start) * 1000)
    doc_hash = Document(text).sha256()

    await _record_stream_audit_safe(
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

    resp = build_sanitize_response(
        redaction_controller.SanitizeResponse,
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
    yield _ndjson({"event": "complete", "data": resp.model_dump()})


async def _stream_standard_branch(
    request: redaction_controller.SanitizeRequest,
    text: str,
    suspected_rules: list[str],
    uses_llm: bool,
    doc_timeout: float,
    t_start: float,
):
    """Stream NDJSON events for standard detection methods (hybrid, llm, ner, regex)."""
    detection_service = redaction_controller.detection_service

    async def _run_detect():
        """Run standard async PII detection within the global document timeout."""
        return await asyncio.wait_for(
            detection_service.detect_async(
                text,
                method=request.detection_method,
                user_id=request.user_id,
                enable_judge=False,
            ),
            timeout=doc_timeout,
        )

    async def _run_judge_std():
        """Run the LLM security judge for standard detection methods."""
        client = detection_service.resolve_llm_client(request.user_id)
        return await asyncio.to_thread(LlmJudge(client=client).evaluate, text)

    detect_task = asyncio.create_task(_run_detect())
    run_judge = uses_llm and request.enable_llm_judge
    judge_task = asyncio.create_task(_run_judge_std()) if run_judge else None

    pending: set[asyncio.Task] = {detect_task}
    if judge_task:
        pending.add(judge_task)
    else:
        status_j = "non_sollicite" if not uses_llm else "desactive"
        yield _ndjson({"event": "step_judge", "status": status_j})

    outcome = None
    judge_verdict = None

    # Stream each step as soon as its coroutine completes; fall back to Regex on timeout/error.
    try:
        while pending:
            done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                if task is judge_task:
                    judge_verdict = _safe_judge_result(task)
                    yield _ndjson({"event": "step_judge", "verdict": judge_verdict})
                elif task is detect_task:
                    dur_det = time.perf_counter() - t_start
                    try:
                        outcome = task.result()
                    except TimeoutError:
                        outcome = await build_regex_fallback_outcome(
                            detection_service,
                            text,
                            f"Le traitement complet du document a dépassé le délai global imparti de {doc_timeout}s.",
                            DetectionOutcome,
                        )
                    except Exception as exc:
                        outcome = await build_regex_fallback_outcome(
                            detection_service,
                            text,
                            f"Erreur d'inférence ({exc}), repli sur Regex.",
                            DetectionOutcome,
                        )
                    yield _ndjson(
                        {
                            "event": "step_detection",
                            "nb_pii": len(outcome.entities),
                            "detectors": outcome.detectors_used,
                            "is_degraded": outcome.is_degraded,
                            "degraded_reason": outcome.degraded_reason,
                            "duration_s": round(dur_det, 2),
                        }
                    )
    finally:
        for task in pending:
            if not task.done():
                task.cancel()

    outcome.judge_verdict = judge_verdict
    yield _ndjson({"event": "step_validation", "status": "completed"})

    doc, txt_caviarde, txt_masque, txt_pseudonymise, pii_responses = apply_redactions_and_format(
        redaction_service=redaction_controller.redaction_service,
        text=text,
        filename=request.filename,
        population_size=redaction_controller._parse_population_size(request.population_size),
        redaction_strategy=request.redaction_strategy,
        include_cleartext_pii=request.include_cleartext_pii,
        entities=outcome.entities,
        entity_model_cls=redaction_controller.PiiEntityResponse,
    )

    latence = int((time.perf_counter() - t_start) * 1000)
    types_summary = ", ".join(sorted({p.type for p in pii_responses}))

    await _record_stream_audit_safe(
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

    resp = build_sanitize_response(
        redaction_controller.SanitizeResponse,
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
    yield _ndjson({"event": "complete", "data": resp.model_dump()})


@router.post(
    "/sanitize/stream",
    summary="Caviardage en temps réel avec streaming d'événements (NDJSON)",
    description="Traite le document et diffuse en continu l'avancement de chaque étape en direct.",
)
async def sanitize_document_stream(
    request: redaction_controller.SanitizeRequest,
    current_user=Depends(require_authenticated_user),
):
    """Stream sanitization progress events (NDJSON) for long-running document redaction."""
    request.user_id = current_user.id_utilisateur
    request.user_email = current_user.email
    request.user_organisation = current_user.organisation

    async def event_generator():
        """Yield NDJSON progress events through prefilter, detection, judge, and redaction."""
        t_start = time.perf_counter()
        text = request.text
        if not text.strip():
            empty_resp = redaction_controller.SanitizeResponse(
                txt_caviarde="",
                txt_masque="",
                txt_pseudonymise="",
                pii_detectees=[],
                detecteurs_utilises=[],
                mode_degrade=False,
                doc_hash=Document("").sha256(),
            )
            yield _ndjson({"event": "complete", "data": empty_resp.model_dump()})
            return

        # 1. Vérification sécurité Couche 2 : Préfiltre
        suspected_rules = detect_prompt_injection_rules(
            redaction_controller.injection_prefilter,
            text,
            request.injection_filter,
            current_user.role,
            current_user.email,
            request.detection_method,
            stream=True,
        )
        yield _ndjson(
            {
                "event": "step1_prefilter",
                "alerte_injection": bool(suspected_rules),
                "regles_injection": sorted(suspected_rules),
            }
        )

        uses_llm = request.detection_method in {"hybrid", "llm", "llm_direct"}
        doc_timeout = resolve_document_timeout(
            redaction_controller.detection_service.dao, request.user_id
        )

        if request.detection_method == "llm_direct":
            async for chunk in _stream_llm_direct_branch(
                request, text, suspected_rules, doc_timeout, t_start
            ):
                yield chunk
            return

        async for chunk in _stream_standard_branch(
            request, text, suspected_rules, uses_llm, doc_timeout, t_start
        ):
            yield chunk

    return StreamingResponse(event_generator(), media_type="application/x-ndjson")
