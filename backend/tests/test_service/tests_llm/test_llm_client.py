import pytest
import requests
from src.service.llm.llm_client import (
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    LlmClient,
    LlmResponseError,
    LlmUnavailableError,
)

from tests.test_service.tests_llm.fakes import FakeResponse, FakeSession, completion


def make_client(session: FakeSession, **kwargs) -> LlmClient:
    """Client branché sur un faux transport, sans attente entre deux tentatives."""
    options = {"model": "gemma4:e4b", "sleep": lambda _: None}
    options.update(kwargs)
    return LlmClient("http://localhost:11434/v1/", session=session, **options)


# Requête envoyée


def test_complete_envoie_une_requete_compatible_openai():
    # GIVEN
    session = FakeSession(completion('{"entities": []}'))
    client = make_client(session, api_key="cle-de-test")
    schema = {"type": "object"}
    # WHEN
    content = client.complete("consignes", "document", json_schema=schema)
    # THEN
    assert content == '{"entities": []}'
    request = session.requests[0]
    assert request["method"] == "POST"
    assert request["url"] == "http://localhost:11434/v1/chat/completions"
    assert request["headers"]["Authorization"] == "Bearer cle-de-test"
    assert request["timeout"] == 60.0
    payload = request["json"]
    assert payload["model"] == "gemma4:e4b"
    assert payload["messages"] == [
        {"role": "system", "content": "consignes"},
        {"role": "user", "content": "document"},
    ]
    assert payload["temperature"] == 0
    assert payload["response_format"]["type"] == "json_schema"
    assert payload["response_format"]["json_schema"]["schema"] == schema


def test_complete_sans_cle_ni_schema():
    # GIVEN
    session = FakeSession(completion("réponse"))
    client = make_client(session)
    # WHEN
    client.complete("consignes", "document")
    # THEN
    request = session.requests[0]
    assert "Authorization" not in request["headers"]
    assert "response_format" not in request["json"]


# Réponses inexploitables


@pytest.mark.parametrize(
    "response",
    [
        FakeResponse(200, ValueError("pas du JSON")),
        FakeResponse(200, {"choices": []}),
        FakeResponse(200, {"inattendu": True}),
        completion(None),
        completion("   "),
    ],
)
def test_complete_reponse_inexploitable(response):
    # GIVEN
    client = make_client(FakeSession(response))
    # WHEN / THEN
    with pytest.raises(LlmResponseError):
        client.complete("consignes", "document")


def test_complete_reponse_tronquee():
    # GIVEN
    client = make_client(FakeSession(completion('{"entities": [', finish_reason="length")))
    # WHEN / THEN
    with pytest.raises(LlmResponseError, match="tronquée"):
        client.complete("consignes", "document")


# Pannes et nouvelles tentatives


def test_complete_reessaie_apres_une_coupure_reseau():
    # GIVEN
    waits = []
    session = FakeSession(requests.ConnectionError(), completion("ok"))
    client = make_client(session, sleep=waits.append)
    # WHEN
    content = client.complete("consignes", "document")
    # THEN
    assert content == "ok"
    assert len(session.requests) == 2
    assert waits == [0.5]


def test_complete_reessaie_un_serveur_surcharge_puis_abandonne():
    # GIVEN
    session = FakeSession(FakeResponse(503), FakeResponse(503), FakeResponse(503))
    client = make_client(session, max_retries=2)
    # WHEN / THEN
    with pytest.raises(LlmUnavailableError, match="503"):
        client.complete("consignes", "document")
    assert len(session.requests) == 3


def test_complete_ne_reessaie_pas_un_modele_trop_lent():
    # GIVEN
    session = FakeSession(requests.ReadTimeout())
    client = make_client(session)
    # WHEN / THEN
    with pytest.raises(LlmUnavailableError, match="Délai"):
        client.complete("consignes", "document")
    assert len(session.requests) == 1


def test_complete_requete_impossible_sans_nouvelle_tentative():
    # GIVEN
    session = FakeSession(requests.exceptions.InvalidURL())
    client = make_client(session)
    # WHEN / THEN
    with pytest.raises(LlmUnavailableError, match="InvalidURL"):
        client.complete("consignes", "document")
    assert len(session.requests) == 1


@pytest.mark.parametrize(
    "status, error",
    [(401, LlmUnavailableError), (404, LlmUnavailableError), (400, LlmResponseError)],
)
def test_complete_erreur_http_definitive_sans_nouvelle_tentative(status, error):
    # GIVEN
    session = FakeSession(FakeResponse(status, {"detail": "contenu du document recopié"}))
    client = make_client(session)
    # WHEN / THEN
    with pytest.raises(error) as raised:
        client.complete("consignes", "document")
    assert len(session.requests) == 1
    # Le corps de la réponse, qui peut recopier la requête, n'apparaît jamais dans l'erreur
    assert "document" not in str(raised.value)


# Disponibilité (mode dégradé)


def test_is_available_quand_le_modele_est_servi():
    # GIVEN
    session = FakeSession(FakeResponse(200, {"data": [{"id": "gemma4:e4b"}, {"id": "autre"}]}))
    # WHEN / THEN
    assert make_client(session).is_available() is True
    assert session.requests[0]["url"] == "http://localhost:11434/v1/models"


def test_is_available_tolere_le_suffixe_latest_d_ollama():
    # GIVEN
    session = FakeSession(FakeResponse(200, {"data": [{"id": "gemma4:latest"}]}))
    # WHEN / THEN
    assert make_client(session, model="gemma4").is_available() is True


