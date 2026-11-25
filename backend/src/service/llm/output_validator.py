"""
Vérification de la sortie du modèle (F5, troisième couche).

Le modèle ne fournit jamais de positions : il cite le texte, et LlmDetector retrouve ces citations
dans le document. Une citation introuvable y est déjà écartée comme une invention. Ce validateur
contrôle ensuite chaque entité obtenue, sans rien supposer de la façon dont elle a été produite :
- la position est valide dans le document ;
- le type fait partie de ceux confiés au modèle : un IBAN annoncé par le modèle échapperait au
  validateur de clé de contrôle des expressions régulières ;
- le passage a une longueur plausible pour son type : un modèle détourné qui désignerait un
  paragraphe entier comme un « nom » ferait caviarder tout le paragraphe ;
- le passage n'est pas un mot qui n'identifie personne (civilité, article), dont chaque
  occurrence dans le document serait sinon caviardée.

Les rejets sont journalisés par motif et par nombre, jamais par contenu.
"""

import logging
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable

from src.business_object.pii_entity import PiiEntity
from src.business_object.pii_type import PiiType
from src.service.llm.system_prompt import LLM_PII_TYPES

logger = logging.getLogger(__name__)

MIN_SPAN_LENGTH = 2

# Longueur maximale, en caractères, d'un passage de chaque type. Les plafonds sont larges : ils
# n'écartent que ce qui ne peut manifestement pas être une seule donnée.
MAX_SPAN_LENGTH: dict[PiiType, int] = {
    PiiType.PRENOM: 40,
    PiiType.NOM: 60,
    PiiType.PSEUDO: 40,
    PiiType.NATIONALITE: 40,
    PiiType.VILLE: 60,
    PiiType.DATE: 40,
    PiiType.DATE_NAISSANCE: 40,
    PiiType.POSTE: 100,
    PiiType.ENTREPRISE: 100,
    PiiType.ASSOCIATION: 120,
    PiiType.ADRESSE_POSTALE: 200,
    PiiType.AUTRE_IDENTIFIANT: 250,
}

# Civilités, articles, prépositions et pronoms : ils n'identifient personne.
NON_IDENTIFYING_WORDS = frozenset(
    {
        "m", "mr", "mme", "mlle", "monsieur", "madame", "mademoiselle", "messieurs", "mesdames",
        "dr", "docteur", "pr", "professeur", "me", "maitre",
        "le", "la", "les", "l", "un", "une", "des", "de", "du", "d",
        "a", "au", "aux", "en", "et", "ou", "par", "pour", "sur", "avec", "chez",
        "je", "tu", "il", "elle", "on", "nous", "vous", "ils", "elles",
        "mon", "ma", "mes", "ton", "ta", "tes", "son", "sa", "ses", "ce", "cet", "cette", "ces",
    }
)  # fmt: skip


def _canonical_word(span: str) -> str:
    """Forme canonique d'un passage court : sans accents, sans point final, en minuscules."""
    decomposed = unicodedata.normalize("NFKD", span.strip().rstrip("."))
    return "".join(char for char in decomposed if not unicodedata.combining(char)).casefold()


class OutputValidator:
    """Ne laisse passer que les entités cohérentes avec le document analysé."""

    def __init__(self, allowed_types: Iterable[PiiType] = LLM_PII_TYPES) -> None:
        """
        Args:
            allowed_types: Types que le détecteur est autorisé à produire.
        """
        self._allowed_types = frozenset(allowed_types)

    def keep_valid(self, text: str, raw: list[PiiEntity]) -> list[PiiEntity]:
        """
        Filtre les entités produites à partir de la réponse du modèle.

        Args:
            text: Le document d'origine, sur lequel portent les positions.
            raw: Les entités à contrôler.

        Returns:
            Les entités valides, sans doublon, dans leur ordre d'arrivée.
        """
        kept: list[PiiEntity] = []
        seen: set[tuple[int, int, PiiType]] = set()
        rejected: Counter[str] = Counter()
        for entity in raw:
            reason = self._rejection_reason(text, entity)
            if reason is not None:
                rejected[reason] += 1
                continue
            key = (entity.start, entity.end, entity.pii_type)
            if key not in seen:
                seen.add(key)
                kept.append(entity)
        if rejected:
            logger.info(
                "Validation de sortie : %d entité(s) rejetée(s) %s",
                rejected.total(),
                dict(rejected),
            )
        return kept

    def check_potential_omissions(self, text: str, kept_entities: list[PiiEntity]) -> list[str]:
        """Détecte d'éventuelles omissions suspectes dans la sortie validée (INJ-1)."""
        warnings: list[str] = []
        civility_pattern = re.compile(
            r"\b(M\.|Mme|Mlle|Monsieur|Madame|Docteur|Dr)\s+([A-ZÀ-ÖØ-ß][a-zà-öø-ÿ]+)",
            re.UNICODE,
        )
        for match in civility_pattern.finditer(text):
            start, end = match.span()
            covered = any(
                (e.start <= start and e.end >= end) or (start <= e.start < end)
                for e in kept_entities
            )
            if not covered:
                warnings.append(
                    f"Civilité et nom potentiel '{match.group()}' non détectés par le modèle."
                )
        return warnings

    def _rejection_reason(self, text: str, entity: PiiEntity) -> str | None:
        """Motif du rejet d'une entité, ou None si elle est valide."""
        if not entity.matches(text):
            return "position_invalide"
        if entity.pii_type not in self._allowed_types:
            return "type_non_autorise"
        if not 0.0 <= entity.confidence <= 1.0:
            return "confiance_hors_bornes"
        span = entity.get_text(text)
        if len(span) < MIN_SPAN_LENGTH:
            return "trop_court"
        if len(span) > MAX_SPAN_LENGTH.get(entity.pii_type, 200):
            return "trop_long"
        if not any(char.isalnum() for char in span):
            return "sans_caractere_alphanumerique"
        if _canonical_word(span) in NON_IDENTIFYING_WORDS:
            return "mot_non_identifiant"
        return None
