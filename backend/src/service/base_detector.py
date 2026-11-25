from abc import ABC, abstractmethod

from src.business_object.pii_entity import PiiEntity


class PiiDetector(ABC):
    """
    Classe de base abstraite pour tous les détecteurs de PII (Regex, LLM, NER),
    conforme au patron de conception défini dans le rapport intermédiaire.
    """

    def __init__(self, name: str) -> None:
        """Initialize the detector with its display identifier."""
        self.name = name

    @abstractmethod
    def detect(self, text: str) -> list[PiiEntity]:
        """
        Détecte les PII dans le texte fourni et retourne une liste de PiiEntity.
        """
        pass

    def is_available(self) -> bool:
        """
        Indique si le détecteur est opérationnel.
        Permet au moteur de basculer en mode dégradé (ex: si le LLM est hors service).
        """
        return True
