"""Tests unitaires pour le module de benchmark REDACT et le Scorer."""
from benchmarks.adapters.base_adapter import BenchmarkDocument, BenchmarkEntity
from benchmarks.scorer import BenchmarkScorer


def test_scorer_exact_and_partial_matching():
    scorer = BenchmarkScorer(
        equivalence_groups={
            "ENTREPRISE": ["ENTREPRISE", "ASSOCIATION"],
        }
    )

    gold = [
        BenchmarkDocument(
            doc_id="doc1",
            text="Mon email est contact@anonymia.fr chez TechCorp.",
            entities=[
                BenchmarkEntity(type="EMAIL", start=13, end=32, value="contact@anonymia.fr"),
                BenchmarkEntity(type="ENTREPRISE", start=38, end=46, value="TechCorp"),
            ],
        )
    ]

    # Prédictions : EMAIL exact, et ASSOCIATION chevauchant TechCorp
    pred = [
        BenchmarkDocument(
            doc_id="doc1",
            text="Mon email est contact@anonymia.fr chez TechCorp.",
            entities=[
                BenchmarkEntity(type="EMAIL", start=13, end=32, value="contact@anonymia.fr"),
                BenchmarkEntity(type="ASSOCIATION", start=38, end=46, value="TechCorp"),
            ],
        )
    ]

    # En mode exact : EMAIL matche. ASSOCIATION matche grâce aux groupes d'équivalence
    res_exact = scorer.evaluate(gold, pred, mode="exact")
    assert res_exact["global"]["tp"] == 2
    assert res_exact["global"]["fp"] == 0
    assert res_exact["global"]["fn"] == 0
    assert res_exact["global"]["f1"] == 1.0


def test_scorer_partial_overlap():
    scorer = BenchmarkScorer()

    gold = [
        BenchmarkDocument(
            doc_id="doc1",
            text="Appelez le 0601020304.",
            entities=[
                BenchmarkEntity(type="TELEPHONE", start=11, end=21, value="0601020304"),
            ],
        )
    ]

    # Prédiction qui déborde un peu
    pred = [
        BenchmarkDocument(
            doc_id="doc1",
            text="Appelez le 0601020304.",
            entities=[
                BenchmarkEntity(type="TELEPHONE", start=11, end=22, value="0601020304."),
            ],
        )
    ]

    # En mode exact : échec
    res_exact = scorer.evaluate(gold, pred, mode="exact")
    assert res_exact["global"]["tp"] == 0
    assert res_exact["global"]["fp"] == 1
    assert res_exact["global"]["fn"] == 1

    # En mode partial : succès
    res_partial = scorer.evaluate(gold, pred, mode="partial")
    assert res_partial["global"]["tp"] == 1
    assert res_partial["global"]["fp"] == 0
    assert res_partial["global"]["fn"] == 0
    assert res_partial["global"]["f1"] == 1.0
