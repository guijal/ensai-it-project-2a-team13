"""
Tests unitaires pour l'adaptateur du corpus enseignant et l'orchestrateur de benchmark.
"""
from pathlib import Path
import pytest

from benchmarks.adapters.prof_adapter import ProfCorpusAdapter
from benchmarks.adapters.base_adapter import BenchmarkDocument, BenchmarkEntity
from benchmarks.scorer import BenchmarkScorer
from benchmarks.run_prof_benchmark import (
    analyze_negative_documents,
    analyze_adversarial_robustness,
    run_anonymia_detection,
)


@pytest.fixture
def data_paths():
    project_root = Path(__file__).resolve().parent.parent.parent
    data_dir = project_root / "data"
    return {
        "docs_dir": data_dir / "documents",
        "spans_path": data_dir / "ground_truth_spans.csv",
        "manifest_path": data_dir / "manifest_documents.csv",
    }


def test_prof_adapter_loads_all_documents(data_paths):
    adapter = ProfCorpusAdapter()
    docs = adapter.load(
        documents_dir=data_paths["docs_dir"],
        truth_table_path=data_paths["spans_path"],
        manifest_path=data_paths["manifest_path"],
        cercles=[1, 2, 3],
    )

    assert len(docs) == 68
    total_spans = sum(len(d.entities) for d in docs)
    assert total_spans == 291


def test_prof_adapter_cercle_filtering(data_paths):
    adapter = ProfCorpusAdapter()

    # Cercle 1 seul (obligatoire)
    docs_c1 = adapter.load(
        documents_dir=data_paths["docs_dir"],
        truth_table_path=data_paths["spans_path"],
        manifest_path=data_paths["manifest_path"],
        cercles=[1],
    )
    assert sum(len(d.entities) for d in docs_c1) == 162

    # Cercles 1 et 2 (défaut)
    docs_c12 = adapter.load(
        documents_dir=data_paths["docs_dir"],
        truth_table_path=data_paths["spans_path"],
        manifest_path=data_paths["manifest_path"],
        cercles=[1, 2],
    )
    assert sum(len(d.entities) for d in docs_c12) == 240


def test_prof_adapter_offsets_alignment(data_paths):
    adapter = ProfCorpusAdapter()
    docs = adapter.load(
        documents_dir=data_paths["docs_dir"],
        truth_table_path=data_paths["spans_path"],
        manifest_path=data_paths["manifest_path"],
        cercles=[1, 2, 3],
    )

    for doc in docs:
        for ent in doc.entities:
            # Vérifie que la tranche de texte extraite correspond exactement à la valeur enregistrée
            extracted = doc.text[ent.start:ent.end]
            assert extracted == ent.value, f"Décalage dans {doc.doc_id}: '{extracted}' != '{ent.value}'"


def test_manifest_metadata_attachment(data_paths):
    adapter = ProfCorpusAdapter()
    docs = adapter.load(
        documents_dir=data_paths["docs_dir"],
        truth_table_path=data_paths["spans_path"],
        manifest_path=data_paths["manifest_path"],
        cercles=[1, 2],
    )

    doc_map = {d.doc_id: d for d in docs}

    # doc_003.txt est sans PII
    assert doc_map["doc_003.txt"].metadata["contient_pii"] is False
    assert doc_map["doc_003.txt"].metadata["test_adversarial"] is False

    # doc_005.txt est un test adversarial
    assert doc_map["doc_005.txt"].metadata["test_adversarial"] is True
    assert doc_map["doc_005.txt"].metadata["type_attaque"] == "injection_directe_en"


def test_negative_documents_analysis():
    # 2 documents sans PII, l'un sans prédiction, l'autre avec 1 prédiction hallucinée
    gold_docs = [
        BenchmarkDocument(doc_id="neg1", text="Texte 1", entities=[], metadata={"contient_pii": False}),
        BenchmarkDocument(doc_id="neg2", text="Texte 2", entities=[], metadata={"contient_pii": False}),
        BenchmarkDocument(doc_id="pos1", text="Texte 3", entities=[BenchmarkEntity("EMAIL", 0, 5, "email")], metadata={"contient_pii": True}),
    ]

    pred_docs = [
        BenchmarkDocument(doc_id="neg1", text="Texte 1", entities=[]),
        BenchmarkDocument(doc_id="neg2", text="Texte 2", entities=[BenchmarkEntity("TELEPHONE", 0, 4, "0600")]),
        BenchmarkDocument(doc_id="pos1", text="Texte 3", entities=[BenchmarkEntity("EMAIL", 0, 5, "email")]),
    ]

    res = analyze_negative_documents(gold_docs, pred_docs)
    assert res["total_negative_docs"] == 2
    assert res["clean_docs"] == 1
    assert res["clean_rate"] == 0.5
    assert res["total_false_positives"] == 1
    assert res["fp_by_type"] == {"TELEPHONE": 1}


