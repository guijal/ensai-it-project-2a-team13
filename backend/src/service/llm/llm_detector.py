"""
Détecteur de données personnelles par modèle de langage (F2), durci contre l'injection (F5).

Il couvre ce qu'aucune expression régulière ne sait reconnaître : noms, prénoms, adresses, villes,
fonctions, employeurs… Le traitement d'un document suit toujours le même chemin :

1. préfiltrage des motifs d'injection connus (InjectionPrefilter) ;
2. appel du modèle, document isolé entre deux balises, sortie contrainte par un schéma JSON
   (SystemPrompt, LlmClient) ;
3. lecture de la réponse, puis ancrage de chaque valeur citée dans le document : le modèle ne
   donne jamais de positions, il cite le texte, et c'est du code déterministe qui retrouve où il
   se trouve. Une citation absente du document est une invention, et elle est rejetée ;
4. contrôle de cohérence des entités obtenues (OutputValidator).

Le détecteur échoue bruyamment : si le modèle est injoignable ou répond n'importe quoi, detect()
lève une LlmError au lieu de renvoyer une liste vide. Une liste vide signifierait « aucune donnée
personnelle », et le document partirait non caviardé. C'est à la couche service de rattraper
l'erreur et de poursuivre avec les expressions régulières seules (mode dégradé, F2).
"""

import json
import logging
import math
import re
import time
import unicodedata
from dataclasses import dataclass

from src.business_object.pii_entity import PiiEntity
from src.business_object.pii_type import PiiType
from src.service.base_detector import PiiDetector
from src.service.llm.injection_prefilter import InjectionPrefilter
from src.service.llm.llm_client import LlmClient, LlmError, LlmResponseError
from src.service.llm.output_validator import OutputValidator
from src.service.llm.system_prompt import RESPONSE_SCHEMA, SystemPrompt

logger = logging.getLogger(__name__)

# Taille maximale d'un fragment envoyé au modèle. Un petit modèle relève moins bien les données
# d'un long texte : au-delà, le document est découpé à des frontières naturelles.
DEFAULT_MAX_CHUNK_CHARS = 4000

# Un modèle de langage n'apporte jamais de preuve formelle, contrairement à une clé de contrôle :
# sa confiance reste sous 1.0, pour qu'une détection vérifiée par un validateur l'emporte toujours.
DEFAULT_MAX_CONFIDENCE = 0.95

# Confiance prêtée à une valeur que le modèle cite sans indiquer sa certitude.
DEFAULT_CLAIM_CONFIDENCE = 0.8

# Une valeur retrouvée seulement aux espaces, à la casse ou à l'apostrophe près a été recopiée
# imparfaitement : la confiance est réduite d'autant.
APPROXIMATE_MATCH_FACTOR = 0.8

# Au-delà, la réponse est tronquée : un document légitime n'en contient pas autant par fragment.
MAX_CLAIMS_PER_CHUNK = 200

_THINKING = re.compile(
    r"<(?:think|thought|reasoning)>.*?</(?:think|thought|reasoning)>"
    r"|<(?:think|thought|reasoning)>.*?(?=(?:```[a-zA-Z]*\s*)?\{)",
    re.DOTALL | re.IGNORECASE,
)
_SEPARATORS = "\\s\\-‐‑‒–—"
_APOSTROPHES = "'’ʼ‘`´"
_QUOTES_AND_PUNCTUATION = " \t\r\n\"'«»“”‘’,;:"


@dataclass(frozen=True)
class Claim:
    """Ce que le modèle affirme : tel passage du document est une donnée de tel type."""

    pii_type: PiiType
    value: str
    confidence: float


