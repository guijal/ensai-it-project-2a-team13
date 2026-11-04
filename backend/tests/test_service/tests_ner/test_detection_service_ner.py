"""
Le NER dans l'orchestration de la détection : méthode hybride (Regex, LLM et NER), méthode ner
(Regex et NER, sans LLM), fusion des détections et appel par l'API.
"""

import asyncio
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from src.business_object.pii_entity import PiiEntity
from src.business_object.pii_type import PiiType
from src.business_object.user import User
from src.controller import redaction_controller
from src.controller.dependencies import require_authenticated_user
from src.main import app
from src.service.detection_service import DetectionService
from src.service.regex_detector import RegexDetector

TEXT = "Jean Dupont habite à Rennes, jean@ensai.fr"


class FakeDetector:
    """Faux détecteur pour tester l'orchestration de manière déterministe."""

    def __init__(
        self,
        name: str,
        entities: list[PiiEntity] | None = None,
        available: bool = True,
        error: Exception | None = None,
    ) -> None:
        self.name = name
        self._entities = entities or []
        self._available = available
        self._error = error
        self.calls = 0

    def is_available(self) -> bool:
        return self._available

    def detect(self, text: str) -> list[PiiEntity]:
        self.calls += 1
        if self._error is not None:
            raise self._error
        return list(self._entities)


def entity(start: int, end: int, pii_type: PiiType, detector: str) -> PiiEntity:
    return PiiEntity(start, end, pii_type, 0.9, detector)


def llm(**kwargs) -> FakeDetector:
    entities = [
        entity(0, 4, PiiType.PRENOM, "LlmDetector"),
        entity(5, 11, PiiType.NOM, "LlmDetector"),
    ]
    return FakeDetector("LlmDetector", entities, **kwargs)


def ner(**kwargs) -> FakeDetector:
    entities = [
        entity(0, 4, PiiType.PRENOM, "NerDetector"),
        entity(5, 11, PiiType.NOM, "NerDetector"),
        entity(21, 27, PiiType.VILLE, "NerDetector"),
    ]
    return FakeDetector("NerDetector", entities, **kwargs)


def run(service: DetectionService, method: str, mode: str, text: str = TEXT):
    """Détection par la version synchrone ou asynchrone du service."""
    if mode == "async":
        return asyncio.run(service.detect_async(text, method=method))
    return service.detect(text, method=method)


def found(outcome, text: str = TEXT) -> list[tuple[PiiType, str, str]]:
    return [(e.pii_type, e.get_text(text), e.detector) for e in outcome.entities]


MODES = pytest.mark.parametrize("mode", ["sync", "async"])


# Méthode hybride


@MODES
def test_hybride_combine_les_trois_detecteurs(mode):
    # GIVEN
    service = DetectionService(RegexDetector(), llm(), ner_detector=ner())
    # WHEN
    outcome = run(service, "hybrid", mode)
    # THEN
    assert outcome.degraded() is False
    assert outcome.detectors_used == ["RegexDetector", "LlmDetector", "NerDetector"]
    assert found(outcome) == [
        (PiiType.PRENOM, "Jean", "LlmDetector"),
        (PiiType.NOM, "Dupont", "LlmDetector"),
        (PiiType.VILLE, "Rennes", "NerDetector"),
        (PiiType.EMAIL, "jean@ensai.fr", "RegexDetector"),
    ]


@MODES
def test_hybride_sans_ner_configure_comme_avant(mode):
    # GIVEN
    service = DetectionService(RegexDetector(), llm())
    # WHEN
    outcome = run(service, "hybrid", mode)
    # THEN
    assert outcome.degraded() is False
    assert outcome.detectors_used == ["RegexDetector", "LlmDetector"]


@MODES
def test_hybride_ner_indisponible_sans_mode_degrade(mode):
    # GIVEN
    absent = ner(available=False)
    service = DetectionService(RegexDetector(), llm(), ner_detector=absent)
    # WHEN
    outcome = run(service, "hybrid", mode)
    # THEN
    assert outcome.degraded() is False
    assert outcome.detectors_used == ["RegexDetector", "LlmDetector"]
    assert absent.calls == 0


@MODES
def test_hybride_erreur_du_ner_rattrapee(mode):
    # GIVEN
    service = DetectionService(
        RegexDetector(), llm(), ner_detector=ner(error=RuntimeError("panne"))
    )
    # WHEN
    outcome = run(service, "hybrid", mode)
    # THEN
    assert outcome.degraded() is False
    assert outcome.detectors_used == ["RegexDetector", "LlmDetector"]
    assert (PiiType.NOM, "Dupont", "LlmDetector") in found(outcome)


@MODES
@pytest.mark.parametrize(
    "failing_llm", [{"available": False}, {"error": RuntimeError("délai dépassé")}]
)
def test_hybride_le_ner_relaie_le_llm(mode, failing_llm):
    # GIVEN
    service = DetectionService(RegexDetector(), llm(**failing_llm), ner_detector=ner())
    # WHEN
    outcome = run(service, "hybrid", mode)
    # THEN
    assert outcome.degraded() is True
    assert outcome.degraded_reason
    assert outcome.detectors_used == ["RegexDetector", "NerDetector"]
    assert (PiiType.VILLE, "Rennes", "NerDetector") in found(outcome)
    assert (PiiType.NOM, "Dupont", "NerDetector") in found(outcome)


# Méthode ner


