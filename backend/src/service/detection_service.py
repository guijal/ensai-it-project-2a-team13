import asyncio
import logging
import re
from dataclasses import dataclass, field

from src.business_object.pii_entity import PiiEntity
from src.business_object.pii_type import PiiCategory
from src.dao.user_llm_config_dao import UserLlmConfigDao
from src.service.base_detector import PiiDetector
from src.service.llm.llm_client_pool import UserLlmPool
from src.service.llm.llm_detector import LlmDetector
from src.service.llm.llm_judge import LlmJudge
from src.service.llm.url_validator import validate_llm_url
from src.service.regex_detector import RegexDetector
from src.utils.crypto_utils import mask_secret

logger = logging.getLogger(__name__)


@dataclass
class DetectionOutcome:
    """Résultat agrégé de la détection de données personnelles."""

    entities: list[PiiEntity] = field(default_factory=list)
    detectors_used: list[str] = field(default_factory=list)
    is_degraded: bool = False
    degraded_reason: str | None = None
    judge_verdict: dict | None = None

    def degraded(self) -> bool:
        """
        Indique si la détection a été effectuée en mode dégradé : le détecteur sur lequel repose
        la méthode choisie (le LLM en mode hybride, le NER en mode ner) n'a pas pu servir.
        """
        return self.is_degraded


