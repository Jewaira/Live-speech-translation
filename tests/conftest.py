from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import app as app_module


class FakeOpenAI:
    """Async stand-in for the OpenAI client that records what it was asked."""

    def __init__(self, heard="Good morning"):
        self.heard = heard
        self.calls = []
        self.audio = SimpleNamespace(
            transcriptions=SimpleNamespace(create=self._transcribe),
            speech=SimpleNamespace(create=self._speak),
        )
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._chat))

    async def _transcribe(self, model, file, language):
        self.calls.append(("stt", file[0]))
        return SimpleNamespace(text=self.heard)

    async def _chat(self, model, temperature, messages):
        self.calls.append(("translate", messages[0]["content"]))
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="शुभ प्रभात"))]
        )

    async def _speak(self, model, voice, input, response_format):
        self.calls.append(("tts", input))
        return SimpleNamespace(content=b"ID3-fake-mp3")


@pytest.fixture
def fake_openai(monkeypatch):
    fake = FakeOpenAI()
    monkeypatch.setattr(app_module, "get_client", lambda: fake)
    return fake


@pytest.fixture
def client(fake_openai):
    return TestClient(app_module.app)


WEBM_CLIP = b"\x1aE\xdf\xa3" + b"\x00" * 3000
