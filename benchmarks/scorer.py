"""
Moteur d'évaluation PII (Scorer) pour Anonymia.
Implémente les modes Exact, Partial et Fuzzy (IoU >= 0.5),
calcule Precision, Recall, F1, F2 (micro et par type)
et fournit les analyses stratifiées (sensitivity_tier, disclosure_form).
"""
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from benchmarks.adapters.base_adapter import BenchmarkDocument, BenchmarkEntity


def compute_metrics(tp: int, fp: int, fn: int) -> Dict[str, Any]:
    """Calcule Precision, Recall, F1 et F2 avec gestion des divisions par zéro."""
    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * prec * rec) / (prec + rec) if (prec + rec) > 0 else 0.0
    f2 = (5 * prec * rec) / (4 * prec + rec) if (4 * prec + rec) > 0 else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1": round(f1, 4),
        "f2": round(f2, 4),
    }


class BenchmarkScorer:
    """Moteur d'évaluation multi-critères."""

    def __init__(self, equivalence_groups: Optional[Dict[str, List[str]]] = None):
        self.equivalence_groups = equivalence_groups or {}

    def is_type_compatible(self, pred_type: str, gold_type: str) -> bool:
        """Vérifie si les types sont compatibles (identité ou équivalence autorisée)."""
        if pred_type == gold_type:
            return True

        # Vérification dans les groupes d'équivalence
        for _, group in self.equivalence_groups.items():
            if pred_type in group and gold_type in group:
                return True

        return False

    def is_match(
        self,
        pred: BenchmarkEntity,
        gold: BenchmarkEntity,
        mode: str = "partial",
        iou_threshold: float = 0.5,
    ) -> bool:
        """Vérifie si une prédiction correspond à une vérité terrain selon le mode."""
        if not self.is_type_compatible(pred.type, gold.type):
            return False

        if mode == "exact":
            return pred.start == gold.start and pred.end == gold.end
        elif mode == "partial":
            return pred.overlaps(gold)
        elif mode == "fuzzy":
            return pred.iou(gold) >= iou_threshold
        else:
            raise ValueError(f"Mode de matching invalide: {mode}")

    def evaluate(
        self,
        gold_docs: List[BenchmarkDocument],
        pred_docs: List[BenchmarkDocument],
        mode: str = "partial",
        iou_threshold: float = 0.5,
    ) -> Dict[str, Any]:
        """
        Exécute l'évaluation complète d'un ensemble de prédictions face à la vérité terrain.
        Utilise un algorithme d'appariement 1-à-1 glouton optimal.
        """
        preds_by_doc: Dict[str, List[BenchmarkEntity]] = {
            doc.doc_id: doc.entities for doc in pred_docs
        }

        # Compteurs globaux et par type
        total_tp, total_fp, total_fn = 0, 0, 0
        type_counts = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})

        # Compteurs stratifiés (Rappels par niveau et forme)
        tier_counts = defaultdict(lambda: {"total": 0, "detected": 0})
        form_counts = defaultdict(lambda: {"total": 0, "detected": 0})

        for gold_doc in gold_docs:
            gold_entities = gold_doc.entities
            pred_entities = preds_by_doc.get(gold_doc.doc_id, [])

            matched_gold_indices: Set[int] = set()
            matched_pred_indices: Set[int] = set()

            # 1. Recherche des Vrais Positifs (TP)
            for p_idx, pred in enumerate(pred_entities):
                for g_idx, gold in enumerate(gold_entities):
                    if g_idx in matched_gold_indices:
                        continue

                    if self.is_match(pred, gold, mode=mode, iou_threshold=iou_threshold):
                        matched_gold_indices.add(g_idx)
                        matched_pred_indices.add(p_idx)

                        target_key = gold.type
                        type_counts[target_key]["tp"] += 1
                        total_tp += 1
                        break

            # 2. Faux Positifs (FP)
            for p_idx, pred in enumerate(pred_entities):
                if p_idx not in matched_pred_indices:
                    type_counts[pred.type]["fp"] += 1
                    total_fp += 1

            # 3. Faux Négatifs (FN)
            for g_idx, gold in enumerate(gold_entities):
                tier_counts[gold.sensitivity_tier]["total"] += 1
                form_counts[gold.disclosure_form]["total"] += 1

                if g_idx in matched_gold_indices:
                    tier_counts[gold.sensitivity_tier]["detected"] += 1
                    form_counts[gold.disclosure_form]["detected"] += 1
                else:
                    type_counts[gold.type]["fn"] += 1
                    total_fn += 1

        # Synthèse globale
        global_metrics = compute_metrics(total_tp, total_fp, total_fn)

        # Synthèse par type
        per_type_metrics = {
            t: compute_metrics(c["tp"], c["fp"], c["fn"])
            for t, c in sorted(type_counts.items())
        }

        # Stratification Rappel par tier
        stratified_tiers = {}
        for tier, counts in tier_counts.items():
            tot = counts["total"]
            det = counts["detected"]
            stratified_tiers[tier] = {
                "total": tot,
                "detected": det,
                "recall": round(det / tot, 4) if tot > 0 else 0.0,
            }

        # Stratification Rappel par forme
        stratified_forms = {}
        for form, counts in form_counts.items():
            tot = counts["total"]
            det = counts["detected"]
            stratified_forms[form] = {
                "total": tot,
                "detected": det,
                "recall": round(det / tot, 4) if tot > 0 else 0.0,
            }

        return {
            "mode": mode,
            "total_documents": len(gold_docs),
            "global": global_metrics,
            "per_type": per_type_metrics,
            "stratified_by_sensitivity": stratified_tiers,
            "stratified_by_disclosure_form": stratified_forms,
        }
