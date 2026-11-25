from dataclasses import dataclass
from datetime import datetime


@dataclass
class UserLlmConfig:
    """Représente la configuration LLM personnalisée d'un utilisateur."""

    id_utilisateur: int
    provider: str
    base_url: str
    model: str
    timeout: float = 30.0
    api_key: str | None = None
    id_config: int | None = None
    date_modification: datetime | None = None

    def __repr__(self) -> str:
        """Représentation sécurisée : ne jamais afficher la clé d'API en clair (ER2-1)."""
        masked = "***" if self.api_key else "None"
        return (
            f"UserLlmConfig(id_utilisateur={self.id_utilisateur}, provider={self.provider!r}, "
            f"base_url={self.base_url!r}, model={self.model!r}, timeout={self.timeout}, "
            f"api_key={masked!r}, id_config={self.id_config})"
        )

    def __str__(self) -> str:
        """Return the masked string representation."""
        return self.__repr__()
