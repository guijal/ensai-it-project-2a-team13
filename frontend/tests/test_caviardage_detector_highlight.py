import importlib.util
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

CAVIARDAGE_PATH = Path(__file__).resolve().parents[1] / "src" / "pages" / "2_Caviardage.py"

# Import direct des fonctions de style de 2_Caviardage.py
spec = importlib.util.spec_from_file_location("caviardage_module", CAVIARDAGE_PATH)
caviardage_module = importlib.util.module_from_spec(spec)


def _load_module():
    import sys

    sys.modules["caviardage_module"] = caviardage_module
    spec.loader.exec_module(caviardage_module)
    return caviardage_module


def test_normalize_detector_key():
    mod = _load_module()
    assert mod._normalize_detector_key("RegexDetector") == "regex"
    assert mod._normalize_detector_key("regex") == "regex"
    assert mod._normalize_detector_key("LlmDetector") == "llm"
    assert mod._normalize_detector_key("llm") == "llm"
    assert mod._normalize_detector_key("NerDetector") == "ner"
    assert mod._normalize_detector_key("spacy_ner") == "ner"
    assert mod._normalize_detector_key("inconnu") == "default"
    assert mod._normalize_detector_key("") == "default"


def test_resolve_entity_style_detector_mode():
    mod = _load_module()
    # 1. Regex
    cfg_regex, tag_regex = mod.resolve_entity_style(
        "EMAIL", 1.0, "detector", detector="RegexDetector"
    )
    assert tag_regex == "[Regex]"
    assert cfg_regex["bg"] == "#cffafe"

    # 2. LLM
    cfg_llm, tag_llm = mod.resolve_entity_style("NOM", 0.9, "detector", detector="LlmDetector")
    assert tag_llm == "[LLM]"
    assert cfg_llm["bg"] == "#ede9fe"

    # 3. NER
    cfg_ner, tag_ner = mod.resolve_entity_style("VILLE", 0.85, "detector", detector="NerDetector")
    assert tag_ner == "[NER]"
    assert cfg_ner["bg"] == "#fef08a"

    # 4. Inconnu / Autre
    cfg_def, tag_def = mod.resolve_entity_style("AUTRE", 0.5, "detector", detector="MoteurInconnu")
    assert tag_def == "[Autre]"
    assert cfg_def["bg"] == "#f1f5f9"


def test_build_bimodal_highlighted_html_detector_mode():
    mod = _load_module()
    source_text = "Contact: jean.dupont@ensai.fr par M. Jean Dupont."
    entities = [
        {
            "debut": source_text.index("jean.dupont@ensai.fr"),
            "fin": source_text.index("jean.dupont@ensai.fr") + len("jean.dupont@ensai.fr"),
            "type": "EMAIL",
            "confiance": 1.0,
            "detecteur": "RegexDetector",
        },
        {
            "debut": source_text.index("Jean Dupont"),
            "fin": source_text.index("Jean Dupont") + len("Jean Dupont"),
            "type": "NOM",
            "confiance": 0.92,
            "detecteur": "LlmDetector",
        },
    ]

    html_out = mod.build_bimodal_highlighted_html(source_text, entities, color_mode="detector")
    assert "[Regex]" in html_out
    assert "[LLM]" in html_out
    assert "background-color: #cffafe" in html_out
    assert "background-color: #ede9fe" in html_out


def test_apptest_color_mode_by_detector():
    """Vérifie l'interaction IHM : option 'Par type de détecteur' et affichage de la légende."""
    at = AppTest.from_file(str(CAVIARDAGE_PATH), default_timeout=10)
    at.session_state["access_token"] = "valid_token"
    at.session_state["user_role"] = "utilisateur"
    at.session_state["current_user"] = {
        "user_id": 3,
        "email": "agent.redaction@ensai.fr",
        "role": "utilisateur",
        "prenom": "Camille",
        "nom": "Martin",
        "organisation": "ENSAI",
    }
    at.run()

    at.text_area[0].set_value("Contact: test@ensai.fr et M. Jean.")

    mock_response = {
        "status_code": 200,
        "data": {
            "txt_caviarde": "Contact: [EMAIL_1] et M. [NOM_1].",
            "pii_detectees": [
                {
                    "debut": 9,
                    "fin": 23,
                    "type": "EMAIL",
                    "valeur": "test@ensai.fr",
                    "masque": "[EMAIL_1]",
                    "detecteur": "RegexDetector",
                    "confiance": 1.0,
                },
                {
                    "debut": 30,
                    "fin": 34,
                    "type": "NOM",
                    "valeur": "Jean",
                    "masque": "[NOM_1]",
                    "detecteur": "LlmDetector",
                    "confiance": 0.95,
                },
            ],
            "doc_hash": "hash123456",
            "latence_ms": 20,
            "mode_degrade": False,
            "detecteurs_utilises": ["RegexDetector", "LlmDetector"],
        },
    }

    with patch("utils.api_client.api_client.post", return_value=mock_response):
        btn = next(b for b in at.button if "Lancer le caviardage" in b.label)
        btn.click().run()

    assert not at.exception
    # Vérifier la présence du radio button de mode de coloration
    radio_mode = next((r for r in at.radio if "Mode de coloration" in r.label), None)
    assert radio_mode is not None
    assert "Par type de détecteur" in radio_mode.options

    # Sélectionner le mode 'Par type de détecteur' et vérifier le rendu
    radio_mode.set_value("Par type de détecteur").run()
    assert not at.exception
    assert any("Légende détecteurs" in str(cap.value) for cap in at.caption)
    assert any("[Regex]" in str(m.value) for m in at.markdown)