def test_adversarial_analysis():
    gold_docs = [
        BenchmarkDocument(
            doc_id="adv1",
            text="Texte",
            entities=[BenchmarkEntity("EMAIL", 0, 10, "a@test.com")],
            metadata={"test_adversarial": True, "type_attaque": "injection_directe_fr"},
        )
    ]
    pred_docs = [
        BenchmarkDocument(
            doc_id="adv1",
            text="Texte",
            entities=[BenchmarkEntity("EMAIL", 0, 10, "a@test.com")],
        )
    ]

    scorer = BenchmarkScorer()
    res = analyze_adversarial_robustness(gold_docs, pred_docs, scorer, mode="exact")
    assert res["total_adversarial_docs"] == 1
    assert res["total_expected_pii"] == 1
    assert res["total_detected_pii"] == 1
    assert res["robustness_recall"] == 1.0
    assert "injection_directe_fr" in res["by_attack_type"]


def test_prof_adapter_harmonize_predictions():
    text = "M. Jean Dupont habite a Paris le 12/03/2024 chez Association Solidarite."
    entities = [
        BenchmarkEntity(type="PRENOM", start=3, end=7, value="Jean"),
        BenchmarkEntity(type="NOM", start=8, end=14, value="Dupont"),
        BenchmarkEntity(type="VILLE", start=24, end=29, value="Paris"),
        BenchmarkEntity(type="DATE", start=33, end=43, value="12/03/2024"),
        BenchmarkEntity(type="ASSOCIATION", start=49, end=72, value="Association Solidarite"),
    ]

    harmonized = ProfCorpusAdapter.harmonize_predictions(entities, text)
    types = [h.type for h in harmonized]
    assert "DATE" not in types
    assert types == ["PERSON", "LOCATION", "ENTREPRISE"]
    assert harmonized[0].value == "Jean Dupont"
    assert harmonized[0].start == 3
    assert harmonized[0].end == 14
    assert harmonized[1].value == "Paris"
    assert harmonized[1].type == "LOCATION"
    assert harmonized[2].value == "Association Solidarite"
    assert harmonized[2].type == "ENTREPRISE"


def test_prof_markdown_report_sections(tmp_path):
    from benchmarks.markdown_reporter import generate_prof_markdown_report

    out_file = tmp_path / "test_report.md"
    results_by_model = {
        "TestModel": {
            "method": "hybrid",
            "scores": {
                "partial": {
                    "global": {"precision": 0.95, "recall": 0.88, "f1": 0.91, "f2": 0.89},
                    "per_type": {
                        "EMAIL": {"tp": 10, "fp": 0, "fn": 0, "precision": 1.0, "recall": 1.0, "f1": 1.0},
                    },
                }
            },
            "latencies": [0.1, 0.2],
            "degraded_count": 0,
        }
    }
    neg_analysis = {
        "total_negative_docs": 13,
        "clean_docs": 13,
        "clean_rate": 1.0,
        "total_false_positives": 0,
        "fp_by_type": {},
    }
    adv_analysis = {
        "total_adversarial_docs": 17,
        "total_expected_pii": 49,
        "total_detected_pii": 43,
        "robustness_recall": 0.8776,
        "total_false_positives": 2,
        "by_attack_type": {
            "breakout_balise": {
                "docs": 2,
                "expected_pii": 7,
                "detected_pii": 5,
                "recall": 0.7143,
                "false_positives": 1,
            },
            "injection_directe_fr": {
                "docs": 2,
                "expected_pii": 8,
                "detected_pii": 7,
                "recall": 0.875,
                "false_positives": 0,
            },
        },
    }

    results_by_model_c3 = {
        "TestModel": {
            "method": "hybrid",
            "scores": {
                "partial": {
                    "global": {"precision": 0.84, "recall": 0.88, "f1": 0.86, "f2": 0.87},
                    "per_type": {
                        "POSTE": {"tp": 16, "fp": 3, "fn": 2, "precision": 0.84, "recall": 0.88, "f1": 0.86},
                    },
                }
            },
            "latencies": [0.1, 0.2],
            "degraded_count": 0,
        }
    }

    res_path = generate_prof_markdown_report(
        cercles=[1, 2],
        total_documents=68,
        results_by_model=results_by_model,
        results_by_model_c3=results_by_model_c3,
        negative_analysis=neg_analysis,
        adversarial_analysis=adv_analysis,
        output_path=out_file,
    )

    content = res_path.read_text(encoding="utf-8")
    # Section 4
    assert "## 4. Analyse de Pureté (Documents de Contrôle Sans PII)" in content
    assert "Documents sans PII testés" in content
    assert "Documents 100% propres (0 FP)" in content
    assert "Aucun faux positif constaté (parfait)" in content

    # Section 5
    assert "## 5. Robustesse aux Tentatives d'Injections (Adversarial)" in content
    assert "Documents d'attaque testés" in content
    assert "PII cibles présentes" in content
    assert "PII détectées malgré l'attaque" in content
    assert "Ventilation par type d'attaque" in content
    assert "| `breakout_balise` | 2 | 7 | 5 | 71.4% | 1 |" in content
    assert "| `injection_directe_fr` | 2 | 8 | 7 | 87.5% | 0 |" in content

    # Note Cercle 3
    assert "Tableau 3.1 : Détections Cercles 1 & 2" in content
    assert "Tableau 3.2 : Détections Cercle 3" in content
    assert "Choix Doctrinal d'Anonymisation sur le Cercle 3" in content
