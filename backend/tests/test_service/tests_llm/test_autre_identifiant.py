from src.business_object.pii_entity import PiiEntity
from src.business_object.pii_type import PiiType
from src.service.llm import LlmDetector
from src.service.llm.output_validator import OutputValidator
from src.service.llm.system_prompt import LLM_PII_TYPES, RESPONSE_SCHEMA, SystemPrompt

from tests.test_service.tests_llm.fakes import FakeLlmClient, llm_answer


def test_system_prompt_contient_autre_identifiant():
    """Vérifie que AUTRE_IDENTIFIANT est correctement intégré aux définitions et au schéma JSON."""
    assert PiiType.AUTRE_IDENTIFIANT in LLM_PII_TYPES
    schema_types = RESPONSE_SCHEMA["properties"]["entities"]["items"]["properties"]["type"]["enum"]
    assert "AUTRE_IDENTIFIANT" in schema_types

    prompt = SystemPrompt().system
    assert "AUTRE_IDENTIFIANT" in prompt


def test_output_validator_autorise_autre_identifiant():
    """Vérifie que l'OutputValidator accepte les entités AUTRE_IDENTIFIANT même de grande longueur."""
    validator = OutputValidator()
    texte = "Mon site web personnel est https://alexandre-martin-portfolio.fr/projets-personnels"
    start = texte.index("https://")
    end = len(texte)

    entity = PiiEntity(
        start=start,
        end=end,
        pii_type=PiiType.AUTRE_IDENTIFIANT,
        confidence=0.92,
        detector="LlmDetector",
    )
    valid = validator.keep_valid(texte, [entity])
    assert len(valid) == 1
    assert valid[0].pii_type == PiiType.AUTRE_IDENTIFIANT
    assert valid[0].get_text(texte) == "https://alexandre-martin-portfolio.fr/projets-personnels"


def test_llm_detector_extrait_autre_identifiant():
    """Vérifie que LlmDetector détecte et positionne une URL ou un identifiant atypique."""
    texte = "Consultez mon site perso https://mon-blog.fr ainsi que mon badge REF-9942."
    client = FakeLlmClient(
        llm_answer(
            ("AUTRE_IDENTIFIANT", "https://mon-blog.fr", 0.9),
            ("AUTRE_IDENTIFIANT", "REF-9942", 0.85),
        )
    )
    detector = LlmDetector(client=client)
    entities = detector.detect(texte)

    assert len(entities) == 2
    assert all(e.pii_type == PiiType.AUTRE_IDENTIFIANT for e in entities)
    assert entities[0].get_text(texte) == "https://mon-blog.fr"
    assert entities[1].get_text(texte) == "REF-9942"
    assert entities[0].confidence == 0.9
    assert entities[1].confidence == 0.85
