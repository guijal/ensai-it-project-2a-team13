"""
Modèles et interface de base pour les adaptateurs de benchmark.
Définit le format pivot commun d'évaluation.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class BenchmarkEntity:
    """Représentation canonique d'une entité PII dans le format pivot."""
    type: str
    start: int
    end: int
    value: str
    original_type: Optional[str] = None
    disclosed: bool = True
    disclosure_form: str = "complete"  # complete, partial, obfuscated
    sensitivity_tier: str = "MEDIUM"   # HIGH, MEDIUM, LOW

    def overlaps(self, other: "BenchmarkEntity") -> bool:
        """Vérifie si deux entités se chevauchent."""
        return max(self.start, other.start) < min(self.end, other.end)

    def iou(self, other: "BenchmarkEntity") -> float:
        """Calcule l'intersection sur l'union (IoU) des deux spans."""
        intersection = max(0, min(self.end, other.end) - max(self.start, other.start))
        union = max(self.end, other.end) - min(self.start, other.start)
        return intersection / union if union > 0 else 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "type": self.type,
            "start": self.start,
            "end": self.end,
            "value": self.value,
            "original_type": self.original_type,
            "disclosed": self.disclosed,
            "disclosure_form": self.disclosure_form,
            "sensitivity_tier": self.sensitivity_tier,
        }


@dataclass
class BenchmarkDocument:
    """Document canonique dans le format pivot."""
    doc_id: str
    text: str
    entities: List[BenchmarkEntity] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "doc_id": self.doc_id,
            "text": self.text,
            "entities": [e.to_dict() for e in self.entities],
            "metadata": self.metadata,
        }


class BaseBenchmarkAdapter(ABC):
    """Interface pour convertir un jeu de données source vers le format pivot."""

    @abstractmethod
    def load(self, source_path: Path, **kwargs) -> List[BenchmarkDocument]:
        """Charge et convertit les données sources en liste de BenchmarkDocument."""
        pass
