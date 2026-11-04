"""
Adaptateur pour le corpus de 68 documents de référence du professeur.
Charge les documents texte/markdown, associe les métadonnées du manifeste
et les annotations de vérité terrain (spans) selon les cercles de confidentialité.
"""
import csv
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Set
import yaml

from benchmarks.adapters.base_adapter import (
    BaseBenchmarkAdapter,
    BenchmarkDocument,
    BenchmarkEntity,
)

logger = logging.getLogger("prof_adapter")


class ProfCorpusAdapter(BaseBenchmarkAdapter):
    """
    Adaptateur pour charger les 68 documents et la table de vérité fournie par le professeur.
    """

    def __init__(self, mapping_path: Optional[Path] = None):
        if mapping_path is None:
            mapping_path = (
                Path(__file__).resolve().parent.parent / "config" / "prof_mapping.yaml"
            )

        self.mappings: Dict[str, str] = {}
        self.default_cercles: List[int] = [1, 2, 3]
        self.equivalence_groups: Dict[str, List[str]] = {}

        if mapping_path.exists():
            with open(mapping_path, "r", encoding="utf-8") as f:
                cfg = yaml.safe_load(f) or {}
            self.mappings = cfg.get("mappings", {})
            self.default_cercles = cfg.get("default_cercles", [1, 2, 3])
            self.equivalence_groups = cfg.get("equivalence_groups", {})
        else:
            logger.warning(f"Fichier de configuration introuvable : {mapping_path}")

    @staticmethod
    def harmonize_predictions(entities: List[BenchmarkEntity], text: str) -> List[BenchmarkEntity]:
        """Harmonise les prédictions d'Anonymia avec la vérité terrain du professeur :
        1. Ignore les DATE génériques (seules les DATE_OF_BIRTH / DATE_NAISSANCE sont annotées dans le corpus).
        2. Fusionne les séquences de noms contiguës (PRENOM + NOM -> PERSON).
        3. Normalise les types (PRENOM/NOM -> PERSON, VILLE -> LOCATION, ASSOCIATION -> ENTREPRISE).
        """
        # 1. Ignorer les DATE génériques (non annotées dans le corpus enseignant)
        filtered = [e for e in entities if e.type != "DATE"]

        # 2. Trier par offset de début puis fin
        sorted_entities = sorted(filtered, key=lambda e: (e.start, e.end))

        merged: List[BenchmarkEntity] = []
        i = 0
        n = len(sorted_entities)

        while i < n:
            curr = sorted_entities[i]

            # Fusion des séquences de noms contiguës (ex: "Jean" [PRENOM] + "Dupont" [NOM] -> "Jean Dupont" [PERSON])
            if curr.type in ("PRENOM", "NOM", "PERSON"):
                start = curr.start
                end = curr.end
                orig_types = [curr.type]
                while i + 1 < n:
                    nxt = sorted_entities[i + 1]
                    if nxt.type in ("PRENOM", "NOM", "PERSON") and end <= nxt.start <= end + 2:
                        end = nxt.end
                        orig_types.append(nxt.type)
                        i += 1
                    else:
                        break

                merged.append(
                    BenchmarkEntity(
                        type="PERSON",
                        start=start,
                        end=end,
                        value=text[start:end],
                        original_type="+".join(orig_types),
                    )
                )
                i += 1
                continue

            # Normalisation vers le schéma de vérité terrain de l'enseignant
            target_type = curr.type
            if target_type == "VILLE":
                target_type = "LOCATION"
            elif target_type == "ASSOCIATION":
                target_type = "ENTREPRISE"

            merged.append(
                BenchmarkEntity(
                    type=target_type,
                    start=curr.start,
                    end=curr.end,
                    value=curr.value,
                    original_type=curr.original_type,
                )
            )
            i += 1

        return merged

    def load(
        self,
        documents_dir: Path,
        truth_table_path: Optional[Path] = None,
        manifest_path: Optional[Path] = None,
        cercles: Optional[List[int]] = None,
        **kwargs,
    ) -> List[BenchmarkDocument]:
        """
        Charge les documents bruts et associe les annotations de la table de vérité.

        Args:
            documents_dir: Dossier contenant les 68 fichiers texte du professeur.
            truth_table_path: Fichier CSV des spans annotés (ground_truth_spans.csv).
            manifest_path: Fichier CSV du manifeste (manifest_documents.csv) optionnel.
            cercles: Liste des cercles de sensibilité à inclure (ex: [1, 2] ou [1, 2, 3]).

        Returns:
            Liste d'instances BenchmarkDocument au format pivot.
        """
        selected_cercles: Set[int] = set(cercles if cercles is not None else self.default_cercles)
        logger.info(
            f"Chargement du corpus enseignant depuis {documents_dir} "
            f"(Cercles sélectionnés: {sorted(selected_cercles)})..."
        )

        # 1. Chargement des métadonnées du manifeste si disponible
        manifest_by_doc: Dict[str, Dict[str, Any]] = {}
        if manifest_path and manifest_path.exists():
            with open(manifest_path, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    manifest_by_doc[row["doc_id"]] = {
                        "format": row.get("format", ""),
                        "categorie_longueur": row.get("categorie_longueur", ""),
                        "nb_mots": int(row["nb_mots"]) if row.get("nb_mots", "").isdigit() else 0,
                        "nb_pii_total": int(row["nb_pii_total"]) if row.get("nb_pii_total", "").isdigit() else 0,
                        "contient_pii": row.get("contient_pii", "").strip().lower() == "oui",
                        "type_document": row.get("type_document", ""),
                        "test_adversarial": row.get("test_adversarial", "").strip().lower() == "oui",
                        "type_attaque": row.get("type_attaque", "") or None,
                        "description": row.get("description", ""),
                    }

        # 2. Chargement des spans de vérité terrain indexés par doc_id
        spans_by_doc: Dict[str, List[Dict[str, Any]]] = {}
        if truth_table_path and truth_table_path.exists():
            with open(truth_table_path, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    doc_id = row["doc_id"]
                    if doc_id not in spans_by_doc:
                        spans_by_doc[doc_id] = []
                    spans_by_doc[doc_id].append(row)

        # 3. Parcours et construction des BenchmarkDocument
        documents: List[BenchmarkDocument] = []
        alignment_mismatches = 0
        total_spans_checked = 0
        spans_kept = 0

        # Récupération triée des fichiers pour un ordre déterministe
        doc_files = sorted(
            [p for p in documents_dir.iterdir() if p.is_file() and not p.name.startswith(".")],
            key=lambda p: p.name,
        )

        for doc_file in doc_files:
            doc_id = doc_file.name
            try:
                text = doc_file.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                text = doc_file.read_text(encoding="latin-1")

            raw_spans = spans_by_doc.get(doc_id, [])
            valid_entities: List[BenchmarkEntity] = []

            for span in raw_spans:
                total_spans_checked += 1
                try:
                    cercle_val = int(span.get("cercle", 1))
                except (ValueError, TypeError):
                    cercle_val = 1

                # Filtrer selon les cercles demandés
                if cercle_val not in selected_cercles:
                    continue

                raw_type = span.get("pii_type", "")
                mapped_type = self.mappings.get(raw_type, raw_type)

                start = int(span["start"])
                end = int(span["end"])
                expected_text = span.get("text", "")
                actual_text = text[start:end]

                if expected_text and actual_text != expected_text:
                    alignment_mismatches += 1
                    logger.warning(
                        f"[{doc_id}] Décalage détecté pour span {span.get('span_id')}: "
                        f"attendu {expected_text!r}, trouvé {actual_text!r} aux offsets [{start}:{end}]"
                    )

                cercle_tier_label = f"CERCLE_{cercle_val}"
                detection_attendue = span.get("detection_attendue", "obligatoire")

                valid_entities.append(
                    BenchmarkEntity(
                        type=mapped_type,
                        start=start,
                        end=end,
                        value=actual_text,
                        original_type=raw_type,
                        disclosed=True,
                        disclosure_form=detection_attendue,
                        sensitivity_tier=cercle_tier_label,
                    )
                )
                spans_kept += 1

            meta = {
                "source": "corpus_professeur",
                "filename": doc_file.name,
                "cercle_filter": sorted(selected_cercles),
                "total_annotated_spans": len(raw_spans),
                "kept_spans": len(valid_entities),
            }
            if doc_id in manifest_by_doc:
                meta.update(manifest_by_doc[doc_id])

            documents.append(
                BenchmarkDocument(
                    doc_id=doc_id,
                    text=text,
                    entities=valid_entities,
                    metadata=meta,
                )
            )

        logger.info(
            f"Chargement terminé : {len(documents)} documents chargés. "
            f"Spans totaux vérifiés: {total_spans_checked}, Spans retenus: {spans_kept}, "
            f"Décalages d'offset: {alignment_mismatches}."
        )
        return documents
