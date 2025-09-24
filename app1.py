import asyncio
import base64
import io
import os
import requests
import openai
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse

# # Ensure your OpenAI API key is set in the environment
# openai.api_key = os.getenv("OPENAI_API_KEY")
# if not openai.api_key:
#     raise RuntimeError("Missing OPENAI_API_KEY environment variable")

# openai.api_key = os.getenv("OPENAI_API_KEY")


app = FastAPI(title="Live English Translation")

class AudioBuffer:
    def __init__(self, seconds: float = 4.0, sample_rate: int = 16000):
        self.buffer = io.BytesIO()
        self.max_bytes = int(seconds * sample_rate * 2)
    def add(self, chunk: bytes):
        self.buffer.write(chunk)
        if self.buffer.tell() >= self.max_bytes:
            data = self.buffer.getvalue()
            self.buffer = io.BytesIO()
            return data
        return None

async def transcribe(audio_bytes: bytes) -> str:
    bio = io.BytesIO(audio_bytes)
    bio.name = "audio.wav"
    resp = openai.Audio.transcribe(
        model="whisper-1",
        file=bio,
        response_format="json",
        language="en"
    )
    return resp.get("text", "").strip()

async def translate_to_hindi(en_text: str) -> str:
    if not en_text:
        return ""
    resp = openai.ChatCompletion.create(
        model="gpt-4",
        messages=[
            {"role": "system", "content": "Translate English to Hindi (Devanagari script). Only return the translation."},
            {"role": "user", "content": en_text}
        ],
        temperature=0.2,
        max_tokens=500
    )
    return resp.choices[0].message.content.strip()

async def translate_to_punjabi(en_text: str) -> str:
    if not en_text:
        return ""
    resp = openai.ChatCompletion.create(
        model="gpt-4",
        messages=[
            {"role": "system", "content": "Translate English to Punjabi (Gurmukhi script). Only return the translation."},
            {"role": "user", "content": en_text}
        ],
        temperature=0.2,
        max_tokens=500
    )
    return resp.choices[0].message.content.strip()

async def synthesize(text: str) -> bytes:
    if not text:
        return b""
    resp = requests.post(
        "https://api.openai.com/v1/audio/speech",
        headers={
            "Authorization": f"Bearer {openai.api_key}",
            "Content-Type": "application/json"
        },
        json={
            "model": "tts-1",
            "input": text,
            "voice": "alloy",
            "response_format": "mp3"
        }
    )
    return resp.content if resp.status_code == 200 else b""

@app.websocket("/ws/live_translate/{target_language}")
async def live_translate(ws: WebSocket, target_language: str):
    await ws.accept()
    buffer = AudioBuffer()
    if target_language not in ["hindi", "punjabi"]:
        await ws.close(code=1008, reason="Invalid language")
        return
    try:
        await ws.send_json({"type": "status", "message": f"Connected for {target_language.title()} translation."})
        while True:
            data = await ws.receive()
            if data.get("type") == "websocket.disconnect":
                break
            chunk = data.get("bytes")
            if not chunk:
                continue

            segment = buffer.add(chunk)
            if not segment:
                continue

            await ws.send_json({"type": "status", "message": "Transcribing..."})
            en_text = await transcribe(segment)
            await ws.send_json({"type": "transcription", "english": en_text})

            await ws.send_json({"type": "status", "message": f"Translating to {target_language.title()}..."})
            if target_language == "hindi":
                translated = await translate_to_hindi(en_text)
                await ws.send_json({"type": "translation", "hindi": translated})
            else:
                translated = await translate_to_punjabi(en_text)
                await ws.send_json({"type": "translation", "punjabi": translated})

            await ws.send_json({"type": "status", "message": "Synthesizing audio..."})
            audio_bytes = await synthesize(translated)
            if audio_bytes:
                b64 = base64.b64encode(audio_bytes).decode()
                await ws.send_json({"type": "audio", "data": b64})

            await ws.send_json({"type": "status", "message": "Awaiting more speech..."})

    except WebSocketDisconnect:
        pass
    except Exception as e:
        reason = str(e)[:100]  # truncate to avoid control frame too long
        await ws.close(code=1011, reason=reason)

