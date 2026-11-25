"""Pure entity merging, overlap arbitration, and INJ-1 omission detection helpers."""

import re

from src.business_object.pii_entity import PiiEntity
from src.business_object.pii_type import PiiCategory


def check_suspicious_omission(
    text: str, llm_entities: list[PiiEntity], ner_entities: list[PiiEntity]
) -> tuple[bool, str | None]:
    """Compare LLM output against local NER and civility heuristics (INJ-1).

    Flags silent LLM omission when strong local signals exist (either NER entities
    or explicit French civility + capitalized name patterns) while the LLM returned
    zero entities.
    """
    if not llm_entities and ner_entities:
        return (
            True,
            f"Suspicion d'omission LLM : {len(ner_entities)} entité(s) détectée(s) par le NER local mais 0 par le LLM.",
        )

    civility_pattern = re.compile(
        r"\b(M\.|Mme|Mlle|Monsieur|Madame|Docteur|Dr)\s+[A-ZÀ-ÖØ-ß][a-zà-öø-ÿ]+", re.UNICODE
    )
    matches = list(civility_pattern.finditer(text))
    if matches and not llm_entities:
        return (
            True,
            f"Suspicion d'omission LLM : {len(matches)} civilité(s) détectée(s) dans le texte mais aucune entité retournée par le LLM.",
        )

    return False, None


def arbitrate_entity_overlaps(
    regex_entities: list[PiiEntity],
    llm_entities: list[PiiEntity],
    ner_entities: list[PiiEntity] | None,
    regex_detector_name: str,
) -> list[PiiEntity]:
    """Arbitrate overlapping spans across Regex, LLM, and NER detectors.

    Direct regex identifiers (or confidence >= 1.0) take precedence over contextual
    detectors; otherwise the longer span wins.
    """
    kept: list[PiiEntity] = list(regex_entities)

    for candidate in [*llm_entities, *(ner_entities or [])]:
        overlaps = [e for e in kept if candidate.overlaps(e)]
        if not overlaps:
            kept.append(candidate)
        else:
            has_direct_regex = any(
                (e.pii_type.category() == PiiCategory.DIRECT or e.confidence >= 1.0)
                and e.detector == regex_detector_name
                for e in overlaps
            )
            if not has_direct_regex and all(
                (candidate.end - candidate.start) > (e.end - e.start) for e in overlaps
            ):
                for o in overlaps:
                    kept.remove(o)
                kept.append(candidate)

    return sorted(kept, key=lambda e: (e.start, e.end))
