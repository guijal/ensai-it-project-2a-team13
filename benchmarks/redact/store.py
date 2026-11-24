"""
Stockage persistant et incrémental (checkpointing JSONL) pour le benchmark REDACT.

Chaque exécution identifiée par `(split, method, model_name, only_disclosed)` dispose
de son propre répertoire contenant :
- `meta.json` : métadonnées du run (méthode, modèle, date, filtre disclosed)
- `predictions.jsonl` : 1 ligne JSON par document traité (flush immédiat sur disque)
- `scores.json` : cache des métriques calculées par `BenchmarkScorer`
"""
from __future__ import annotations

import json
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from benchmarks.adapters.base_adapter import BenchmarkDocument, BenchmarkEntity

DEFAULT_RESULTS_DIR = Path(__file__).resolve().parent.parent / "results" / "redact"

_SAFE_CHARS = re.compile(r"[^a-zA-Z0-9._-]+")


def sanitize_model_name(model_name: str) -> str:
    """Convertit un nom de modèle en segment de chemin sûr (multi-OS)."""
    cleaned = _SAFE_CHARS.sub("_", model_name.strip())
    return cleaned.strip("_") or "unknown"


def make_run_id(
    method: str,
    model_name: str | None = None,
    only_disclosed: bool = False,
    reasoning_effort: str | None = None,
) -> str:
    """Construit l'identifiant déterministe d'un run à partir de sa configuration."""
    if method in ("llm", "hybrid"):
        base = f"{method}__{sanitize_model_name(model_name or 'default')}"
        if reasoning_effort == "none":
            base = f"{base}__no_reasoning"
        elif reasoning_effort and reasoning_effort != "default":
            base = f"{base}__reasoning_{sanitize_model_name(reasoning_effort)}"
    else:
        base = method
    return f"{base}__disclosed" if only_disclosed else base


def format_run_label(
    method: str,
    model_name: str | None = None,
    reasoning_effort: str | None = None,
) -> str:
    """Libellé lisible d'un run pour les tableaux console et Markdown."""
    if method == "regex":
        return "Regex Baseline"
    if method == "ner":
        return "Regex + NER"
    if method in ("llm", "hybrid"):
        mode_tag = "LLM" if method == "llm" else "Hybrid"
        if reasoning_effort and reasoning_effort != "default":
            return f"{model_name or 'LLM'} ({mode_tag}, reasoning={reasoning_effort})"
        return f"{model_name or 'LLM'} ({mode_tag})"
    return f"{model_name or method}"


@dataclass(frozen=True)
class DocumentPredictionRecord:
    """Enregistrement sérialisable de la détection sur un document."""

    doc_id: str
    status: str  # "ok" | "degraded" | "error"
    latency_sec: float
    detectors_used: list[str]
    entities: list[dict[str, Any]]
    error: str | None = None

    def to_json_line(self) -> str:
        return json.dumps(
            {
                "doc_id": self.doc_id,
                "status": self.status,
                "latency_sec": round(self.latency_sec, 4),
                "detectors_used": self.detectors_used,
                "error": self.error,
                "entities": self.entities,
            },
            ensure_ascii=False,
        )

    def to_benchmark_document(self, text: str) -> BenchmarkDocument:
        """Reconstruit un BenchmarkDocument à partir de l'enregistrement sauvegardé."""
        ents = [
            BenchmarkEntity(
                type=e["type"],
                start=e["start"],
                end=e["end"],
                value=e.get("value", text[e["start"]:e["end"]]),
                original_type=e.get("original_type", e["type"]),
            )
            for e in self.entities
        ]
        return BenchmarkDocument(
            doc_id=self.doc_id,
            text=text,
            entities=ents,
            metadata={
                "status": self.status,
                "is_degraded": self.status == "degraded",
                "detectors_used": self.detectors_used,
                "latency_sec": self.latency_sec,
            },
        )


