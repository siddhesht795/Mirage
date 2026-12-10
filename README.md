# MIRAGE

MIRAGE is a voice and text AI assistant with an animated 3D avatar. Switch between **Companion**, **Teacher**, and **Assistant** as the conversation changes. With mood tracking enabled, MIRAGE estimates emotional tone from conversations, shows changes over time, and offers support when a pattern repeats.

![MIRAGE conversation workspace with the 3D avatar and three chat modes](docs/screenshots/conversation.png)

[Use MIRAGE](#use-mirage) · [Emotional Journey](#emotional-journey) · [System architecture](#system-architecture) · [Run locally](#run-locally) · [Development and tests](#development-and-tests)

## Use MIRAGE

1. Create an account, then open **Conversation**.
2. Pick a mode. The three modes use the same Groq chat model with different instructions and generation settings.
3. Send a message or use the microphone. You can mute spoken replies, stop playback, or press the microphone to interrupt and record.
4. Open **Mood patterns** and enable **Look for patterns in my conversations** if you want MIRAGE to build a mood history. Text and voice conversations in any mode can contribute.
5. Open **Emotional journey** from the sidebar. Choose **Sample data** to explore a populated chart, or **My conversations** to see your own observations.

| Mode | How it responds | Example message |
| --- | --- | --- |
| Companion | Listens first and asks a gentle follow-up. | “I feel nervous because my exam is tomorrow.” |
| Teacher | Explains the idea and works through a small example. | “Teach me recursion with a short Python example.” |
| Assistant | Leads with a concrete next step or checklist. | “Help me plan a two-hour revision session.” |

The attention camera is optional. Turn it on from the chat controls to see the camera preview and attention status. Turning it off or leaving chat closes the camera session.

## Emotional Journey

The chart uses the browser’s timezone. Hover over a dot to see **Mood** and **Major reason**, or expand the observations list under the chart to read the same information.

| Range | What a dot represents |
| --- | --- |
| **Day** | One scored observation at its local time. The date picker covers the last 30 days. |
| **Week** | One summary per observed day across the last 7 days, including today. |
| **Month** | One summary per observed day across the last 30 days, including today. |

Day view shows the estimated mood and the reason identified in the message, when available. Week and Month average each day’s scored observations. A day with substantial positive and negative signals can be labeled **Mixed**. The most frequent identified reason appears as the major reason, with ties labeled **Multiple reasons**. Days without scores leave gaps.

The screenshots below use the built-in fictional history. The sample points stay separate from account history.

| Day | Week |
| --- | --- |
| ![Day view with time markers and a mood and reason tooltip](docs/screenshots/journey-day.png) | ![Week view with daily summaries and a mood and reason tooltip](docs/screenshots/journey-week.png) |

![Month view with 30 daily mood points and a tooltip showing mood and major reason](docs/screenshots/journey-month.png)

### When a pattern repeats

- **Time of day:** Difficult mood signals on at least 3 separate days in the same two-hour window, and on at least 60% of observed days in that window over the last 14 days.
- **Weekday:** Difficult signals on at least 3 occurrences of the same weekday and at least 60% of its observed occurrences over the last 35 days.
- **Reason:** A reason associated with difficult signals on at least 3 separate days over the last 35 days can trigger a support suggestion when it comes up again.

Companion, Teacher, and Assistant all show support suggestions. **Helped**, **Didn’t help**, and **Skip** give MIRAGE feedback on the suggested action. A previously helpful action can be offered again when the reason recurs. Time and weekday reminders are opt-in and appear while chat is open.

## System architecture

```mermaid
flowchart LR
    Person["User"] --> Web["React UI · Three.js avatar · Recharts"]
    Web -->|"JWT-authenticated requests"| API["FastAPI"]
    API -->|"Accounts, settings, mood observations, feedback"| Mongo[("MongoDB")]
    API -->|"Retrieve conversation context"| Memory[("ChromaDB · MiniLM embeddings")]
    API -->|"Text or voice transcript + mode prompt"| Groq["Groq · chat and Whisper transcription"]
    API -->|"Analyze message in parallel"| Emotion["Local INT8 GoEmotions · ONNX Runtime"]
    API -->|"Spoken reply"| TTS["ElevenLabs · Edge TTS fallback"]
    Web -->|"Opt-in WebSocket"| Camera["OpenCV · MediaPipe attention camera"]
    API -->|"Replies, observations, and suggestions"| Web
```

### Conversation to support

```mermaid
flowchart TD
    Input["Text or microphone recording"] --> Type{"Voice?"}
    Type -->|"Yes"| STT["Groq Whisper transcription"]
    Type -->|"No"| Message["User message"]
    STT --> Message
    Message --> Chat["Groq: reply, personal mood flag, and reason category"]
    Message --> Local["GoEmotions: estimated emotion and tone"]
    Chat --> Reply["Return chat reply; synthesize audio for voice"]
    Chat --> Gate{"Tracking enabled, eligible personal message, and clear estimate?"}
    Local --> Gate
    Gate -->|"Yes"| Record["Store account-scoped mood observation"]
    Gate -->|"No"| Skip["Skip adding a trend observation"]
    Record --> Rules["Apply time, weekday, and reason rules"]
    Record --> Chart["Build Day, Week, and Month points"]
    Rules --> Support["Show relevant suggestion or opt-in in-app reminder"]
    Support --> Feedback["Save feedback for the next matching episode"]
```

| Stage | Technology | Entry point |
| --- | --- | --- |
| Conversation and persona | Groq chat API, default `openai/gpt-oss-120b` | [`ai_backend/rag.py`](ai_backend/rag.py) |
| Voice | Browser MediaRecorder, Groq `whisper-large-v3`, ElevenLabs or Edge TTS | [`ai_backend/speech_chat.py`](ai_backend/speech_chat.py), [`backend/tts.py`](backend/tts.py) |
| Mood estimate | Quantized RoBERTa GoEmotions on CPU, ONNX Runtime | [`ai_backend/local_emotion.py`](ai_backend/local_emotion.py) |
| Mood patterns and summaries | Python rules and local-calendar aggregation | [`backend/mood_trends.py`](backend/mood_trends.py), [`backend/mood_journey.py`](backend/mood_journey.py) |
| Account and storage | JWT, bcrypt, MongoDB via Motor, ChromaDB with MiniLM | [`auth/`](auth/), [`backend/mood_routes.py`](backend/mood_routes.py) |
| Avatar, chart, and camera | Three.js, Web Audio, Recharts, OpenCV, MediaPipe | [`frontend/src/`](frontend/src/), [`ai_backend/facing_screen.py`](ai_backend/facing_screen.py) |

## Run locally

The commands below use **Windows PowerShell**. You’ll need Python 3.12, Node.js with npm (verified on Node 24), a reachable MongoDB instance, and a Groq API key for chat and voice transcription.

### 1. Configure the project

From the project root, create a local `.env` using these placeholders:

```dotenv
GROQ_API_KEY=replace-with-your-groq-key
GROQ_CHAT_MODEL=openai/gpt-oss-120b
MONGODB_URI=mongodb://localhost:27017
MONGODB_DB_NAME=mirage_ai
JWT_SECRET_KEY=replace-with-a-long-random-secret
# Optional. Enables ElevenLabs speech synthesis.
# ELEVENLABS_API_KEY=replace-with-your-elevenlabs-key
```

Replace `MONGODB_URI` with your Atlas connection string if you use Atlas. The **Sample data** chart itself does not call Groq, but you still need MongoDB to sign in. Keep your local `.env` outside version control.

### 2. Start FastAPI

```powershell
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.windows.lock.txt
.\venv\Scripts\python.exe scripts/setup_emotion_model.py
.\start-backend.ps1
```

The setup script downloads the local emotion model once. MiniLM embeddings can also download on first use. Once dependencies and models are in place, run just `.\start-backend.ps1` on subsequent starts. API docs are at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

### 3. Start React

Open another PowerShell terminal at the project root:

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

Open [http://localhost:5173](http://localhost:5173) and register. If the UI cannot reach the API, verify both services are running on the listed ports. If sign-in fails, check the MongoDB URI and connectivity.

### Try your own mood observations

1. Enable tracking under **Mood patterns** and send a clear English message about how you feel and why. Try “I am nervous and scared about my exam tomorrow” or “I feel exhausted and low because I barely slept last night.”
2. Allow a few seconds for background analysis. Open **Emotional journey → My conversations → Day** and click **Refresh**.
3. Hover over any recorded points. Uncertain estimates may leave the history unchanged. To see a populated Week or Month right away, switch to **Sample data**. Repeating a message several times today does not satisfy a multi-day trend.

## Development and tests

```text
ai_backend/          Chat, speech requests, local emotion model, and camera
auth/                MongoDB account access, JWTs, and password hashing
backend/             FastAPI entry point, speech routes, and mood rules
frontend/            React app, 3D avatar, and Emotional Journey
scripts/             Local emotion model setup
tests/               Mood inference, background processing, and trend tests
docs/screenshots/    Images captured from the running app
```

From the project root, run the backend tests. Then run lint and the production build from `frontend`:

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests
cd frontend
npm.cmd run lint
npm.cmd run build
```

## Current limits

- Mood estimates describe emotional tone in English conversation text. They can miss sarcasm, mixed language, and context. They are not clinical assessments.
- Mood analysis runs in a bounded background queue. Points can appear after the reply, and an in-flight task may be lost on restart.
- Relevant past messages can be retrieved from the signed-in account’s ChromaDB memory and sent as context to Groq. The emotion classifier runs locally, while chat, transcription, and speech synthesis rely on their configured services.
- Reminders appear in the app. There is no push notification delivery while it is closed.

Documentation structure inspired by [Wait, Why?](https://github.com/SagarSawlani/Wait-Why).