@pytest.mark.parametrize(
    "outcome",
    [
        requests.ConnectionError(),
        requests.ReadTimeout(),
        FakeResponse(401),
        FakeResponse(500),
        FakeResponse(200, {"data": [{"id": "un-autre-modele"}]}),
    ],
)
def test_is_available_faux_sans_jamais_lever(outcome):
    # GIVEN
    client = make_client(FakeSession(outcome))
    # WHEN / THEN
    assert client.is_available() is False


def test_is_available_liste_illisible_consideree_disponible():
    # GIVEN
    client = make_client(FakeSession(FakeResponse(200, ValueError("pas du JSON"))))
    # WHEN / THEN
    assert client.is_available() is True


def test_is_available_reutilise_le_resultat_pendant_le_delai():
    # GIVEN
    now = [0.0]
    session = FakeSession(
        FakeResponse(200, {"data": [{"id": "gemma4:e4b"}]}),
        requests.ConnectionError(),
    )
    client = make_client(session, availability_ttl=30.0, clock=lambda: now[0])
    # WHEN
    first = client.is_available()
    now[0] = 10.0
    second = client.is_available()
    now[0] = 31.0
    third = client.is_available()
    # THEN
    assert (first, second, third) == (True, True, False)
    assert len(session.requests) == 2


# Configuration et souveraineté


@pytest.mark.parametrize(
    "base_url",
    [
        "https://api.openai.com/v1",
        "https://mon-instance.openai.azure.com/openai",
        "https://api.anthropic.com/v1",
        "https://api.mistral.ai/v1",
        "https://generativelanguage.googleapis.com/v1beta/openai",
    ],
)
def test_refuse_une_api_commerciale(base_url):
    # WHEN / THEN
    with pytest.raises(ValueError, match="commerciale"):
        LlmClient(base_url)


@pytest.mark.parametrize("base_url", ["localhost:11434", "ftp://serveur/v1", ""])
def test_refuse_une_adresse_invalide(base_url):
    # WHEN / THEN
    with pytest.raises(ValueError, match="invalide"):
        LlmClient(base_url)


@pytest.mark.parametrize(
    "base_url",
    ["http://localhost:11434/v1", "https://llm.lab.sspcloud.fr/api", "http://ollama:11434/v1"],
)
def test_accepte_ollama_et_sspcloud(base_url):
    # WHEN
    client = LlmClient(base_url)
    # THEN
    assert client.base_url == base_url


def test_from_env_lit_les_variables(monkeypatch):
    # GIVEN
    monkeypatch.setenv("LLM_BASE_URL", "https://llm.lab.sspcloud.fr/api")
    monkeypatch.setenv("LLM_MODEL", "gemma4-26b-moe")
    monkeypatch.setenv("LLM_API_KEY", "sk-secret")
    monkeypatch.setenv("LLM_TIMEOUT", "12.5")
    # WHEN
    client = LlmClient.from_env()
    # THEN
    assert client.base_url == "https://llm.lab.sspcloud.fr/api"
    assert client.model == "gemma4-26b-moe"
    assert "12.5" in repr(client)
    # La clé d'API ne doit jamais apparaître, même dans une trace de débogage
    assert "sk-secret" not in repr(client)


def test_from_env_sans_configuration_vise_ollama_en_local(monkeypatch):
    # GIVEN
    for name in ("LLM_BASE_URL", "LLM_MODEL", "LLM_API_KEY", "LLM_TIMEOUT"):
        monkeypatch.delenv(name, raising=False)
    # WHEN
    client = LlmClient.from_env()
    # THEN
    assert client.base_url == DEFAULT_BASE_URL
    assert client.model == DEFAULT_MODEL


def test_from_env_delai_invalide(monkeypatch):
    # GIVEN
    monkeypatch.setenv("LLM_TIMEOUT", "une minute")
    # WHEN / THEN
    with pytest.raises(ValueError, match="LLM_TIMEOUT"):
        LlmClient.from_env()


@pytest.mark.parametrize("timeout", [0, -5])
def test_delai_non_positif_refuse(timeout):
    # WHEN / THEN
    with pytest.raises(ValueError, match="positif"):
        LlmClient(timeout=timeout)


def test_inj_4_json_schema_rejection_falls_back_to_json_object():
    """Si le serveur rejette json_schema (HTTP 400), un repli sur json_object est effectué (INJ-4)."""
    error_400 = FakeResponse(400, body={"error": "json_schema not supported"})
    success_200 = completion('{"entities": []}')
    session = FakeSession(error_400, success_200)
    client = make_client(session)

    content = client.complete("consignes", "document", json_schema={"type": "object"})
    assert content == '{"entities": []}'
    assert len(session.requests) == 2
    # Première tentative avec json_schema
    assert session.requests[0]["json"]["response_format"]["type"] == "json_schema"
    # Deuxième tentative avec repli json_object
    assert session.requests[1]["json"]["response_format"]["type"] == "json_object"


def test_reasoning_effort_is_opt_in():
    session_default = FakeSession(FakeResponse(200, {"choices": [{"message": {"content": "{}"}}]}))
    client_default = make_client(session_default)
    client_default.complete("consignes", "document")
    assert "reasoning_effort" not in session_default.requests[0]["json"]

    session_opt = FakeSession(FakeResponse(200, {"choices": [{"message": {"content": "{}"}}]}))
    client_opt = LlmClient(
        base_url="https://llm.lab.sspcloud.fr/api",
        model="qwen3-8-27b",
        api_key="test-key",
        reasoning_effort="none",
        session=session_opt,
    )
    client_opt.complete("consignes", "document")
    assert session_opt.requests[0]["json"]["reasoning_effort"] == "none"