@app.get("/")
async def index():
    return HTMLResponse("""
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Live English Translation</title>
<style>
  body { font-family: sans-serif; max-width: 700px; margin: 50px auto; text-align: center; background: #f5f5f5; padding: 20px; }
  .container { background: #fff; padding: 30px; border-radius: 8px; box-shadow: 0 4px 6px rgba(0,0,0,0.1); }
  .language-selection, .recording-section { margin-top: 20px; }
  .language-buttons button, .control-btn { padding: 12px 20px; margin: 5px; font-size: 16px; cursor: pointer; border-radius: 6px; border: none; }
  .lang-btn { background: #007bff; color: #fff; }
  .lang-btn.selected { background: #0056b3; }
  #start { background: #28a745; color: #fff; }
  #stop { background: #dc3545; color: #fff; }
  #stop:disabled { background: #aaa; cursor: not-allowed; }
  #status { margin: 15px 0; padding: 10px; background: #e9ecef; border-radius: 4px; }
  .box { margin: 20px 0; padding: 15px; background: #fafafa; border-radius: 4px; text-align: left; }
  audio { width: 100%; margin-top: 15px; }
</style>
</head>
<body>
  <div class="container">
    <h1>🎙️ Live English Translation</h1>
    <div class="language-selection" id="langSelection">
      <h3>Select Target Language</h3>
      <div class="language-buttons">
        <button class="lang-btn" data-lang="hindi">Hindi (हिन्दी)</button>
        <button class="lang-btn" data-lang="punjabi">Punjabi (ਪੰਜਾਬੀ)</button>
      </div>
    </div>
    <div class="recording-section" id="recordingSection" style="display:none;">
      <div id="status">Select a language to begin</div>
      <button id="start" class="control-btn">Start Recording</button>
      <button id="stop" class="control-btn" disabled>Stop Recording</button>
      <div id="transcript" class="box" style="display:none;">
        <strong>English:</strong><p id="en_text"></p>
      </div>
      <div id="translation" class="box" style="display:none;">
        <strong>Translation (<span id="target_lang"></span>):</strong><p id="translated_text"></p>
      </div>
      <audio id="player" controls style="display:none;"></audio>
    </div>
  </div>
<script>
let ws, recorder, stream, selectedLanguage = null;
const langSel = document.getElementById('langSelection');
const recSec = document.getElementById('recordingSection');
const statusDiv = document.getElementById('status');
const startBtn = document.getElementById('start');
const stopBtn = document.getElementById('stop');
const enBox = document.getElementById('transcript');
const trBox = document.getElementById('translation');
const enText = document.getElementById('en_text');
const trText = document.getElementById('translated_text');
const targetLang = document.getElementById('target_lang');
const player = document.getElementById('player');

function setStatus(msg){ statusDiv.textContent = msg; }
function resetUI(){
  langSel.style.display='block'; recSec.style.display='none';
  document.querySelectorAll('.lang-btn').forEach(b=>b.classList.remove('selected'));
  selectedLanguage = null; setStatus('Select a language to begin');
  enBox.style.display='none'; trBox.style.display='none'; player.style.display='none';
  enText.textContent=''; trText.textContent='';
}

document.querySelectorAll('.lang-btn').forEach(btn=>{
  btn.addEventListener('click',()=>{
    document.querySelectorAll('.lang-btn').forEach(b=>b.classList.remove('selected'));
    btn.classList.add('selected');
    selectedLanguage = btn.dataset.lang;
    targetLang.textContent = selectedLanguage.charAt(0).toUpperCase()+selectedLanguage.slice(1);
    langSel.style.display='none'; recSec.style.display='block';
    setStatus(`Ready to translate to ${targetLang.textContent}`);
  });
});

function connect(){
  if(!selectedLanguage) return alert('Select a language first');
  ws = new WebSocket(`${location.protocol==='https:'?'wss':'ws'}://${location.host}/ws/live_translate/${selectedLanguage}`);
  ws.onopen = ()=> setStatus(`Connected for ${targetLang.textContent}`);
  ws.onmessage = e=>{
    const d = JSON.parse(e.data);
    if(d.type==='status') setStatus(d.message);
    if(d.type==='transcription'){ enBox.style.display='block'; enText.textContent=d.english; }
    if(d.type==='translation'){ trBox.style.display='block'; trText.textContent=d.hindi||d.punjabi||''; }
    if(d.type==='audio'){
      const bin=atob(d.data), arr=new Uint8Array(bin.length);
      for(let i=0;i<bin.length;i++) arr[i]=bin.charCodeAt(i);
      const blob=new Blob([arr],{type:'audio/mp3'});
      player.src=URL.createObjectURL(blob); player.style.display='block'; player.play();
      setTimeout(()=>{
        if(ws.readyState===1) ws.close();
        resetUI();
      },4000);
    }
  };
  ws.onclose = ()=> setStatus('Disconnected');
  ws.onerror = ()=> setStatus('Connection Error');
}

startBtn.onclick = async ()=>{
  if(!selectedLanguage) return;
  connect();
  try{
    stream = await navigator.mediaDevices.getUserMedia({audio:{sampleRate:16000,channelCount:1}});
    recorder = new MediaRecorder(stream,{mimeType:'audio/webm;codecs=opus'});
    recorder.ondataavailable = e=>{ if(ws.readyState===1) ws.send(e.data) };
    recorder.start(500);
    startBtn.disabled=true; stopBtn.disabled=false;
  }catch{
    setStatus('Microphone access error');
  }
};

stopBtn.onclick = ()=>{
  recorder?.stop(); stream?.getTracks().forEach(t=>t.stop()); ws?.close();
  startBtn.disabled=false; stopBtn.disabled=true; resetUI();
};

document.addEventListener('keydown',e=>{
  if(e.key==='Escape'){ ws?.close(); resetUI(); }
});
</script>
</body>
</html>
""")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app1", host="0.0.0.0", port=8000, reload=True)
