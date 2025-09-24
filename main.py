import os
import io
import requests
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.responses import StreamingResponse
import openai

# openai.api_key = os.getenv("OPENAI_API_KEY")

app = FastAPI(title="English↔Punjabi Translation API")

@app.post("/translate_mp3/")
async def translate_and_return_mp3(file: UploadFile = File(...)):
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="No audio file uploaded.")

    audio_buffer = io.BytesIO(data)
    audio_buffer.name = file.filename

    try:
        transcription = openai.Audio.transcribe(
            model="whisper-1",
            file=audio_buffer,
            response_format="json"
        )
        english_text = transcription["text"]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"STT error: {e}")

    try:
        chat_resp = openai.ChatCompletion.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": "Translate English to Punjabi."},
                {"role": "user", "content": english_text}
            ]
        )
        punjabi_text = chat_resp.choices[0].message.content.strip()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Translation error: {e}")

    try:
        tts_endpoint = "https://api.openai.com/v1/audio/speech"
        headers = {
            "Authorization": f"Bearer {openai.api_key}",
            "Content-Type": "application/json",
            "Accept": "audio/mpeg"
        }
        payload = {
            "model": "tts-1",
            "input": punjabi_text,
            "voice": "alloy",
            "format": "mp3"
        }
        response = requests.post(tts_endpoint, headers=headers, json=payload)
        response.raise_for_status()
        mp3_bytes = response.content
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"TTS error: {e}")

    return StreamingResponse(
        io.BytesIO(mp3_bytes),
        media_type="audio/mpeg",
        headers={"Content-Disposition": "attachment; filename=translation_punjabi.mp3"}
    )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
