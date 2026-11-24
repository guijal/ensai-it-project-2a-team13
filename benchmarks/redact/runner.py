"""
Exécuteur incrémental pour le benchmark REDACT avec checkpointing et reprise.

- Sauvegarde chaque document traité dans `predictions.jsonl` avec flush immédiat.
- Reprend automatiquement là où l'exécution s'est arrêtée (`--resume` par défaut).
- Rejette immédiatement un LLM injoignable avant de boucler sur les documents.
- Supporte `--retry-failed`, `--force`, `--limit` et `--workers`.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import logging
from pathlib import Path
import threading
import time
from typing import Callable

from benchmarks.adapters.base_adapter import BenchmarkDocument
from benchmarks.adapters.redact_adapter import RedactAdapter
from benchmarks.redact.store import DocumentPredictionRecord, RunStore
from src.business_object.pii_type import PiiType
from src.service.detection_service import DetectionService
from src.service.ner_detector import NerDetector

logger = logging.getLogger("benchmarks.redact.runner")

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

METHOD_ALIASES: dict[str, str] = {
    "regex": "regex",
    "ner": "ner",
    "regex+ner": "ner",
    "regex_ner": "ner",
    "llm": "llm",
    "regex+llm": "llm",
    "regex_llm": "llm",
    "hybrid": "hybrid",
    "regex+llm+ner": "hybrid",
    "regex_llm_ner": "hybrid",
}


def normalize_method(method: str) -> str:
    return METHOD_ALIASES.get(method.lower(), method.lower())


def load_redact_documents(
    split: str,
    only_disclosed: bool = False,
    limit: int | None = None,
) -> tuple[list[BenchmarkDocument], int]:
    """Charge les documents REDACT FR et retourne `(docs_a_evaluer, total_split_docs)`."""
    data_filename = "pii_benchmark_sample1000.json" if split == "sample" else "pii_benchmark_full.json"
    redact_file = PROJECT_ROOT / "data" / "external" / "redact" / data_filename

    if not redact_file.exists() or redact_file.stat().st_size < 10000:
        logger.info("Téléchargement automatique des données REDACT (%s)...", split)
        from benchmarks.fetch_redact import download_with_git_lfs

        if not download_with_git_lfs(split) or not redact_file.exists():
            raise FileNotFoundError(
                f"Données REDACT introuvables dans {redact_file}. "
                f"Exécutez : uv run --project backend python -m benchmarks.fetch_redact --target {split}"
            )

    adapter = RedactAdapter()
    all_docs = adapter.load(
        source_path=redact_file,
        languages=["FR"],
        only_disclosed=only_disclosed,
    )
    total_split = len(all_docs)
    if limit is not None and limit > 0:
        return all_docs[:limit], total_split
    return all_docs, total_split


def build_detection_service(
    method: str,
    base_url: str | None = None,
    model_name: str | None = None,
    timeout: float = 180.0,
    api_key: str | None = None,
    reasoning_effort: str | None = None,
) -> DetectionService:
    """Instancie et configure `DetectionService`, avec pré-vérification stricte du LLM."""
    ner_detector = NerDetector() if method in ("ner", "hybrid") else None
    ds = DetectionService(ner_detector=ner_detector)

    if method in ("llm", "hybrid"):
        if not base_url or not model_name:
            raise ValueError("base_url et model_name sont requis pour les méthodes 'llm' et 'hybrid'.")
        cfg = ds.configure_llm(
            base_url=base_url,
            model=model_name,
            timeout=min(float(timeout), 600.0),
            api_key=api_key,
            reasoning_effort=reasoning_effort,
        )
        if not cfg.get("is_available"):
            installed = cfg.get("installed_models", [])
            raise RuntimeError(
                f"Le modèle '{model_name}' n'est pas joignable sur {base_url} "
                f"(modèles disponibles : {', '.join(installed) if installed else 'aucun'}). "
                "Exécution annulée pour éviter un run entièrement dégradé."
            )
    return ds


def _process_single_doc(
    doc: BenchmarkDocument,
    method: str,
    detection_service: DetectionService,
) -> DocumentPredictionRecord:
    """Exécute la détection sur un document et capture toute erreur au niveau document."""
    t0 = time.perf_counter()
    try:
        outcome = detection_service.detect(doc.text, method=method)
        latency = time.perf_counter() - t0
        entities = [
            {
                "type": pii.pii_type.value if isinstance(pii.pii_type, PiiType) else str(pii.pii_type),
                "start": pii.start,
                "end": pii.end,
                "value": doc.text[pii.start:pii.end],
            }
            for pii in outcome.entities
        ]
        status = "degraded" if outcome.is_degraded else "ok"
        return DocumentPredictionRecord(
            doc_id=doc.doc_id,
            status=status,
            latency_sec=latency,
            detectors_used=list(outcome.detectors_used),
            entities=entities,
            error=outcome.degraded_reason if outcome.is_degraded else None,
        )
    except Exception as exc:
        latency = time.perf_counter() - t0
        logger.error("Erreur sur le document %s après %.1fs : %s", doc.doc_id, latency, exc)
        return DocumentPredictionRecord(
            doc_id=doc.doc_id,
            status="error",
            latency_sec=latency,
            detectors_used=[],
            entities=[],
            error=str(exc),
        )


def run_redact_incremental(
    store: RunStore,
    docs: list[BenchmarkDocument],
    detection_service_factory: Callable[[], DetectionService],
    *,
    retry_failed: bool = False,
    force: bool = False,
    workers: int = 1,
) -> RunStore:
    """
    Exécute le benchmark REDACT de manière incrémentale avec reprise sur checkpoint.

    - Si `force=True`, efface les résultats précédents du run.
    - Sinon, saute les documents déjà enregistrés avec `status == 'ok'` (et `'degraded'`
      sauf si `retry_failed=True`).
    """
    if force:
        store.reset()
    else:
        store.ensure_initialized()

    existing = store.load_records()
    skip_statuses = {"ok"} if retry_failed else {"ok", "degraded"}
    pending_docs = [
        d for d in docs if d.doc_id not in existing or existing[d.doc_id].status not in skip_statuses
    ]

    already_done = len(docs) - len(pending_docs)
    if already_done > 0:
        logger.info(
            "[%s] Reprise sur checkpoint : %d/%d documents déjà traités, %d restant(s).",
            store.run_id,
            already_done,
            len(docs),
            len(pending_docs),
        )

    if not pending_docs:
        logger.info("[%s] Tous les documents demandés (%d) sont déjà traités.", store.run_id, len(docs))
        return store

    # Pré-validation / construction du service avant de lancer les threads
    primary_service = detection_service_factory()
    started = time.perf_counter()
    completed = 0
    progress_lock = threading.Lock()
    total_pending = len(pending_docs)

    def _record_and_log(rec: DocumentPredictionRecord) -> None:
        nonlocal completed
        store.append_record(rec)
        with progress_lock:
            completed += 1
            if rec.status != "ok":
                logger.warning(
                    "[%s] Document %s -> status=%s (%.1fs)%s",
                    store.run_id,
                    rec.doc_id,
                    rec.status,
                    rec.latency_sec,
                    f" : {rec.error}" if rec.error else "",
                )
            if completed % 10 == 0 or completed == total_pending or rec.latency_sec >= 5.0:
                elapsed = time.perf_counter() - started
                rate = elapsed / completed
                eta = rate * (total_pending - completed)
                logger.info(
                    "[%s] %d/%d nouveaux traités (total %d/%d) | écoulé: %.1fs | ETA: %.0fs",
                    store.run_id,
                    completed,
                    total_pending,
                    already_done + completed,
                    len(docs),
                    elapsed,
                    eta,
                )

    max_workers = max(1, workers)
    if max_workers == 1 or total_pending == 1:
        for doc in pending_docs:
            rec = _process_single_doc(doc, store.method, primary_service)
            _record_and_log(rec)
    else:
        # Chaque worker partage le même DetectionService (LlmClient et NerDetector sont thread-safe)
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = [
                pool.submit(_process_single_doc, doc, store.method, primary_service)
                for doc in pending_docs
            ]
            for fut in as_completed(futures):
                _record_and_log(fut.result())

    if existing and pending_docs:
        store.compact()
    return store
