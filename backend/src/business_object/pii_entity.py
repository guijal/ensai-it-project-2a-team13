from dataclasses import dataclass

from src.business_object.pii_type import PiiType


@dataclass(frozen=True)
class PiiEntity:
    """
    Représente une entité personnelle détectée dans un texte, conforme au diagramme de classe UML.
    """

    start: int
    end: int
    pii_type: PiiType
    confidence: float = 1.0
    detector: str = "regex"

    def overlaps(self, other: "PiiEntity") -> bool:
        """
        Vérifie si deux entités se chevauchent dans le texte.
        """
        return max(self.start, other.start) < min(self.end, other.end)

    def matches(self, original_text: str) -> bool:
        """
        Vérifie que les offsets de l'entité sont valides et correspondent à du texte non vide.
        """
        if not (0 <= self.start < self.end <= len(original_text)):
            return False
        return len(original_text[self.start : self.end].strip()) > 0

    def get_text(self, original_text: str) -> str:
        """
        Extrait le segment de texte correspondant à l'entité.
        """
        return original_text[self.start : self.end]