@MODES
def test_methode_ner_n_appelle_pas_le_llm(mode):
    # GIVEN
    model = llm()
    service = DetectionService(RegexDetector(), model, ner_detector=ner())
    # WHEN
    outcome = run(service, "ner", mode)
    # THEN
    assert model.calls == 0
    assert outcome.degraded() is False
    assert outcome.detectors_used == ["RegexDetector", "NerDetector"]
    assert [e.detector for e in outcome.entities] == [
        "NerDetector",
        "NerDetector",
        "NerDetector",
        "RegexDetector",
    ]


@MODES
def test_methode_ner_modele_absent_mode_degrade(mode):
    # GIVEN
    service = DetectionService(RegexDetector(), llm(), ner_detector=ner(available=False))
    # WHEN
    outcome = run(service, "ner", mode)
    # THEN
    assert outcome.degraded() is True
    assert "NER" in outcome.degraded_reason
    assert outcome.detectors_used == ["RegexDetector"]
    assert found(outcome) == [(PiiType.EMAIL, "jean@ensai.fr", "RegexDetector")]


@MODES
def test_methode_ner_sans_detecteur_configure(mode):
    # GIVEN
    service = DetectionService(RegexDetector(), llm())
    # WHEN
    outcome = run(service, "ner", mode)
    # THEN
    assert outcome.degraded() is True
    assert outcome.degraded_reason == "Aucun détecteur NER n'est configuré."


# Fusion des détections


def test_a_etendue_egale_le_type_propose_par_le_llm_l_emporte():
    # GIVEN
    text = "Martin a appelé."
    service = DetectionService(
        RegexDetector(),
        FakeDetector("LlmDetector", [entity(0, 6, PiiType.NOM, "LlmDetector")]),
        ner_detector=FakeDetector("NerDetector", [entity(0, 6, PiiType.PRENOM, "NerDetector")]),
    )
    # WHEN
    outcome = service.detect(text, method="hybrid")
    # THEN
    assert found(outcome, text) == [(PiiType.NOM, "Martin", "LlmDetector")]


def test_le_ner_etend_une_detection_plus_courte_du_llm():
    # GIVEN
    text = "Rennes Métropole recrute."
    service = DetectionService(
        RegexDetector(),
        FakeDetector("LlmDetector", [entity(0, 6, PiiType.VILLE, "LlmDetector")]),
        ner_detector=FakeDetector("NerDetector", [entity(0, 16, PiiType.VILLE, "NerDetector")]),
    )
    # WHEN
    outcome = service.detect(text, method="hybrid")
    # THEN
    assert found(outcome, text) == [(PiiType.VILLE, "Rennes Métropole", "NerDetector")]


def test_un_identifiant_direct_prime_sur_le_ner():
    # GIVEN : le NER prend l'adresse électronique pour une entreprise
    text = "Écrire à contact@renault.fr"
    service = DetectionService(
        RegexDetector(),
        FakeDetector("LlmDetector"),
        ner_detector=FakeDetector(
            "NerDetector", [entity(7, 27, PiiType.ENTREPRISE, "NerDetector")]
        ),
    )
    # WHEN
    outcome = service.detect(text, method="ner")
    # THEN
    assert found(outcome, text) == [(PiiType.EMAIL, "contact@renault.fr", "RegexDetector")]


# API


@pytest.fixture
def authenticated():
    """Utilisateur connecté : /api/v1/sanitize exige une session."""
    app.dependency_overrides[require_authenticated_user] = lambda: User(
        id_utilisateur=42,
        email="agent.test@ensai.fr",
        mdp_hash="",
        role="utilisateur",
        organisation="DSI ENSAI",
    )
    yield
    app.dependency_overrides.pop(require_authenticated_user, None)


def sanitize(payload: dict):
    with patch("src.controller.redaction_controller.audit_service.record"):
        return TestClient(app).post("/api/v1/sanitize", json=payload)


@pytest.mark.usefixtures("authenticated")
def test_api_methode_ner(monkeypatch):
    # GIVEN
    text = "Signé : Dupont, dupont@ensai.fr"
    fake = FakeDetector("NerDetector", [entity(8, 14, PiiType.NOM, "NerDetector")])
    monkeypatch.setattr(redaction_controller.detection_service, "ner_detector", fake)
    # WHEN
    response = sanitize({"text": text, "detection_method": "ner"})
    # THEN
    assert response.status_code == 200
    data = response.json()
    assert data["txt_caviarde"] == "Signé : [NOM_1], [EMAIL_1]"
    assert data["detecteurs_utilises"] == ["RegexDetector", "NerDetector"]
    assert data["mode_degrade"] is False
    assert {p["detecteur"] for p in data["pii_detectees"]} == {"NerDetector", "RegexDetector"}


@pytest.mark.usefixtures("authenticated")
def test_api_methode_ner_modele_absent(monkeypatch):
    # GIVEN
    absent = FakeDetector("NerDetector", available=False)
    monkeypatch.setattr(redaction_controller.detection_service, "ner_detector", absent)
    # WHEN
    response = sanitize({"text": "Contact : agent@ensai.fr", "detection_method": "ner"})
    # THEN
    data = response.json()
    assert response.status_code == 200
    assert data["mode_degrade"] is True
    assert "NER" in data["degraded_reason"]
    assert data["detecteurs_utilises"] == ["RegexDetector"]
    assert data["txt_caviarde"] == "Contact : [EMAIL_1]"


@pytest.mark.usefixtures("authenticated")
def test_api_methode_inconnue_refusee():
    response = sanitize({"text": "Jean Dupont", "detection_method": "inconnue"})
    assert response.status_code == 422
