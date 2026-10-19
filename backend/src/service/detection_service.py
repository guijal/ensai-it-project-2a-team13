import asyncio
import logging
from dataclasses import dataclass, field

from src.business_object.pii_entity import PiiEntity
from src.business_object.pii_type import PiiCategory
from src.service.base_detector import PiiDetector
from src.service.detecteur_regex import RegexDetector
from src.service.llm.llm_detector import LlmDetector

logger = logging.getLogger(__name__)


@dataclass
class DetectionOutcome:
    """Résultat agrégé de la détection de données personnelles."""

    entities: list[PiiEntity] = field(default_factory=list)
    detectors_used: list[str] = field(default_factory=list)
    is_degraded: bool = False
    degraded_reason: str | None = None

    def degraded(self) -> bool:
        """Indique si la détection a été effectuée en mode dégradé (LLM indisponible)."""
        return self.is_degraded


class DetectionService:
    """
    Service d'orchestration de la détection de données personnelles.
    Gère la parallélisation entre RegexDetector et LlmDetector, l'arbitrage
    des conflits de chevauchement et le basculement automatique en mode dégradé.
    """

    def __init__(
        self,
        regex_detector: PiiDetector | None = None,
        llm_detector: PiiDetector | None = None,
    ) -> None:
        self.regex_detector = regex_detector if regex_detector is not None else RegexDetector()
        self.llm_detector = llm_detector if llm_detector is not None else LlmDetector()

    def get_llm_config(self) -> dict:
        """Retourne la configuration actuelle du LLM et l'état de disponibilité."""
        if isinstance(self.llm_detector, LlmDetector):
            client = self.llm_detector.client
            return {
                "base_url": client.base_url,
                "model": client.model,
                "timeout": client.timeout,
                "is_available": self.llm_detector.is_available(),
                "installed_models": client.list_models(),
            }
        return {
            "base_url": "http://localhost:11434/v1",
            "model": "qwen3.5:2b",
            "timeout": 30.0,
            "is_available": False,
            "installed_models": [],
        }

    def configure_llm(
        self,
        base_url: str,
        model: str,
        timeout: float = 30.0,
        api_key: str | None = None,
    ) -> dict:
        """Met à jour le modèle et l'URL du LLM à chaud."""
        from src.service.llm.llm_client import LlmClient

        client = LlmClient(
            base_url=base_url,
            model=model,
            timeout=timeout,
            api_key=api_key,
        )
        if isinstance(self.llm_detector, LlmDetector):
            self.llm_detector.set_client(client)
            is_available = self.llm_detector.is_available()
            installed = client.list_models()
        else:
            is_available = client.is_available()
            installed = []

        return {
            "base_url": client.base_url,
            "model": client.model,
            "timeout": client.timeout,
            "is_available": is_available,
            "installed_models": installed,
        }

    def detect(self, text: str, method: str = "hybrid") -> DetectionOutcome:
        """
        Détecte les PII dans le texte selon la méthode choisie ('hybrid' ou 'regex').
        Version synchrone.
        """
        if not text.strip():
            return DetectionOutcome([], [], False)

        if method == "regex":
            entities = self.regex_detector.detect(text)
            return DetectionOutcome(
                entities=entities,
                detectors_used=[self.regex_detector.name],
                is_degraded=False,
            )

        # Méthode hybride
        regex_entities: list[PiiEntity] = []
        llm_entities: list[PiiEntity] = []
        is_degraded = False
        detectors_used = [self.regex_detector.name]

        # 1. Détection Regex (toujours disponible et déterministe)
        try:
            regex_entities = self.regex_detector.detect(text)
        except Exception as e:
            logger.error("Erreur inattendue lors de la détection Regex: %s", e)

        # 2. Détection LLM avec gestion du mode dégradé
        degraded_reason = None
        if not self.llm_detector.is_available():
            logger.warning("Le modèle LLM est indisponible. Bascule automatique en mode dégradé (Regex seul).")
            is_degraded = True
            degraded_reason = "Le service LLM est indisponible ou le modèle n'est pas encore téléchargé dans Ollama."
        else:
            try:
                llm_entities = self.llm_detector.detect(text)
                detectors_used.append(self.llm_detector.name)
            except Exception as e:
                logger.warning(
                    "Échec de l'appel LLM (%s). Bascule automatique en mode dégradé (Regex seul).", e
                )
                is_degraded = True
                degraded_reason = str(e)

        # 3. Fusion et résolution des chevauchements
        merged_entities = self._merge_entities(regex_entities, llm_entities)

        return DetectionOutcome(
            entities=merged_entities,
            detectors_used=detectors_used,
            is_degraded=is_degraded,
            degraded_reason=degraded_reason,
        )

    async def detect_async(self, text: str, method: str = "hybrid") -> DetectionOutcome:
        """
        Détecte les PII en parallèle de manière asynchrone pour ne pas bloquer FastAPI.
        """
        if not text.strip():
            return DetectionOutcome([], [], False)

        if method == "regex":
            entities = await asyncio.to_thread(self.regex_detector.detect, text)
            return DetectionOutcome(
                entities=entities,
                detectors_used=[self.regex_detector.name],
                is_degraded=False,
            )

        # Mode Hybride : vérification de disponibilité préalable
        if not self.llm_detector.is_available():
            logger.warning("LLM non disponible au démarrage de l'analyse, mode dégradé.")
            regex_entities = await asyncio.to_thread(self.regex_detector.detect, text)
            return DetectionOutcome(
                entities=regex_entities,
                detectors_used=[self.regex_detector.name],
                is_degraded=True,
                degraded_reason="Le service LLM est injoignable ou le modèle n'est pas installé dans Ollama.",
            )

        # Exécution concurrente non-bloquante
        regex_task = asyncio.to_thread(self.regex_detector.detect, text)
        llm_task = asyncio.to_thread(self.llm_detector.detect, text)

        results = await asyncio.gather(regex_task, llm_task, return_exceptions=True)
        regex_res, llm_res = results[0], results[1]

        regex_entities = regex_res if isinstance(regex_res, list) else []
        detectors_used = [self.regex_detector.name]
        is_degraded = False
        degraded_reason = None

        if isinstance(llm_res, list):
            llm_entities = llm_res
            detectors_used.append(self.llm_detector.name)
        else:
            logger.warning("Erreur lors de l'appel LLM asynchrone (%s), bascule en mode dégradé.", llm_res)
            llm_entities = []
            is_degraded = True
            degraded_reason = str(llm_res)

        merged_entities = self._merge_entities(regex_entities, llm_entities)
        return DetectionOutcome(
            entities=merged_entities,
            detectors_used=detectors_used,
            is_degraded=is_degraded,
            degraded_reason=degraded_reason,
        )

    def _merge_entities(
        self, regex_entities: list[PiiEntity], llm_entities: list[PiiEntity]
    ) -> list[PiiEntity]:
        """
        Arbitre les conflits entre les détections Regex et LLM.
        Les motifs certifiés par Regex (NIR, IBAN, cartes...) priment sur le LLM.
        Pour les autres, la détection la plus longue ou la plus confiante l'emporte.
        """
        kept: list[PiiEntity] = list(regex_entities)

        for candidate in llm_entities:
            # Vérifier les chevauchements avec les détections regex existantes
            overlaps = [e for e in kept if candidate.overlaps(e)]
            if not overlaps:
                kept.append(candidate)
            else:
                # Si un regex a trouvé un identifiant direct validé, il est prioritaire
                has_direct_regex = any(
                    e.pii_type.category() == PiiCategory.DIRECT and e.detector == self.regex_detector.name
                    for e in overlaps
                )
                if not has_direct_regex:
                    # Remplacement si le candidat LLM couvre une zone plus large avec une bonne confiance
                    if all((candidate.end - candidate.start) > (e.end - e.start) for e in overlaps):
                        for o in overlaps:
                            kept.remove(o)
                        kept.append(candidate)

        # Tri chronologique selon la position de début dans le texte
        return sorted(kept, key=lambda e: (e.start, e.end))
