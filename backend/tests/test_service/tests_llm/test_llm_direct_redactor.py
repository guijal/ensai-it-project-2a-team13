from __future__ import annotations

import pytest
from src.service.llm.llm_client import LlmError
from src.service.llm.llm_direct_redactor import LlmDirectRedactor

from tests.test_service.tests_llm.fakes import FakeLlmClient


def test_llm_direct_redactor_empty_text():
    client = FakeLlmClient()
    redactor = LlmDirectRedactor(client=client)

    res = redactor.redact("")
    assert res == ""
    assert len(client.calls) == 0


def test_llm_direct_redactor_masking():
    expected_output = "Bonjour [PRÉNOM] [NOM], nous vous contactons au [TÉLÉPHONE]."
    client = FakeLlmClient(answer=expected_output)
    redactor = LlmDirectRedactor(client=client)

    text = "Bonjour Jean Dupont, nous vous contactons au 06 12 34 56 78."
    result = redactor.redact(text, strategy="masking")

    assert result == expected_output
    assert len(client.calls) == 1
    assert "MASQUAGE PAR BALISES" in client.calls[0]["system"]
    assert "Jean Dupont" in client.calls[0]["user"]


def test_llm_direct_redactor_pseudonymization():
    expected_output = "Bonjour Michel Durand, nous vous contactons au 06 99 88 77 66."
    client = FakeLlmClient(answer=expected_output)
    redactor = LlmDirectRedactor(client=client)

    text = "Bonjour Jean Dupont, nous vous contactons au 06 12 34 56 78."
    result = redactor.redact(text, strategy="pseudonymization")

    assert result == expected_output
    assert "PSEUDONYMISATION FLUIDE" in client.calls[0]["system"]


def test_llm_direct_redactor_cleans_thinking_and_wrappers():
    raw_response = (
        "<think>Je dois caviarder le nom et l'adresse.</think>\n"
        "Voici le texte caviardé :\n"
        "```text\n"
        "M. [NOM] habite à [VILLE].\n"
        "```"
    )
    client = FakeLlmClient(answer=raw_response)
    redactor = LlmDirectRedactor(client=client)

    result = redactor.redact("M. Dupont habite à Rennes.", strategy="masking")
    assert result == "M. [NOM] habite à [VILLE]."


def test_llm_direct_redactor_unwraps_document_tags():
    def dynamic_answer(user_prompt: str) -> str:
        # Extraire le tag du prompt pour tester le dé-encapsulage
        import re

        m = re.search(r"<document-([0-9a-fA-F]+)>", user_prompt)
        tag = m.group(1) if m else "12345678"
        return f"<document-{tag}>\nContenu caviardé [NOM].\n</document-{tag}>"

    client = FakeLlmClient(answer=dynamic_answer)
    redactor = LlmDirectRedactor(client=client)

    result = redactor.redact("Contenu réel Dupont.")
    assert result == "Contenu caviardé [NOM]."


def test_llm_direct_redactor_error_propagation():
    client = FakeLlmClient(error=LlmError("Service injoignable"))
    redactor = LlmDirectRedactor(client=client)

    with pytest.raises(LlmError, match="Service injoignable"):
        redactor.redact("Texte test")


def test_llm_direct_redactor_availability():
    client_ok = FakeLlmClient(available=True)
    client_ko = FakeLlmClient(available=False)

    assert LlmDirectRedactor(client=client_ok).is_available() is True
    assert LlmDirectRedactor(client=client_ko).is_available() is False
    assert LlmDirectRedactor(client=client_ok).name == "LlmDirectRedactor"