class LlmDetector(PiiDetector):
    """
    Détecteur de PII fondé sur un modèle de langage, implémentant l'interface PiiDetector.

    Comme RegexDetector, detect() est synchrone. L'appel au modèle prend plusieurs secondes : la
    couche service doit l'exécuter hors de la boucle d'événements pour ne pas bloquer FastAPI,
    ce qui lui permet aussi de lancer les détecteurs en parallèle :

        await asyncio.gather(*(asyncio.to_thread(d.detect, text) for d in detecteurs))

    L'instance ne garde aucun état d'un appel à l'autre : elle peut traiter plusieurs documents
    en même temps. Ne pas décorer detect() avec @log, qui journaliserait le document.
    """

    def __init__(
        self,
        client: LlmClient | None = None,
        prompt: SystemPrompt | None = None,
        prefilter: InjectionPrefilter | None = None,
        validator: OutputValidator | None = None,
        *,
        max_chunk_chars: int = DEFAULT_MAX_CHUNK_CHARS,
        max_confidence: float = DEFAULT_MAX_CONFIDENCE,
    ) -> None:
        """
        Args:
            client: Client du modèle. Par défaut, configuré par les variables LLM_*.
            prompt: Constructeur des messages envoyés au modèle.
            prefilter: Préfiltre des tentatives d'injection.
            validator: Contrôle de cohérence des entités.
            max_chunk_chars: Taille maximale d'un fragment envoyé au modèle.
            max_confidence: Plafond de la confiance attribuée à une entité.
        """
        super().__init__(name="LlmDetector")
        if max_chunk_chars < 100:
            raise ValueError("Un fragment doit pouvoir contenir au moins 100 caractères")
        self._client = client if client is not None else LlmClient.from_env()
        self._prompt = prompt if prompt is not None else SystemPrompt()
        self._prefilter = prefilter if prefilter is not None else InjectionPrefilter()
        self._validator = validator if validator is not None else OutputValidator()
        self._max_chunk_chars = max_chunk_chars
        self._max_confidence = max_confidence

    @property
    def client(self) -> LlmClient:
        """Client HTTP utilisé pour interroger le modèle."""
        return self._client

    def set_client(self, client: LlmClient) -> None:
        """Met à jour dynamiquement le client HTTP du modèle."""
        self._client = client

    def is_available(self) -> bool:
        """
        Indique si le modèle répond. Faux quand il est éteint ou injoignable : la couche service
        passe alors en mode dégradé, sans attendre l'échec d'un appel.
        """
        return self._client.is_available()

    def detect(self, text: str) -> list[PiiEntity]:
        """
        Détecte les données personnelles à format libre présentes dans le texte.

        Args:
            text: Le document à analyser.

        Returns:
            Les entités détectées, sans chevauchement, triées par position.

        Raises:
            LlmUnavailableError: le modèle est injoignable, trop lent ou refuse la requête.
            LlmResponseError: la réponse du modèle est inexploitable.
        """
        if not text.strip():
            return []
        started = time.perf_counter()
        chunks = split_into_chunks(text, self._max_chunk_chars)
        MAX_CHUNKS_PER_DOCUMENT = 25
        if len(chunks) > MAX_CHUNKS_PER_DOCUMENT:
            raise LlmError(
                f"Document trop volumineux pour l'inférence LLM ({len(chunks)} fragments > {MAX_CHUNKS_PER_DOCUMENT} max). "
                "Veuillez fragmenter le document ou utiliser le mode Regex (ER2-4)."
            )
        claims: list[Claim] = []
        suspected_rules: set[str] = set()
        for chunk in chunks:
            if not chunk.strip():
                continue
            rules = self._prefilter.matched_rules(chunk)
            suspected_rules.update(rules)
            answer = self._client.complete(
                self._prompt.system,
                self._prompt.build(chunk, injection_suspected=bool(rules)),
                json_schema=RESPONSE_SCHEMA,
            )
            claims.extend(parse_claims(answer))
        if suspected_rules:
            logger.warning("Tentative d'injection suspectée : %s", sorted(suspected_rules))

        located, not_found = self._anchor(text, claims)
        entities = resolve_overlaps(self._validator.keep_valid(text, located))
        logger.info(
            "Détection LLM : %d fragment(s), %d valeur(s) citée(s), %d introuvable(s), "
            "%d entité(s) retenue(s) en %.0f ms",
            len(chunks),
            len(claims),
            not_found,
            len(entities),
            (time.perf_counter() - started) * 1000,
        )
        return entities

    def _anchor(self, text: str, claims: list[Claim]) -> tuple[list[PiiEntity], int]:
        """
        Transforme les valeurs citées par le modèle en entités positionnées dans le document.

        Chaque valeur est cherchée dans tout le document, et pas seulement dans le fragment où le
        modèle l'a vue : une personne nommée en première page l'est aussi en dernière.

        Returns:
            Les entités, et le nombre de valeurs introuvables.
        """
        # Deduplicate repeated claims across chunks by keeping the highest confidence per (type, value)
        best: dict[tuple[PiiType, str], float] = {}
        for claim in claims:
            key = (claim.pii_type, claim.value)
            best[key] = max(best.get(key, 0.0), claim.confidence)

        entities: list[PiiEntity] = []
        not_found = 0
        for (pii_type, value), confidence in best.items():
            # Anchor each quoted string across the entire document to catch repeated occurrences
            positions = self._locate(text, value)
            if not positions:
                not_found += 1
                continue
            for start, end, exact in positions:
                # Penalize approximate matches (punctuation/spacing drift) relative to exact quotes
                score = confidence if exact else confidence * APPROXIMATE_MATCH_FACTOR
                entities.append(
                    PiiEntity(
                        start=start,
                        end=end,
                        pii_type=pii_type,
                        confidence=round(min(score, self._max_confidence), 4),
                        detector=self.name,
                    )
                )
        return entities, not_found

    def _locate(self, text: str, value: str) -> list[tuple[int, int, bool]]:
        """
        Retrouve toutes les occurrences d'une valeur dans le document.

        La recherche est d'abord exacte. Si elle échoue, elle tolère ce qu'un modèle altère en
        recopiant : la casse, les espaces, les tirets et la forme des apostrophes. Dans les deux
        cas, une occurrence doit former des mots entiers : « Martin » n'est pas cherché dans
        « Martinez ».

        Returns:
            Des triplets (début, fin, exacte), vides si la valeur n'est pas dans le document.
        """
        exact = _whole_words(re.escape(value)).finditer(text)
        positions = [(match.start(), match.end(), True) for match in exact]
        if positions:
            return positions
        approximate = _whole_words(_tolerant_pattern(value), re.IGNORECASE).finditer(text)
        return [(match.start(), match.end(), False) for match in approximate]


