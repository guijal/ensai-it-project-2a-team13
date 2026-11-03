"""
Template d'adaptateur pour le corpus de 68 documents de référence du professeur.
À compléter par le collègue en charge de la table de vérité enseignant.
"""
import csv
import json
from pathlib import Path
from typing import Any, Dict, List

from benchmarks.adapters.base_adapter import (
    BaseBenchmarkAdapter,
    BenchmarkDocument,
    BenchmarkEntity,
)


class ProfCorpusAdapter(BaseBenchmarkAdapter):
    """
    Adaptateur pour charger les 68 documents et la table de vérité fournie par le professeur.
    """

    def load(
        self,
        documents_dir: Path,
        truth_table_path: Path,
        **kwargs,
    ) -> List[BenchmarkDocument]:
        """
        Charge les documents bruts et associe les annotations de la table de vérité.

        Args:
            documents_dir: Dossier contenant les 68 fichiers texte du professeur.
            truth_table_path: Fichier CSV ou JSON recensant les entités attendues.

        Returns:
            Liste d'instances BenchmarkDocument au format pivot.
        """
        # Exemple de structure attendue pour la table de vérité :
        # doc_id, pii_type, start, end, value
        documents: List[BenchmarkDocument] = []

        # TODO (Collègue) :
        # 1. Lire les fichiers textes dans documents_dir
        # 2. Charger les annotations depuis truth_table_path
        # 3. Créer pour chaque document une instance BenchmarkDocument avec sa liste de BenchmarkEntity

        return documents