class RunStore:
    """Gestionnaire thread-safe d'un répertoire de run REDACT."""

    def __init__(
        self,
        split: str,
        method: str,
        model_name: str | None = None,
        only_disclosed: bool = False,
        results_dir: Path | None = None,
        run_id: str | None = None,
        reasoning_effort: str | None = None,
    ) -> None:
        self.split = split
        self.method = method
        self.model_name = model_name if method in ("llm", "hybrid") else None
        self.only_disclosed = only_disclosed
        self.reasoning_effort = reasoning_effort if method in ("llm", "hybrid") else None
        self.results_dir = results_dir or DEFAULT_RESULTS_DIR
        self.run_id = run_id or make_run_id(
            method, self.model_name, only_disclosed, reasoning_effort=self.reasoning_effort
        )
        self.run_dir = self.results_dir / split / self.run_id
        self.meta_path = self.run_dir / "meta.json"
        self.predictions_path = self.run_dir / "predictions.jsonl"
        self.scores_path = self.run_dir / "scores.json"
        self._lock = threading.Lock()

    @classmethod
    def from_dir(cls, run_dir: Path) -> RunStore:
        """Ouvre un RunStore existant à partir de son dossier sur disque."""
        meta_path = run_dir / "meta.json"
        if not meta_path.exists():
            raise FileNotFoundError(f"meta.json introuvable dans {run_dir}")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        return cls(
            split=meta["split"],
            method=meta["method"],
            model_name=meta.get("model_name"),
            only_disclosed=meta.get("only_disclosed", False),
            results_dir=run_dir.parent.parent,
            run_id=run_dir.name,
            reasoning_effort=meta.get("reasoning_effort"),
        )

    def ensure_initialized(self) -> None:
        """Crée le dossier du run et écrit/met à jour meta.json."""
        self.run_dir.mkdir(parents=True, exist_ok=True)
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        if self.meta_path.exists():
            meta = json.loads(self.meta_path.read_text(encoding="utf-8"))
            meta["updated_at"] = now
        else:
            meta = {
                "run_id": self.run_id,
                "split": self.split,
                "method": self.method,
                "model_name": self.model_name,
                "reasoning_effort": self.reasoning_effort,
                "label": format_run_label(self.method, self.model_name, self.reasoning_effort),
                "only_disclosed": self.only_disclosed,
                "created_at": now,
                "updated_at": now,
            }
        self.meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    def reset(self) -> None:
        """Supprime les prédictions et scores existants pour repartir de zéro."""
        with self._lock:
            for p in (self.predictions_path, self.scores_path):
                if p.exists():
                    p.unlink()
        self.ensure_initialized()

    def append_record(self, record: DocumentPredictionRecord) -> None:
        """Ajoute un résultat de document au fichier JSONL avec flush immédiat."""
        line = record.to_json_line() + "\n"
        with self._lock:
            self.run_dir.mkdir(parents=True, exist_ok=True)
            with open(self.predictions_path, "a", encoding="utf-8") as f:
                f.write(line)
                f.flush()

    def load_records(self) -> dict[str, DocumentPredictionRecord]:
        """Charge les enregistrements par doc_id (la dernière entrée l'emporte en cas de retry)."""
        records: dict[str, DocumentPredictionRecord] = {}
        if not self.predictions_path.exists():
            return records
        with open(self.predictions_path, "r", encoding="utf-8") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line:
                    continue
                data = json.loads(line)
                rec = DocumentPredictionRecord(
                    doc_id=data["doc_id"],
                    status=data["status"],
                    latency_sec=float(data.get("latency_sec", 0.0)),
                    detectors_used=list(data.get("detectors_used", [])),
                    entities=list(data.get("entities", [])),
                    error=data.get("error"),
                )
                records[rec.doc_id] = rec
        return records

    def compact(self) -> None:
        """Réécrit predictions.jsonl en ne conservant que la dernière version de chaque doc_id."""
        with self._lock:
            records = self.load_records()
            if not records:
                return
            tmp_path = self.predictions_path.with_suffix(".jsonl.tmp")
            with open(tmp_path, "w", encoding="utf-8") as f:
                for rec in records.values():
                    f.write(rec.to_json_line() + "\n")
            tmp_path.replace(self.predictions_path)

    def load_meta(self) -> dict[str, Any]:
        if not self.meta_path.exists():
            return {}
        return json.loads(self.meta_path.read_text(encoding="utf-8"))

    def save_scores(self, scores_payload: dict[str, Any]) -> None:
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.scores_path.write_text(
            json.dumps(scores_payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def load_scores(self) -> dict[str, Any] | None:
        if not self.scores_path.exists():
            return None
        return json.loads(self.scores_path.read_text(encoding="utf-8"))


def list_runs(split: str, results_dir: Path | None = None) -> list[RunStore]:
    """Liste tous les runs enregistrés pour un split donné, triés par nom."""
    base = (results_dir or DEFAULT_RESULTS_DIR) / split
    if not base.exists():
        return []
    stores: list[RunStore] = []
    for child in sorted(base.iterdir(), key=lambda p: p.name):
        if child.is_dir() and (child / "meta.json").exists():
            stores.append(RunStore.from_dir(child))
    return stores
