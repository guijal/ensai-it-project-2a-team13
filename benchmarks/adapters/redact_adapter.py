"""
Adaptateur pour le benchmark REDACT.
Extrait les textes français (FR), applique le mapping vers les PiiType d'Anonymia,
filtre les types hors-scope et contrôle l'alignement des offsets.
"""
import json
import logging
from pathlib import Path
from typing import Dict, List, Optional
import yaml

from benchmarks.adapters.base_adapter import (
    BaseBenchmarkAdapter,
    BenchmarkDocument,
    BenchmarkEntity,
)

logger = logging.getLogger("redact_adapter")


class RedactAdapter(BaseBenchmarkAdapter):
    """Adaptateur du benchmark REDACT vers le format pivot."""

    def __init__(self, mapping_path: Optional[Path] = None):
        if mapping_path is None:
            mapping_path = (
                Path(__file__).resolve().parent.parent / "config" / "redact_mapping.yaml"
            )

        with open(mapping_path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)

        self.mappings: Dict[str, str] = cfg.get("mappings", {})
        self.excluded_types: set = set(cfg.get("excluded_redact_types", []))
        self.equivalence_groups: Dict[str, List[str]] = cfg.get("equivalence_groups", {})

    def load(
        self,
        source_path: Path,
        languages: Optional[List[str]] = None,
        only_disclosed: bool = False,
    ) -> List[BenchmarkDocument]:
        """
        Charge et convertit les enregistrements REDACT.
        
        Args:
            source_path: Chemin vers pii_benchmark_sample1000.json ou pii_benchmark_full.json
            languages: Liste des langues autorisées. Par défaut: ["FR"] (exclut FR_CA)
            only_disclosed: Ne conserver que les entités réelles avec disclosed=True
        """
        if languages is None:
            languages = ["FR"]

        logger.info(f"Chargement de REDACT depuis {source_path} (Langues: {languages})...")
        with open(source_path, "r", encoding="utf-8") as f:
            records = json.load(f)

        documents: List[BenchmarkDocument] = []
        alignment_mismatches = 0
        total_entities_checked = 0
        skipped_unpositioned = 0
        seen_doc_ids: Dict[str, int] = {}

        for rec in records:
            # 1. Filtre linguistique strict
            rec_lang = rec.get("axes", {}).get("language")
            if rec_lang not in languages:
                continue

            raw_doc_id = str(rec.get("record_id", rec.get("id", len(documents))))
            seen_count = seen_doc_ids.get(raw_doc_id, 0) + 1
            seen_doc_ids[raw_doc_id] = seen_count
            doc_id = raw_doc_id if seen_count == 1 else f"{raw_doc_id}_{seen_count}"
            text = rec.get("text", "")
            raw_entities = rec.get("entities", [])
            valid_entities: List[BenchmarkEntity] = []

            for ent in raw_entities:
                raw_type = ent.get("entity_type", "")

                # 2. Ignorer les types explicitement exclus
                if raw_type in self.excluded_types:
                    continue

                # 3. Vérifier la correspondance dans le mapping
                target_type = self.mappings.get(raw_type)
                if not target_type:
                    # Type non mappé et non exclu -> ignoré
                    continue

                # 4. Filtre optionnel sur disclosed
                is_disclosed = ent.get("disclosed", True)
                if only_disclosed and not is_disclosed:
                    continue

                start = ent.get("start")
                end = ent.get("end")
                if not isinstance(start, int) or not isinstance(end, int) or start < 0 or end <= start:
                    skipped_unpositioned += 1
                    continue

                expected_str = ent.get("entity_string", "")
                actual_str = text[start:end]

                total_entities_checked += 1
                if expected_str and actual_str != expected_str:
                    alignment_mismatches += 1

                valid_entities.append(
                    BenchmarkEntity(
                        type=target_type,
                        start=start,
                        end=end,
                        value=actual_str,
                        original_type=raw_type,
                        disclosed=is_disclosed,
                        disclosure_form=ent.get("disclosure_form", "complete"),
                        sensitivity_tier=ent.get("sensitivity_tier", "MEDIUM"),
                    )
                )

            documents.append(
                BenchmarkDocument(
                    doc_id=f"redact_{doc_id}",
                    text=text,
                    entities=valid_entities,
                    metadata={
                        "source": "REDACT",
                        "language": rec_lang,
                        "raw_entity_count": len(raw_entities),
                        "kept_entity_count": len(valid_entities),
                        "axes": rec.get("axes", {}),
                    },
                )
            )

        logger.info(
            f"Extraction terminée: {len(documents)} documents retenus. "
            f"Entités vérifiées: {total_entities_checked}, Décalages constatés: {alignment_mismatches}"
            + (f", Entités sans offset ignorées: {skipped_unpositioned}" if skipped_unpositioned else "")
        )
        return documents