def split_into_chunks(text: str, max_chars: int) -> list[str]:
    """
    Découpe un texte en fragments d'au plus max_chars caractères.

    La coupure se fait de préférence entre deux paragraphes, puis entre deux lignes, deux phrases
    ou deux mots ; au milieu d'un mot seulement si la seconde moitié du fragment ne contient aucune
    espace. La concaténation des fragments redonne le texte.
    """
    chunks: list[str] = []
    start = 0
    while len(text) - start > max_chars:
        window_end = start + max_chars
        cut = -1
        for separator in ("\n\n", "\n", ". ", " "):
            position = text.rfind(separator, start + max_chars // 2, window_end)
            if position != -1:
                cut = position + len(separator)
                break
        if cut == -1:
            cut = window_end
        chunks.append(text[start:cut])
        start = cut
    chunks.append(text[start:])
    return chunks


def parse_claims(answer: str) -> list[Claim]:
    """
    Lit la réponse du modèle et en extrait les valeurs citées.

    La lecture est tolérante sur la forme (bloc de code Markdown, raisonnement entre balises
    <think>, texte autour de l'objet JSON) mais stricte sur le fond : un élément mal formé ou d'un
    type inconnu est ignoré, sans compromettre les autres.

    Raises:
        LlmResponseError: la réponse ne contient pas d'objet JSON avec une liste « entities ».
    """
    cleaned = _THINKING.sub("", answer)
    start = cleaned.find("{")
    if start == -1:
        raise LlmResponseError("La réponse ne contient aucun objet JSON")
    try:
        data, _ = json.JSONDecoder().raw_decode(cleaned, start)
    except json.JSONDecodeError as exc:
        raise LlmResponseError("La réponse n'est pas un JSON valide") from exc
    items = data.get("entities") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise LlmResponseError("La réponse ne contient pas de liste « entities »")
    if len(items) > MAX_CLAIMS_PER_CHUNK:
        logger.warning(
            "Réponse limitée à %d valeurs sur %d proposées", MAX_CLAIMS_PER_CHUNK, len(items)
        )
    claims = [_to_claim(item) for item in items[:MAX_CLAIMS_PER_CHUNK]]
    return [claim for claim in claims if claim is not None]


def resolve_overlaps(entities: list[PiiEntity]) -> list[PiiEntity]:
    """
    Ne garde que des entités disjointes.

    En cas de chevauchement, la plus longue l'emporte (une adresse plutôt que la ville qu'elle
    contient), puis la plus sûre ; le type départage les derniers ex æquo, pour que le résultat
    ne dépende jamais de l'ordre de la réponse du modèle.
    """
    ranked = sorted(
        entities,
        key=lambda e: (-(e.end - e.start), -e.confidence, e.start, e.pii_type.value),
    )
    kept: list[PiiEntity] = []
    for entity in ranked:
        if not any(entity.overlaps(other) for other in kept):
            kept.append(entity)
    return sorted(kept, key=lambda e: (e.start, e.end))


def _to_claim(item: object) -> Claim | None:
    """Convertit un élément de la liste « entities », ou None s'il est inexploitable."""
    if not isinstance(item, dict):
        return None
    pii_type = _to_pii_type(item.get("type"))
    value = item.get("text")
    if pii_type is None or not isinstance(value, str):
        return None
    value = value.strip(_QUOTES_AND_PUNCTUATION)
    if not any(char.isalnum() for char in value):
        return None
    return Claim(pii_type=pii_type, value=value, confidence=_to_confidence(item.get("confidence")))


def _to_pii_type(raw: object) -> PiiType | None:
    """Reconnaît un type, même mal casé ou accentué (« Prénom ») quand le schéma n'a pas été
    appliqué par le serveur."""
    if not isinstance(raw, str):
        return None
    decomposed = unicodedata.normalize("NFKD", raw.strip())
    label = "".join(char for char in decomposed if not unicodedata.combining(char))
    try:
        return PiiType(re.sub(r"[\s-]+", "_", label).upper())
    except ValueError:
        return None


def _to_confidence(raw: object) -> float:
    """Ramène la confiance annoncée dans [0, 1] ; valeur par défaut si elle est absente."""
    if isinstance(raw, bool) or not isinstance(raw, int | float) or math.isnan(raw):
        return DEFAULT_CLAIM_CONFIDENCE
    return min(max(float(raw), 0.0), 1.0)


def _whole_words(pattern: str, flags: int = 0) -> re.Pattern[str]:
    """Interdit qu'une occurrence commence ou finisse au milieu d'un mot."""
    return re.compile(rf"(?<!\w){pattern}(?!\w)", flags)


def _tolerant_pattern(value: str) -> str:
    """Motif qui accepte toute variante d'espaces, de tirets et d'apostrophes de la valeur."""
    words = [word for word in re.split(f"[{_SEPARATORS}]+", value) if word]
    apostrophe_class = f"[{re.escape(_APOSTROPHES)}]"
    escaped = [
        "".join(apostrophe_class if char in _APOSTROPHES else re.escape(char) for char in word)
        for word in words
    ]
    return f"[{_SEPARATORS}]+".join(escaped)
