import pytest
from starlette.websockets import WebSocketDisconnect

from tests.conftest import WEBM_CLIP


def test_index_page(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Live Voice Translator" in response.text


def test_websocket_translates_each_clip(client):
    with client.websocket_connect("/ws/live_translate/hindi") as ws:
        assert ws.receive_json()["type"] == "status"
        for _ in range(2):  # two clips in one session both work
            ws.send_bytes(WEBM_CLIP)
            messages = [ws.receive_json() for _ in range(6)]
            types = [m["type"] for m in messages]
            assert types == ["status", "transcription", "translation", "audio", "timings", "status"]
            assert messages[2]["text"] == "शुभ प्रभात"


def test_tiny_clips_are_ignored(client, fake_openai):
    with client.websocket_connect("/ws/live_translate/hindi") as ws:
        ws.receive_json()
        ws.send_bytes(b"\x1aE\xdf\xa3")
        ws.send_bytes(WEBM_CLIP)
        assert ws.receive_json()["message"] == "Translating..."
    assert len([c for c in fake_openai.calls if c[0] == "stt"]) == 1


def test_unknown_language_is_refused(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws/live_translate/klingon") as ws:
            ws.receive_json()


def test_translate_endpoint_returns_mp3(client):
    response = client.post(
        "/translate?target_language=punjabi",
        files={"file": ("clip.webm", WEBM_CLIP, "audio/webm")},
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/mpeg"
    assert response.content == b"ID3-fake-mp3"


def test_translate_endpoint_rejects_empty_file(client):
    response = client.post("/translate", files={"file": ("clip.webm", b"", "audio/webm")})
    assert response.status_code == 400
