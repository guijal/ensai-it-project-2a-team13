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
