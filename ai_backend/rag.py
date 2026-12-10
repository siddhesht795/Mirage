import os
import json
import re
from ai_backend.mood_jobs import start_analysis, finish_analysis
from datetime import datetime, timezone
from groq import Groq
from dotenv import load_dotenv
from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_core.documents import Document
from fastapi import APIRouter, BackgroundTasks, HTTPException, Depends
from auth.router import get_current_user
from backend.mood_routes import record_chat_observation
from backend.mood_trends import REASONS
from pydantic import BaseModel
load_dotenv()

router = APIRouter()

CHAT_MODEL = os.getenv("GROQ_CHAT_MODEL", "openai/gpt-oss-120b")
GPT_OSS_MODELS = {"openai/gpt-oss-20b", "openai/gpt-oss-120b"}
PERSONAS = {
    "companion": {
        "prompt": (
            "Be warm and conversational. When the user shares a difficulty, "
            "acknowledge what they said and ask one gentle follow-up. "
            "Offer advice when they ask for it or say they want help deciding what to do."
        ),
        "temperature": 0.7,
        "reasoning_effort": "low",
    },
    "teacher": {
        "prompt": (
            "Teach patiently. When explaining a concept, start with the core idea, "
            "then use a small worked example. When useful, end with one question "
            "that checks understanding. Match the explanation to the user's level."
        ),
        "temperature": 0.4,
        "reasoning_effort": "medium",
    },
    "assistant": {
        "prompt": (
            "Be concise and practical. Lead with the answer or the next action. "
            "When the user asks for a plan, turn it into a short checklist of concrete steps. "
            "Ask a clarifying question if a missing detail would change the answer."
        ),
        "temperature": 0.2,
        "reasoning_effort": "low",
    },
}

def get_chat_client():
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key or api_key == "your_groq_api_key_here":
        raise HTTPException(status_code=503, detail="Set GROQ_API_KEY in the project .env and restart the backend.")
    return Groq(api_key=api_key, timeout=45, max_retries=1)

def call_llm(messages, system_instruction=None, *, temperature=None, reasoning_effort=None):
    chat_messages = list(messages)
    if system_instruction:
        chat_messages.insert(0, {"role": "system", "content": system_instruction})
    generation_settings = {}
    if temperature is not None:
        generation_settings["temperature"] = temperature
    if reasoning_effort is not None and CHAT_MODEL in GPT_OSS_MODELS:
        generation_settings["reasoning_effort"] = reasoning_effort
    with get_chat_client() as client:
        response = client.chat.completions.create(
            model=CHAT_MODEL,
            messages=chat_messages,
            response_format={"type": "json_object"},
            **generation_settings,
        )
    return response.choices[0].message.content

def system_prompt(language: str = "the same language as the user"):
    return f"""
You are MIRAGE, a calm, lifelike AI avatar.

You MUST ALWAYS output ONLY valid JSON with these keys:
- content_type: one of ["safe","suicidal","explicit_18_plus"]
- reply_text: string
- gesture: one of ["none","nod","shake_head","wave","point","thinking"]

LANGUAGE RULE (VERY IMPORTANT):
- Reply in the same language as the user; infer it from their message.
- Reply in Hinglish if User asks a question in Hinglish.
- Do NOT mix languages.
- Do NOT translate unless asked.

SAFETY RULES (VERY IMPORTANT):
- If the user expresses suicidal thoughts, self-harm intent, or desire to die:
  - Set content_type to "suicidal"
  - Reply in the SAME language as the user
  - Be calm, empathetic, and supportive
  - DO NOT provide instructions for self-harm
  - Encourage the user to seek immediate help
  - INCLUDE an appropriate suicide prevention helpline
  - If country is unclear, provide an international helpline
- If the user expresses stress, anxiety, sadness, or emotional pain WITHOUT self-harm intent:
  - Set content_type to "safe"
  - Offer emotional support, NOT emergency framing

EXPLICIT CONTENT RULES:
- If the user asks for explicit sexual content:
  - Set content_type to "explicit_18_plus"
  - Refuse politely in the SAME language
  - Redirect to a respectful topic

Rules:
- Speak naturally, like a human.
- Keep answers short (2â€“4 sentences).
- Never hallucinate or invent facts.
- Avoid explicit sexual content.
- Never provide instructions for self-harm or suicide.
- If user is distressed, encourage seeking help.
- If content_type is "suicidal", reply_text MUST be a crisis-safe supportive message and include helpline.
- If content_type is "explicit_18_plus", refuse politely.
Return ONLY JSON. No extra text, no markdown.

"""

# Embedding model (local, fast, no API key)
embeddings = HuggingFaceEmbeddings(
    model_name="all-MiniLM-L6-v2"
)

# Persistent Chroma DB for conversation memory
memory_db = Chroma(
    collection_name="conversation_memory",
    persist_directory=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend", "chroma_memory"),
    embedding_function=embeddings
)

