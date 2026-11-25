import hashlib
from dataclasses import dataclass, field
from enum import StrEnum


class Audience(StrEnum):
    """Public cible du document à caviarder."""

    PUBLIC = "PUBLIC"
    INTERNE = "INTERNE"
    RESTREINT = "RESTREINT"


@dataclass
class RedactionContext:
    """Contexte de publication du document influençant le caviardage."""

    population_size: int | None = None
    audience: Audience = Audience.PUBLIC


@dataclass
class Document:
    """Document soumis au caviardage, avec son contexte et son empreinte cryptographique."""

    content: str
    context: RedactionContext = field(default_factory=RedactionContext)
    filename: str = "document.txt"

    def sha256(self) -> str:
        """Calcule l'empreinte SHA-256 du texte original sans jamais stocker le texte brut."""
        return hashlib.sha256(self.content.encode("utf-8")).hexdigest()
