"""Live voice translator: English speech in, Hindi or Punjabi speech out.

The browser records short clips (each a complete audio file) and sends them over a
WebSocket. For each clip the server runs speech-to-text, translation and
text-to-speech, and reports how long each stage took.
"""
import base64
import os
import time
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response

load_dotenv()

STT_MODEL = os.getenv("STT_MODEL", "whisper-1")
TRANSLATION_MODEL = os.getenv("TRANSLATION_MODEL", "gpt-4o-mini")
TTS_MODEL = os.getenv("TTS_MODEL", "tts-1")
TTS_VOICE = os.getenv("TTS_VOICE", "alloy")
MIN_CLIP_BYTES = 2000  # smaller clips are almost always silence

LANGUAGES = {
    "hindi": "Hindi, written in Devanagari script",
    "punjabi": "Punjabi, written in Gurmukhi script",
}

STATIC_DIR = Path(__file__).parent / "static"
app = FastAPI(title="Live Voice Translator")


@lru_cache(maxsize=1)
def get_client():
    from openai import AsyncOpenAI

    return AsyncOpenAI()  # reads OPENAI_API_KEY from the environment


def guess_filename(audio: bytes) -> str:
    """Whisper needs the right file extension, so detect the container from its header."""
    if audio[:4] == b"\x1aE\xdf\xa3":
        return "speech.webm"
    if audio[:4] == b"OggS":
        return "speech.ogg"
    if audio[:4] == b"RIFF":
        return "speech.wav"
    if audio[4:8] == b"ftyp":
        return "speech.mp4"
    if audio[:3] == b"ID3" or audio[:2] in (b"\xff\xfb", b"\xff\xf3"):
        return "speech.mp3"
    return "speech.webm"


async def transcribe(audio: bytes) -> str:
    result = await get_client().audio.transcriptions.create(
        model=STT_MODEL, file=(guess_filename(audio), audio), language="en"
    )
    return result.text.strip()


async def translate(text: str, language: str) -> str:
    if not text:
        return ""
    result = await get_client().chat.completions.create(
        model=TRANSLATION_MODEL,
        temperature=0.2,
        messages=[
            {
                "role": "system",
                "content": f"Translate the user's English into {LANGUAGES[language]}. "
                "Reply with the translation only.",
            },
            {"role": "user", "content": text},
        ],
    )
    return result.choices[0].message.content.strip()


async def synthesize(text: str) -> bytes:
    if not text:
        return b""
    result = await get_client().audio.speech.create(
        model=TTS_MODEL, voice=TTS_VOICE, input=text, response_format="mp3"
    )
    return result.content


async def process_clip(audio: bytes, language: str) -> dict:
    """Speech -> English text -> translation -> speech, timing each stage in ms."""
    timings = {}

    start = time.perf_counter()
    english = await transcribe(audio)
    timings["speech_to_text_ms"] = round((time.perf_counter() - start) * 1000)

    start = time.perf_counter()
    translation = await translate(english, language)
    timings["translation_ms"] = round((time.perf_counter() - start) * 1000)

    start = time.perf_counter()
    speech = await synthesize(translation)
    timings["text_to_speech_ms"] = round((time.perf_counter() - start) * 1000)

    timings["total_ms"] = sum(timings.values())
    return {"english": english, "translation": translation, "audio": speech, "timings": timings}


@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/translate")
async def translate_file(
    file: UploadFile = File(...),
    target_language: str = Query("punjabi", enum=list(LANGUAGES)),
):
    """Upload a recording, get the translated speech back as MP3."""
    audio = await file.read()
    if not audio:
        raise HTTPException(status_code=400, detail="No audio file uploaded.")
    result = await process_clip(audio, target_language)
    if not result["audio"]:
        raise HTTPException(status_code=422, detail="No speech was recognised in the recording.")
    return Response(
        content=result["audio"],
        media_type="audio/mpeg",
        headers={
            "Content-Disposition": f"attachment; filename=translation_{target_language}.mp3",
            "X-English-Text": base64.b64encode(result["english"].encode()).decode(),
        },
    )


@app.websocket("/ws/live_translate/{language}")
async def live_translate(ws: WebSocket, language: str):
    await ws.accept()
    if language not in LANGUAGES:
        await ws.close(code=1008, reason="Invalid language")
        return

    await ws.send_json({"type": "status", "message": f"Connected for {language.title()}."})
    try:
        while True:
            clip = await ws.receive_bytes()
            if len(clip) < MIN_CLIP_BYTES:
                continue

            await ws.send_json({"type": "status", "message": "Translating..."})
            try:
                result = await process_clip(clip, language)
            except Exception as exc:  # keep the session alive if one clip fails
                await ws.send_json({"type": "error", "message": str(exc)[:200]})
                continue

            if not result["english"]:
                await ws.send_json({"type": "status", "message": "Listening..."})
                continue

            await ws.send_json({"type": "transcription", "english": result["english"]})
            await ws.send_json({"type": "translation", "text": result["translation"]})
            if result["audio"]:
                await ws.send_json(
                    {"type": "audio", "data": base64.b64encode(result["audio"]).decode()}
                )
            await ws.send_json({"type": "timings", **result["timings"]})
            await ws.send_json({"type": "status", "message": "Listening..."})
    except WebSocketDisconnect:
        pass