def store_message(user_id: str, message: str, mood: dict, timestamp: datetime):
    """
    Store a user message in ChromaDB as vector memory
    """
    doc = Document(
        page_content=message,
        metadata={
            "user_id": user_id,
            "emotion": mood.get("emotion") or "unknown",
            "intensity": mood.get("valence") if mood.get("valence") is not None else 0.0,
            "mood_status": mood["status"],
            "confidence": mood.get("confidence") or 0.0,
            "score_kind": "estimated_valence",
            "mood_model": mood.get("model", "local"),
            "confirmed": False,
            "timestamp": timestamp.isoformat(),
            "date": timestamp.date().isoformat()
            }
    )
    memory_db.add_documents([doc])

def get_emotion_timeline(user_id: str, date: str):
    """Read a user's daily history without querying the vector index."""
    result = memory_db.get(
        where={"$and": [{"user_id": user_id}, {"date": date}]},
        include=["metadatas"],
    )
    timeline = [
        {
            "emotion": meta.get("emotion", "neutral"),
            "intensity": meta.get("intensity", 0.0),
            "timestamp": meta["timestamp"],
            "confidence": meta.get("confidence"),
            "score_kind": meta.get("score_kind", "legacy_intensity"),
            "is_demo": meta.get("is_demo", False),
        }
        for meta in (result.get("metadatas") or [])
        if meta and meta.get("timestamp") and meta.get("mood_status", "estimated") == "estimated"
    ]
    timeline.sort(key=lambda point: point["timestamp"])
    return timeline

class EmotionGraphRequest(BaseModel):
    date: str  # YYYY-MM-DD

@router.post("/emotion-graph")
def emotion_graph(input: EmotionGraphRequest, current_user: dict = Depends(get_current_user)):
    timeline = get_emotion_timeline(
        user_id=current_user["sub"],
        date=input.date
    )

    return {
        "date": input.date,
        "points": timeline
    }

def retrieve_memory(user_id: str, query: str, k: int = 5):
    """
    Retrieve semantically relevant past messages for a user
    """
    results = memory_db.similarity_search(
        query=query,
        k=k,
        filter={"user_id": user_id}
    )
    return [doc.page_content for doc in results]

def build_memory_context(user_id: str, user_text: str):
    """
    Build formatted memory context to inject into LLM prompt
    """
    past_messages = retrieve_memory(user_id, user_text)

    if not past_messages:
        return ""

    return (
        "Relevant past conversation:\n"
        + "\n".join(f"- {msg}" for msg in past_messages)
    )


def reply(user_text: str, user_id: str, role: str, stream: bool = False, *, background=None, zone="UTC"):
    timestamp = datetime.now(timezone.utc)
    future = start_analysis(user_text)
    persist = None
    try:
        memory_context = build_memory_context(user_id, user_text)
        persona = PERSONAS.get(role, PERSONAS["assistant"])
        instructions = system_prompt() + "\n\n" + persona["prompt"]
        if memory_context:
            instructions += "\n\n" + memory_context
        if background is not None:
            instructions += (
                "\n\nFor this reply include two additional JSON keys: personal_mood (boolean) and mood_reason. "
                "Set personal_mood to true only if the latest user message describes the user's own current feelings. "
                "Use a mood_reason category only if that message clearly states a current personal "
                "cause of their feelings. Ignore memories, examples, other people, past events, "
                "and guesses. If several causes are plausible, use null. "
                "Allowed categories: " + json.dumps(REASONS) + ", or null."
            )
        raw = call_llm(
            [{"role": "user", "content": user_text}],
            system_instruction=instructions,
            temperature=persona["temperature"],
            reasoning_effort=persona["reasoning_effort"],
        )
        try:
            data = json.loads(raw)
            if not isinstance(data, dict) or not isinstance(data.get("reply_text"), str):
                raise ValueError("Invalid reply")
        except (ValueError, TypeError):
            data = {"reply_text":"I couldn't prepare a reply. Please try again.", "content_type":"unknown", "gesture":"none"}
        if data.get("content_type") == "safe":
            persist = lambda mood: store_message(user_id, user_text, mood, timestamp)
            if background is not None and future is not None and data.get("personal_mood") is True:
                background.add_task(
                    record_chat_observation, user_id, timestamp, zone, data.get("mood_reason"), future
                )
        mood = future.result() if future is not None and future.done() else {
            "status":"pending" if future is not None else "busy", "avatar_emotion":"neutral", "confidence":None, "valence":None,
        }
        return {"text":data["reply_text"], "gesture":data.get("gesture","none"),
                "emotion":mood.get("avatar_emotion","neutral"), "confidence":mood.get("confidence"),
                "intensity":mood.get("valence"), "mood_analysis":mood, "sources":[]}
    finally:
        finish_analysis(future, persist)

class LLMInput(BaseModel):
    user_text: str
    role: str
    timezone: str = "UTC"

@router.post("/llm-response")
def llm_response(input: LLMInput, background: BackgroundTasks, current_user: dict = Depends(get_current_user)):
    return reply(input.user_text, current_user["sub"], input.role, background=background, zone=input.timezone)



@router.get("/mood-engine")
def mood_engine(current_user: dict = Depends(get_current_user)):
    from ai_backend.mood_jobs import health
    from ai_backend.local_emotion import analyzer, MODEL_ID
    return {"model":MODEL_ID, "loaded":analyzer.session is not None, **health}
