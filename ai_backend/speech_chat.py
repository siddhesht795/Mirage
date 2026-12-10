from fastapi import APIRouter, BackgroundTasks, UploadFile, File, Form, Depends
from fastapi.concurrency import run_in_threadpool
import tempfile, os, base64
from auth.router import get_current_user
from ai_backend.rag import reply
from backend.tts import tts_bytes
from backend.stt import transcribe_with_groq

router = APIRouter()

@router.post("/speech-chat")
async def speech_chat(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    role: str = Form("assistant"),
    gender: str = Form("female"),
    timezone: str = Form("UTC"),
    current_user: dict = Depends(get_current_user),
):
    suffix = os.path.splitext(file.filename or "recording.webm")[1] or ".webm"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(await file.read())
        audio_path = tmp.name
    try:
        transcript = await run_in_threadpool(transcribe_with_groq, os.getenv("GROQ_API_KEY"), audio_path, "whisper-large-v3")
        llm_result = await run_in_threadpool(
            reply, transcript, current_user["sub"], role, background=background, zone=timezone
        )
        audio_bytes = await tts_bytes(llm_result["text"], gender=gender)
        return {"transcript": transcript, "llm": llm_result, "audio_b64": base64.b64encode(audio_bytes).decode("utf-8")}
    finally:
        os.remove(audio_path)
