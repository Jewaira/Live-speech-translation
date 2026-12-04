# Live Voice Translator (English → Hindi / Punjabi)

[![CI](https://github.com/Jewaira/Live-speech-translation/actions/workflows/ci.yml/badge.svg)](https://github.com/Jewaira/Live-speech-translation/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)

**Speak English into your browser and hear it back in Hindi or Punjabi a few seconds later, with the time each step took shown on screen.**

<!-- A short screen recording WITH sound works best here: upload it to YouTube and link it -->
▶️ **Demo video:** <!-- link -->

---

## How it works

```mermaid
sequenceDiagram
    participant B as Browser
    participant S as FastAPI (WebSocket)
    participant W as Whisper
    participant G as GPT
    participant T as Text-to-speech
    loop every 4 seconds
        B->>S: complete audio clip (WebM/MP4)
        S->>W: speech → English text
        S->>G: English → Hindi (Devanagari) or Punjabi (Gurmukhi)
        S->>T: translation → speech
        S-->>B: English, translation, MP3, timings
    end
    Note over B: clips play one after another
```

- The browser records **complete clips** (not slices of one long stream), so every clip can be decoded on its own.
- All OpenAI calls are **async**, so the server stays responsive while it waits.
- Each result includes **timings** for speech-to-text, translation and text-to-speech.
- If one clip fails, the session keeps going.

## Run it in 3 commands

```bash
git clone https://github.com/Jewaira/Live-speech-translation.git && cd Live-speech-translation
pip install -r requirements.txt && cp .env.sample .env   # add your OpenAI key to .env
uvicorn app:app                                          # open http://localhost:8000
```

Allow the microphone, pick a language and press **Start**.

## API

| Method | Endpoint | What it does |
| --- | --- | --- |
| GET | `/` | Web app |
| WS | `/ws/live_translate/{hindi\|punjabi}` | Send audio clips, receive transcription, translation, MP3 and timings |
| POST | `/translate?target_language=punjabi` | Upload a recording, get the translated MP3 back |
| GET | `/health` | Health check |

## Results

<!-- Run 20 sentences, then fill in from the timings shown on screen -->
| Stage | Median | 95th percentile |
| --- | --- | --- |
| Speech-to-text | | |
| Translation | | |
| Text-to-speech | | |
| **Total per clip** | | |

## Tests

```bash
pip install -r requirements.txt pytest httpx
pytest -q
```

The tests use a fake OpenAI client, so they need no API key. They cover the full pipeline, file-type detection, the WebSocket flow over several clips, ignoring silent clips, rejecting unknown languages, and the upload endpoint.

## Configuration

Set in `.env` (all optional except the key): `OPENAI_API_KEY`, `STT_MODEL` (default `whisper-1`), `TRANSLATION_MODEL` (default `gpt-4o-mini`), `TTS_MODEL` (default `tts-1`), `TTS_VOICE` (default `alloy`).

## Tech stack

FastAPI · WebSockets · OpenAI Whisper, GPT and TTS (async client) · MediaRecorder API · pytest · GitHub Actions

## Roadmap

- [ ] Voice activity detection, so clips split at pauses instead of every 4 seconds
- [ ] Stream the translation and speech as they're generated
- [ ] More languages
