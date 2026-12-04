import asyncio

import pytest

from app import guess_filename, process_clip


@pytest.mark.parametrize(
    "header, name",
    [
        (b"\x1aE\xdf\xa3....", "speech.webm"),
        (b"OggS....", "speech.ogg"),
        (b"RIFF....", "speech.wav"),
        (b"\x00\x00\x00\x18ftypmp42", "speech.mp4"),
        (b"ID3.....", "speech.mp3"),
    ],
)
def test_guess_filename(header, name):
    assert guess_filename(header) == name


def test_process_clip_runs_all_three_stages(fake_openai):
    result = asyncio.run(process_clip(b"\x1aE\xdf\xa3....", "hindi"))
    assert result["english"] == "Good morning"
    assert result["translation"] == "शुभ प्रभात"
    assert result["audio"] == b"ID3-fake-mp3"
    assert [c[0] for c in fake_openai.calls] == ["stt", "translate", "tts"]
    assert fake_openai.calls[0][1] == "speech.webm"
    assert "Devanagari" in fake_openai.calls[1][1]
    assert set(result["timings"]) == {
        "speech_to_text_ms", "translation_ms", "text_to_speech_ms", "total_ms"
    }


def test_punjabi_uses_gurmukhi(fake_openai):
    asyncio.run(process_clip(b"OggS", "punjabi"))
    assert "Gurmukhi" in fake_openai.calls[1][1]


def test_silence_skips_translation_and_speech(fake_openai):
    fake_openai.heard = ""
    result = asyncio.run(process_clip(b"OggS", "hindi"))
    assert result["translation"] == "" and result["audio"] == b""
    assert [c[0] for c in fake_openai.calls] == ["stt"]