class DetectionService:
    """
    Service d'orchestration de la détection de données personnelles.
    Gère la parallélisation entre RegexDetector, LlmDetector et NerDetector, l'arbitrage
    des conflits de chevauchement, le basculement automatique en mode dégradé
    et l'isolation multi-tenant des configurations LLM par utilisateur.

    Le NER est une fonctionnalité optionnelle (FO1) : le service ne s'en sert que si on lui
    fournit un détecteur. En mode hybride, il complète le LLM et le relaie quand celui-ci est
    indisponible ; son absence ne déclenche pas le mode dégradé.
    """

    def __init__(
        self,
        regex_detector: PiiDetector | None = None,
        llm_detector: PiiDetector | None = None,
        dao: UserLlmConfigDao | None = None,
        ner_detector: PiiDetector | None = None,
        judge: LlmJudge | None = None,
    ) -> None:
        self.regex_detector = regex_detector if regex_detector is not None else RegexDetector()
        self.llm_detector = llm_detector if llm_detector is not None else LlmDetector()
        self.ner_detector = ner_detector
        self.dao = dao if dao is not None else UserLlmConfigDao()
        self.judge = judge if judge is not None else LlmJudge()
        self.pool = UserLlmPool(
            default_detector=self.llm_detector if isinstance(self.llm_detector, LlmDetector) else None,
            dao=self.dao,
        )

    def _resolve_llm_detector(self, user_id: int | None) -> PiiDetector:
        """Résout l'instance de détecteur appropriée pour un utilisateur donné."""
        if user_id is not None:
            return self.pool.get_detector(user_id)
        return self.llm_detector

    def get_llm_config(self, user_id: int | None = None) -> dict:
        """Retourne la configuration actuelle du LLM et l'état de disponibilité."""
        if user_id is not None:
            try:
                user_config = self.dao.get_by_user_id(user_id)
            except Exception as exc:
                logger.warning("Erreur récupération config pour user %s: %s", user_id, exc)
                user_config = None

            if user_config is not None:
                detector = self.pool.get_detector(user_id)
                client = getattr(detector, "client", None)
                installed = client.list_models() if client else []
                is_available = detector.is_available() if hasattr(detector, "is_available") else False
                global_client = getattr(self.llm_detector, "client", None)
                sys_m = getattr(global_client, "model", "qwen3.5:2b") if global_client else "qwen3.5:2b"
                return {
                    "provider": user_config.provider,
                    "base_url": user_config.base_url,
                    "model": user_config.model,
                    "timeout": user_config.timeout,
                    "is_available": is_available,
                    "installed_models": installed,
                    "is_custom": True,
                    "has_api_key": bool(user_config.api_key),
                    "api_key_masked": mask_secret(user_config.api_key),
                    "system_model": sys_m,
                }

        # Configuration globale par défaut
        if isinstance(self.llm_detector, LlmDetector):
            client = self.llm_detector.client
            is_available = self.llm_detector.is_available()
            installed = client.list_models()
            base_url = client.base_url
            model = client.model
            timeout = client.timeout
            api_key = getattr(client, "_api_key", None)
        else:
            base_url = "http://localhost:11434/v1"
            model = "qwen3.5:2b"
            timeout = 30.0
            is_available = self.llm_detector.is_available() if hasattr(self.llm_detector, "is_available") else False
            installed = []
            api_key = None

        provider = "Ollama (local)" if "localhost" in base_url or "127.0.0.1" in base_url else "SSPCloud (vLLM)"
        return {
            "provider": provider,
            "base_url": base_url,
            "model": model,
            "timeout": timeout,
            "is_available": is_available,
            "installed_models": installed,
            "is_custom": False,
            "has_api_key": bool(api_key),
            "api_key_masked": mask_secret(api_key),
            "system_model": model,
        }

    def configure_llm(
        self,
        base_url: str,
        model: str,
        timeout: float = 30.0,
        api_key: str | None = None,
        provider: str | None = None,
        user_id: int | None = None,
        is_admin: bool = False,
        reasoning_effort: str | None = None,
    ) -> dict:
        """Met à jour le modèle et l'URL du LLM (pour un utilisateur ou globalement)."""
        validate_llm_url(base_url, is_admin=is_admin)

        if provider is None:
            provider = "Ollama (local)" if "localhost" in base_url or "127.0.0.1" in base_url else "SSPCloud (vLLM)"

        if user_id is not None:
            self.dao.upsert(
                id_utilisateur=user_id,
                provider=provider,
                base_url=base_url,
                model=model,
                timeout=timeout,
                api_key=api_key,
            )
            self.pool.invalidate(user_id)
            return self.get_llm_config(user_id=user_id)

        # Mise à jour globale
        from src.service.llm.llm_client import LlmClient

        client = LlmClient(
            base_url=base_url,
            model=model,
            timeout=timeout,
            api_key=api_key,
            reasoning_effort=reasoning_effort,
        )
        if isinstance(self.llm_detector, LlmDetector):
            self.llm_detector.set_client(client)
        if hasattr(self, "pool") and self.pool is not None:
            self.pool.clear()
        return self.get_llm_config(None)

    def reset_llm_config(self, user_id: int) -> dict:
        """Supprime la configuration personnalisée pour revenir au défaut système."""
        self.dao.delete_by_user_id(user_id)
        self.pool.invalidate(user_id)
        return self.get_llm_config(user_id=user_id)

    def detect(self, text: str, method: str = "hybrid", user_id: int | None = None) -> DetectionOutcome:
        """
        Détecte les PII dans le texte selon la méthode choisie : 'hybrid' (Regex, LLM et NER), 'llm' (Regex et LLM, sans NER),
        'ner' (Regex et NER, sans LLM) ou 'regex'.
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

        if method == "ner":
            return self._ner_outcome(self.regex_detector.detect(text), self._detect_ner(text))

        detector = self._resolve_llm_detector(user_id)

        if method == "llm":
            regex_entities: list[PiiEntity] = []
            llm_entities: list[PiiEntity] = []
            is_degraded = False
            detectors_used = [self.regex_detector.name]

            try:
                regex_entities = self.regex_detector.detect(text)
            except Exception as e:
                logger.error("Erreur inattendue lors de la détection Regex: %s", e)

            degraded_reason = None
            if not detector.is_available():
                logger.warning("Le modèle LLM est indisponible. Bascule automatique en mode dégradé (sans LLM).")
                is_degraded = True
                degraded_reason = "Le service LLM est indisponible ou le modèle n'est pas encore téléchargé dans Ollama."
            else:
                try:
                    llm_entities = detector.detect(text)
                    detectors_used.append(detector.name)
                except Exception as e:
                    logger.warning(
                        "Échec de l'appel LLM (%s). Bascule automatique en mode dégradé (sans LLM).", e
                    )
                    is_degraded = True
                    degraded_reason = str(e)

            if not is_degraded:
                suspicious, reason = self._detect_suspicious_omission(text, llm_entities, [], regex_entities)
                if suspicious:
                    is_degraded = True
                    degraded_reason = reason
                    logger.warning("Alerte INJ-1 - %s", reason)

            merged_entities = self._merge_entities(regex_entities, llm_entities, [])
            return DetectionOutcome(
                entities=merged_entities,
                detectors_used=detectors_used,
                is_degraded=is_degraded,
                degraded_reason=degraded_reason,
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
        if not detector.is_available():
            logger.warning("Le modèle LLM est indisponible. Bascule automatique en mode dégradé (sans LLM).")
            is_degraded = True
            degraded_reason = "Le service LLM est indisponible ou le modèle n'est pas encore téléchargé dans Ollama."
        else:
            try:
                llm_entities = detector.detect(text)
                detectors_used.append(detector.name)
            except Exception as e:
                logger.warning(
                    "Échec de l'appel LLM (%s). Bascule automatique en mode dégradé (sans LLM).", e
                )
                is_degraded = True
                degraded_reason = str(e)

        # 3. Détection NER, si elle est configurée : elle complète le LLM ou le relaie
        ner_entities, ner_failure = self._detect_ner(text)
        if ner_failure is None and self.ner_detector is not None:
            detectors_used.append(self.ner_detector.name)

        # 4. Fusion et résolution des chevauchements
        merged_entities = self._merge_entities(regex_entities, llm_entities, ner_entities)

        return DetectionOutcome(
            entities=merged_entities,
            detectors_used=detectors_used,
            is_degraded=is_degraded,
            degraded_reason=degraded_reason,
        )

    async def detect_async(
        self,
        text: str,
        method: str = "hybrid",
        user_id: int | None = None,
        enable_judge: bool = True,
    ) -> DetectionOutcome:
        """
        Détecte les PII en parallèle de manière asynchrone pour ne pas bloquer FastAPI.
        Exécute également en concurrence le Juge d'injection LLM (FO3) si activé.
        """
        if not text.strip():
            return DetectionOutcome([], [], False)

        if method == "regex":
            entities = await asyncio.to_thread(self.regex_detector.detect, text)
            return DetectionOutcome(
                entities=entities,
                detectors_used=[self.regex_detector.name],
                is_degraded=False,
                judge_verdict=None,
            )

        # Le NER passe lui aussi par un fil d'exécution : son premier appel charge le modèle.
        if method == "ner":
            regex_entities, ner_result = await asyncio.gather(
                asyncio.to_thread(self.regex_detector.detect, text),
                asyncio.to_thread(self._detect_ner, text),
            )
            return self._ner_outcome(regex_entities, ner_result)

        if method == "llm":
            detector = self._resolve_llm_detector(user_id)
            is_avail = await asyncio.to_thread(detector.is_available)
            if not is_avail:
                logger.warning("LLM non disponible au démarrage de l'analyse, mode dégradé.")
                regex_entities = await asyncio.to_thread(self.regex_detector.detect, text)
                return DetectionOutcome(
                    entities=regex_entities,
                    detectors_used=[self.regex_detector.name],
                    is_degraded=True,
                    degraded_reason="Le service LLM est injoignable ou le modèle n'est pas installé dans Ollama.",
                    judge_verdict={"est_suspect": False, "confiance": 0.0, "motif": "Juge non sollicité (LLM indisponible)", "statut": "Indisponible"},
                )

            regex_task = asyncio.to_thread(self.regex_detector.detect, text)
            llm_task = asyncio.to_thread(detector.detect, text)
            tasks = [regex_task, llm_task]

            judge_client = getattr(detector, "client", None)
            should_run_judge = enable_judge and (judge_client is not None or isinstance(detector, LlmDetector))
            if should_run_judge:
                judge = LlmJudge(client=judge_client)
                tasks.append(asyncio.to_thread(judge.evaluate, text))

            results = await asyncio.gather(*tasks, return_exceptions=True)
            regex_res = results[0]
            llm_res = results[1]
            judge_res = results[2] if should_run_judge else None
            judge_verdict = judge_res if isinstance(judge_res, dict) else None

            regex_entities = regex_res if isinstance(regex_res, list) else []
            detectors_used = [self.regex_detector.name]
            is_degraded = False
            degraded_reason = None

            if isinstance(llm_res, list):
                llm_entities = llm_res
                detectors_used.append(detector.name)
            else:
                logger.warning("Erreur lors de l'appel LLM asynchrone (%s), bascule en mode dégradé.", llm_res)
                llm_entities = []
                is_degraded = True
                degraded_reason = str(llm_res)

            if not is_degraded:
                suspicious, reason = self._detect_suspicious_omission(text, llm_entities, [], regex_entities)
                if suspicious:
                    is_degraded = True
                    degraded_reason = reason
                    logger.warning("Alerte INJ-1 - %s", reason)

            merged_entities = self._merge_entities(regex_entities, llm_entities, [])
            return DetectionOutcome(
                entities=merged_entities,
                detectors_used=detectors_used,
                is_degraded=is_degraded,
                degraded_reason=degraded_reason,
                judge_verdict=judge_verdict,
            )

        detector = self._resolve_llm_detector(user_id)

        # Mode Hybride : vérification de disponibilité préalable
        is_avail = await asyncio.to_thread(detector.is_available)
        if not is_avail:
            logger.warning("LLM non disponible au démarrage de l'analyse, mode dégradé.")
            regex_entities, (ner_entities, ner_failure) = await asyncio.gather(
                asyncio.to_thread(self.regex_detector.detect, text),
                asyncio.to_thread(self._detect_ner, text),
            )
            detectors_used = [self.regex_detector.name]
            if ner_failure is None:
                detectors_used.append(self.ner_detector.name)
            return DetectionOutcome(
                entities=self._merge_entities(regex_entities, [], ner_entities),
                detectors_used=detectors_used,
                is_degraded=True,
                degraded_reason="Le service LLM est injoignable ou le modèle n'est pas installé dans Ollama.",
                judge_verdict={"est_suspect": False, "confiance": 0.0, "motif": "Juge non sollicité (LLM indisponible)", "statut": "Indisponible"},
            )

        # Exécution concurrente non-bloquante (Regex + LLM + NER + Juge FO3)
        regex_task = asyncio.to_thread(self.regex_detector.detect, text)
        llm_task = asyncio.to_thread(detector.detect, text)
        ner_task = asyncio.to_thread(self._detect_ner, text)
        tasks = [regex_task, llm_task, ner_task]

        judge_client = getattr(detector, "client", None)
        should_run_judge = enable_judge and (judge_client is not None or isinstance(detector, LlmDetector))
        if should_run_judge:
            judge = LlmJudge(client=judge_client)
            tasks.append(asyncio.to_thread(judge.evaluate, text))

        results = await asyncio.gather(*tasks, return_exceptions=True)
        regex_res = results[0]
        llm_res = results[1]
        ner_res = results[2]
        judge_res = results[3] if should_run_judge else None
        judge_verdict = judge_res if isinstance(judge_res, dict) else None

        regex_entities = regex_res if isinstance(regex_res, list) else []
        detectors_used = [self.regex_detector.name]
        is_degraded = False
        degraded_reason = None

        if isinstance(llm_res, list):
            llm_entities = llm_res
            detectors_used.append(detector.name)
        else:
            logger.warning("Erreur lors de l'appel LLM asynchrone (%s), bascule en mode dégradé.", llm_res)
            llm_entities = []
            is_degraded = True
            degraded_reason = str(llm_res)

        ner_entities, ner_failure = ner_res if isinstance(ner_res, tuple) else ([], str(ner_res))
        if ner_failure is None and self.ner_detector is not None:
            detectors_used.append(self.ner_detector.name)

        if not is_degraded:
            suspicious, reason = self._detect_suspicious_omission(text, llm_entities, ner_entities, regex_entities)
            if suspicious:
                is_degraded = True
                degraded_reason = reason
                logger.warning("Alerte INJ-1 - %s", reason)

        merged_entities = self._merge_entities(regex_entities, llm_entities, ner_entities)
        return DetectionOutcome(
            entities=merged_entities,
            detectors_used=detectors_used,
            is_degraded=is_degraded,
            degraded_reason=degraded_reason,
            judge_verdict=judge_verdict,
        )

    def _detect_suspicious_omission(
        self, text: str, llm_entities: list[PiiEntity], ner_entities: list[PiiEntity], regex_entities: list[PiiEntity]
    ) -> tuple[bool, str | None]:
        """
        Détecte une omission suspecte par le LLM (INJ-1).
        Compare la sortie du LLM avec les détecteurs indépendants (NER, regex, heuristiques de civilité).
        """
        if not llm_entities and ner_entities:
            return True, f"Suspicion d'omission LLM : {len(ner_entities)} entité(s) détectée(s) par le NER local mais 0 par le LLM."

        civility_pattern = re.compile(r"\b(M\.|Mme|Mlle|Monsieur|Madame|Docteur|Dr)\s+[A-ZÀ-ÖØ-ß][a-zà-öø-ÿ]+", re.UNICODE)
        matches = list(civility_pattern.finditer(text))
        if matches and not llm_entities:
            return True, f"Suspicion d'omission LLM : {len(matches)} civilité(s) détectée(s) dans le texte mais aucune entité retournée par le LLM."

        return False, None

    def _detect_ner(self, text: str) -> tuple[list[PiiEntity], str | None]:
        """
        Lance le détecteur NER, s'il est configuré et que son modèle est installé.

        Returns:
            Les entités détectées, et la raison pour laquelle le NER n'a pas servi (None s'il a
            servi). Une erreur du détecteur est rattrapée : elle ne doit pas priver le document
            des autres détections.
        """
        if self.ner_detector is None:
            return [], "Aucun détecteur NER n'est configuré."
        if not self.ner_detector.is_available():
            return [], (
                "Le modèle NER n'est pas installé "
                "(uv sync --project backend --extra ner, puis redémarrer le backend)."
            )
        try:
            return self.ner_detector.detect(text), None
        except Exception as e:
            logger.warning("Échec du détecteur NER (%s).", e)
            return [], str(e)

    def _ner_outcome(
        self, regex_entities: list[PiiEntity], ner_result: tuple[list[PiiEntity], str | None]
    ) -> DetectionOutcome:
        """Résultat de la méthode 'ner' : en mode dégradé, avec les seules regex, si le NER n'a
        pas pu servir."""
        ner_entities, ner_failure = ner_result
        detectors_used = [self.regex_detector.name]
        if ner_failure is None and self.ner_detector is not None:
            detectors_used.append(self.ner_detector.name)
        else:
            logger.warning("Détecteur NER indisponible, mode dégradé (Regex seul) : %s", ner_failure)
        return DetectionOutcome(
            entities=self._merge_entities(regex_entities, [], ner_entities),
            detectors_used=detectors_used,
            is_degraded=ner_failure is not None,
            degraded_reason=ner_failure,
        )

    def _merge_entities(
        self,
        regex_entities: list[PiiEntity],
        llm_entities: list[PiiEntity],
        ner_entities: list[PiiEntity] | None = None,
    ) -> list[PiiEntity]:
        """
        Arbitre les conflits entre les détections Regex, LLM et NER.
        Les motifs certifiés par Regex (NIR, IBAN, cartes...) priment sur les modèles.
        Pour les autres, la détection la plus longue ou la plus confiante l'emporte.
        Les détections du LLM sont examinées avant celles du NER : à étendue égale, le type
        proposé par le LLM est conservé.
        """
        kept: list[PiiEntity] = list(regex_entities)

        for candidate in [*llm_entities, *(ner_entities or [])]:
            # Vérifier les chevauchements avec les détections regex existantes
            overlaps = [e for e in kept if candidate.overlaps(e)]
            if not overlaps:
                kept.append(candidate)
            else:
                # Si un regex a trouvé un identifiant direct ou certifié (confiance 1.0), il est prioritaire
                has_direct_regex = any(
                    (e.pii_type.category() == PiiCategory.DIRECT or e.confidence >= 1.0)
                    and e.detector == self.regex_detector.name
                    for e in overlaps
                )
                if not has_direct_regex:
                    # Remplacement si le candidat couvre une zone plus large avec une bonne confiance
                    if all((candidate.end - candidate.start) > (e.end - e.start) for e in overlaps):
                        for o in overlaps:
                            kept.remove(o)
                        kept.append(candidate)

        # Tri chronologique selon la position de début dans le texte
        return sorted(kept, key=lambda e: (e.start, e.end))
