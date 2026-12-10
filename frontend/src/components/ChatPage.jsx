import { apiFetch } from '../api';
import { useState, useRef, useEffect } from "react";
import { Button } from "./ui/Button";
import { Input } from "./ui/Input";
import { ScrollArea } from "./ui/ScrollArea";
import { SendIcon, Loader2Icon, MicIcon, Volume2Icon, VolumeXIcon, CameraIcon, CameraOffIcon } from "./Icons";
import RoleSelector from "./RoleSelector";
import AvatarScene from "../AvatarScene";
import MoodCheckin from "./MoodCheckin";


// Mood colors for UI elements (matching AvatarScene)
const MOOD_UI_COLORS = {
  neutral: { accent: "#a78bfa", bg: "rgba(167,139,250,0.1)" },
  happy: { accent: "#fbbf24", bg: "rgba(251,191,36,0.1)" },
  sad: { accent: "#60a5fa", bg: "rgba(96,165,250,0.1)" },
  angry: { accent: "#f87171", bg: "rgba(248,113,113,0.1)" },
  excited: { accent: "#f472b6", bg: "rgba(244,114,182,0.1)" },
  calm: { accent: "#34d399", bg: "rgba(52,211,153,0.1)" },
  confused: { accent: "#fcd34d", bg: "rgba(252,211,77,0.1)" },
  thinking: { accent: "#818cf8", bg: "rgba(129,140,248,0.1)" },
};

// Simple mood detection from text
const detectMoodFromText = (text) => {
  const lowerText = text.toLowerCase();

  // Happy indicators
  if (/\b(happy|glad|great|awesome|wonderful|excited|amazing|love|yay|haha|lol|:D|:\)|good)\b/.test(lowerText)) {
    return "happy";
  }
  // Sad indicators
  if (/\b(sad|unhappy|depressed|down|crying|tears|miss|lonely|sorry|unfortunately)\b/.test(lowerText)) {
    return "sad";
  }
  // Angry indicators
  if (/\b(angry|mad|furious|hate|annoyed|frustrated|pissed|upset|damn|ugh)\b/.test(lowerText)) {
    return "angry";
  }
  // Excited indicators
  if (/\b(excited|thrilled|can't wait|omg|wow|incredible|fantastic)\b/.test(lowerText)) {
    return "excited";
  }
  // Confused indicators
  if (/\b(confused|don't understand|what\?|huh|unclear|lost|puzzled|\?{2,})\b/.test(lowerText)) {
    return "confused";
  }
  // Calm indicators
  if (/\b(calm|relaxed|peaceful|chill|zen|okay|fine|alright)\b/.test(lowerText)) {
    return "calm";
  }

  return "neutral";
};

export default function ChatPage() {
  const [isTyping, setIsTyping] = useState(false);
  const [currentMood, setCurrentMood] = useState("neutral");

  const [messages, setMessages] = useState([
    {
      id: "1",
      text: "Hello! I'm excited to chat with you today.",
      sender: "bot",
      timestamp: new Date(),
      mood: "happy",
    },
  ]);
  const [inputValue, setInputValue] = useState("");
  const [role, setRole] = useState("companion");
  const [isLoading, setIsLoading] = useState(false);
  const [avatarState, setAvatarState] = useState("idle");
  const [avatarGender, setAvatarGender] = useState("female");
  const [isMuted, setIsMuted] = useState(false); // Mute state
  const [isCameraEnabled, setIsCameraEnabled] = useState(false); // Camera starts off; enabling opens an owned session
  const [attentionStatus, setAttentionStatus] = useState("LOOKING");

  // SPEAKING MIC - State for microphone recording
  const [isMicRecording, setIsMicRecording] = useState(false);
  const scrollRef = useRef(null);

  // SPEAKING MIC - Refs for audio recording
  const mediaRecorderRef = useRef(null);
  const audioChunksRef = useRef([]);
  const currentAudioRef = useRef(null); // Ref to hold current audio object
  const wasPlayingRef = useRef(false); // Track if audio was playing before looking away

  const [cameraFrame, setCameraFrame] = useState(null);
  const [cameraError, setCameraError] = useState('');
  useEffect(() => {
    if (!isCameraEnabled) return;
    let active = true;
    const socket = new WebSocket('ws://localhost:8000/ws/attention');
    socket.onopen = () => {
      if (!active) { socket.close(); return; }
      socket.send(JSON.stringify({token: localStorage.getItem('auth_token')}));
    };
    socket.onmessage = event => {
      if (!active) return;
      const data = JSON.parse(event.data);
      setAttentionStatus(data.status);
      if (data.frame) setCameraFrame('data:image/jpeg;base64,' + data.frame);
    };
    socket.onclose = () => {
      if (active) {
        setIsCameraEnabled(false);
        setCameraFrame(null);
        setAttentionStatus('LOOKING');
        setCameraError('Camera disconnected. Enable attention tracking to try again.');
      }
    };
    const close = () => { active = false; socket.close(); };
    window.addEventListener('pagehide', close);
    return () => { window.removeEventListener('pagehide', close); close(); };
  }, [isCameraEnabled]);

  // Handle auto-pause/resume based on attention
  useEffect(() => {
    if (currentAudioRef.current) {
      if (attentionStatus === "NOT_LOOKING" || attentionStatus === "NO_FACE") {
        // Only pause if camera is enabled (if disabled, we assume user wants audio to play freely or we don't track)
        if (isCameraEnabled && !currentAudioRef.current.paused) {
          currentAudioRef.current.pause();
          wasPlayingRef.current = true;
          setAvatarState("idle"); // Pause animation
        }
      } else if (attentionStatus === "LOOKING") {
        if (wasPlayingRef.current && !isMuted) {
          currentAudioRef.current.play().catch(e => console.error("Resume error", e));
          wasPlayingRef.current = false;
          setAvatarState("talking"); // Resume animation
        }
      }
    }
  }, [attentionStatus, isCameraEnabled, isMuted]);

  // Auto-scroll to latest message
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages, isTyping]);

  // Load voices on mount
  useEffect(() => {
    const loadVoices = () => {
      window.speechSynthesis.getVoices();
    };
    loadVoices();
    window.speechSynthesis.onvoiceschanged = loadVoices;
  }, []);

  // Update avatar mood when currentMood changes
  useEffect(() => {
    if (window.setMood) {
      window.setMood(currentMood);
    }
  }, [currentMood]);

  const playbackVersion = useRef(0);
  const playbackUrl = useRef(null);
  const speechAbort = useRef(null);
  const mutedRef = useRef(isMuted);
  const mountedRef = useRef(true);
  const [audioNotice, setAudioNotice] = useState('');
  const [isPreparingAudio, setIsPreparingAudio] = useState(false);
  mutedRef.current = isMuted;

  const stopSpeaking = () => {
    playbackVersion.current += 1;
    speechAbort.current?.abort();
    speechAbort.current = null;
    const audio = currentAudioRef.current;
    currentAudioRef.current = null;
    if (audio) { audio.onended = null; audio.onerror = null; audio.onpause = null; audio.onplay = null; audio.pause(); audio.removeAttribute('src'); audio.load(); }
    if (playbackUrl.current) URL.revokeObjectURL(playbackUrl.current);
    playbackUrl.current = null;
    wasPlayingRef.current = false;
    window.stopLipSync?.();
    if (mountedRef.current) { setAvatarState('idle'); setIsPreparingAudio(false); }
  };

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      stopSpeaking();
      const recorder = mediaRecorderRef.current;
      if (recorder) { recorder.onstop = null; recorder.ondataavailable = null; if (recorder.state === 'recording') recorder.stop(); recorder.stream.getTracks().forEach(track => track.stop()); }
    };
  }, []);

  const playAudioBlob = async (blob, version) => {
    if (!mountedRef.current || version !== playbackVersion.current || mutedRef.current) return;
    const url = URL.createObjectURL(blob);
    playbackUrl.current = url;
    const audio = new Audio(url);
    currentAudioRef.current = audio;
    audio.onplay = () => { window.startLipSync?.(); setAvatarState('talking'); };
    audio.onpause = () => { window.stopLipSync?.(); setAvatarState('idle'); };
    audio.onended = stopSpeaking;
    audio.onerror = () => { stopSpeaking(); setAudioNotice('Audio could not play. The reply is available above.'); };
    try { await audio.play(); }
    catch { if (version === playbackVersion.current) { stopSpeaking(); setAudioNotice('Your browser could not play audio. The reply is available above.'); } }
  };

  const speakText = async (text) => {
    stopSpeaking();
    setAudioNotice('');
    if (mutedRef.current) return;
    const version = playbackVersion.current;
    const controller = new AbortController();
    speechAbort.current = controller;
    setIsPreparingAudio(true);
    try {
      const response = await apiFetch('http://localhost:8000/tts', {method:'POST', signal:controller.signal, headers:{'Content-Type':'application/json'}, body:JSON.stringify({text,gender:avatarGender})});
      if (!response.ok) throw new Error('Audio generation failed');
      const blob = await response.blob();
      if (version === playbackVersion.current) setIsPreparingAudio(false);
      await playAudioBlob(blob, version);
    } catch (error) { if (error.name !== 'AbortError' && version === playbackVersion.current && mountedRef.current) { stopSpeaking(); setAudioNotice('Voice is unavailable. You can still read the reply.'); } }
  };

  const playBase64Audio = async (encoded) => {
    stopSpeaking();
    setAudioNotice('');
    const bytes = Uint8Array.from(atob(encoded), char => char.charCodeAt(0));
    await playAudioBlob(new Blob([bytes], {type:'audio/mpeg'}), playbackVersion.current);
  };

  // SPEAKING MIC - Start recording audio from microphone
  const startRecording = async () => {
    stopSpeaking();
    setAudioNotice('');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!mountedRef.current) { stream.getTracks().forEach(track => track.stop()); return; }
      const mimeType = ['audio/webm','audio/mp4'].find(type => MediaRecorder.isTypeSupported(type));
      const mediaRecorder = new MediaRecorder(stream, mimeType ? {mimeType} : undefined);

      mediaRecorderRef.current = mediaRecorder;
      audioChunksRef.current = [];

      mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          audioChunksRef.current.push(event.data);
        }
      };

      mediaRecorder.onstop = async () => {
        // Stop all tracks to release microphone
        stream.getTracks().forEach(track => track.stop());

        // Create audio blob from recorded chunks
        const audioBlob = new Blob(audioChunksRef.current, { type: mediaRecorder.mimeType });

        // Process the recorded audio
        await processSpeechChat(audioBlob);
      };

      mediaRecorder.start();
      setIsMicRecording(true);
    } catch (error) {
      console.error("Error accessing microphone:", error);
      setAudioNotice("Microphone unavailable. Allow microphone access in your browser, or type a message.");
    }
  };

  // SPEAKING MIC - Stop recording
  const stopRecording = () => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state === "recording") {
      mediaRecorderRef.current.stop();
      setIsMicRecording(false);
    }
  };

  // SPEAKING MIC - Toggle recording
  const toggleRecording = () => {
    if (isMicRecording) {
      stopRecording();
    } else {
      startRecording();
    }
  };

  // SPEAKING MIC - Process recorded audio through speech-chat endpoint
  const processSpeechChat = async (audioBlob) => {
    setIsLoading(true);
    setAvatarState("thinking");
    setIsTyping(true);

    // Set thinking mood
    if (window.setMood) {
      window.setMood("thinking");
    }

    try {
      // Create form data with audio file
      const formData = new FormData();
      formData.append("file", audioBlob, audioBlob.type.includes("mp4") ? "recording.mp4" : "recording.webm");
      formData.append("role", role);
      formData.append("timezone", Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC");
      formData.append("gender", avatarGender); // Pass current avatar gender

      // Send to backend speech-chat endpoint
      const response = await apiFetch("http://localhost:8000/speech-chat", {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();

      // Extract response data
      const { transcript, llm, audio_b64 } = data;

      // Detect mood from user's transcribed message
      const userMood = detectMoodFromText(transcript);

      // Add user message (transcribed text)
      const userMessage = {
        id: Date.now().toString(),
        text: transcript,
        sender: "user",
        timestamp: new Date(),
        mood: userMood,
      };
      setMessages((prev) => [...prev, userMessage]);

      // Update mood from LLM response emotion
      const responseMood = llm.emotion || "neutral";
      setCurrentMood(responseMood);
      setExpressionForMood(responseMood);

      // Add bot message
      const botMessage = {
        id: (Date.now() + 1).toString(),
        text: llm.text,
        moodAnalysis: llm.mood_analysis,
        sender: "bot",
        timestamp: new Date(),
        mood: responseMood,
      };
      setMessages((prev) => [...prev, botMessage]);

      setIsTyping(false);
      setIsLoading(false);

      // Play the audio response with lip sync
      if (audio_b64) {
        await playBase64Audio(audio_b64);
      } else {
        // Fallback to browser TTS if no audio
        speakText(llm.text);
      }

    } catch (error) {
      console.error("Speech chat error:", error);
      setIsTyping(false);
      setIsLoading(false);
      setAvatarState("idle");

      // Add error message to chat
      const errorMessage = {
        id: Date.now().toString(),
        text: "Sorry, there was an error processing your voice message. Please try again.",
        sender: "bot",
        timestamp: new Date(),
        mood: "neutral",
      };
      setMessages((prev) => [...prev, errorMessage]);
    }
  };

  // Set avatar expression based on mood
  const setExpressionForMood = (mood) => {
    if (window.setExpression) {
      switch (mood) {
        case "happy":
        case "excited":
          window.setExpression("happy");
          break;
        case "angry":
          window.setExpression("angry");
          break;
        case "sad":
        case "confused":
        case "neutral":
        case "calm":
        default:
          window.setExpression("neutral");
      }
    }
  };

  // Handle role change
  const handleRoleChange = (newRole) => {
    setRole(newRole);
    // Set initial mood based on role
    if (newRole === "companion") {
      setCurrentMood("happy");
      setExpressionForMood("happy");
    } else {
      setCurrentMood("neutral");
      setExpressionForMood("neutral");
    }
  };

  // Handle avatar gender toggle
  const toggleAvatarGender = () => {
    const newGender = avatarGender === "female" ? "male" : "female";
    setAvatarGender(newGender);
    if (window.setGender) {
      window.setGender(newGender);
    }
  };

  // Handle Mute Toggle
  const toggleMute = () => { stopSpeaking(); setIsMuted(value => !value); };

  // Handle Camera Toggle
  const toggleCamera = () => {
    setCameraError('');
    setCameraFrame(null);
    setAttentionStatus('LOOKING');
    setIsCameraEnabled(value => !value);
  };

  // Handle send message
  const handleSendMessage = async (e) => {
    e.preventDefault();

    if (!inputValue.trim() || isLoading || isMicRecording) return;
    stopSpeaking();

    // Detect mood from user's message
    const detectedMood = detectMoodFromText(inputValue);
    setCurrentMood(detectedMood);
    setExpressionForMood(detectedMood);

    // Add user message
    const userMessage = {
      id: Date.now().toString(),
      text: inputValue,
      sender: "user",
      timestamp: new Date(),
      mood: detectedMood,
    };

    setMessages((prev) => [...prev, userMessage]);
    setInputValue("");
    setIsLoading(true);
    setAvatarState("thinking");
    setIsTyping(true);

    // Set thinking mood
    if (window.setMood) {
      window.setMood("thinking");
    }

    try {
      const response = await apiFetch("http://localhost:8000/llm-response", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          user_text: inputValue,
          role: role,
          timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
        }),
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const llm = await response.json();

      // Determine response mood
      // Use emotion from backend, or fallback to happy/neutral
      const responseMood = llm.emotion || "neutral";
      setCurrentMood(responseMood);
      setExpressionForMood(responseMood);

      const botMessage = {
        id: (Date.now() + 1).toString(),
        text: llm.text,
        moodAnalysis: llm.mood_analysis,
        sender: "bot",
        timestamp: new Date(),
        mood: responseMood,
      };

      setMessages((prev) => [...prev, botMessage]);
      setIsLoading(false);

      // Start "talking" animation
      setAvatarState("talking");
      setIsTyping(false);

      // Speak the response with lip sync
      speakText(llm.text);

    } catch (error) {
      console.error("Chat error:", error);
      setIsLoading(false);
      setIsTyping(false);
      setAvatarState("idle");

      const errorMessage = {
        id: (Date.now() + 1).toString(),
        text: "Sorry, I'm having trouble connecting right now. Please try again.",
        sender: "bot",
        timestamp: new Date(),
        mood: "sad",
      };
      setMessages((prev) => [...prev, errorMessage]);
      speakText("Sorry, I'm having trouble connecting right now.");
    }
  };

  return (
    <main className="conversation">
      <section className="avatar-stage" aria-label="Your AI companion">
        <div className="stage-heading"><span className="brand-word">mirage</span><span>A little more presence.</span></div>
        <div className="avatar-canvas"><AvatarScene /></div>
        <div className="stage-footer"><p>{isMicRecording ? 'Listening to you' : avatarState === 'thinking' ? 'Taking a moment to think' : avatarState === 'talking' ? 'Speaking with you' : 'Space for a conversation'}</p><button onClick={toggleAvatarGender}>Switch to {avatarGender === 'female' ? 'male' : 'female'} avatar</button></div>
        {isCameraEnabled && cameraFrame && <img className="camera-preview" src={cameraFrame} alt="Attention camera preview" />}
      </section>
      <section className="chat-workspace">
        <header className="conversation-header"><div><span className="small-note">Your space to talk</span><h1>What’s on your mind?</h1></div><div className="chat-controls">{(avatarState === "talking" || isPreparingAudio || currentAudioRef.current) && <button onClick={stopSpeaking} aria-label="Stop speaking">Stop</button>}<button onClick={toggleMute} aria-label={isMuted ? 'Unmute replies' : 'Mute replies'} aria-pressed={isMuted}>{isMuted ? <VolumeXIcon size={20}/> : <Volume2Icon size={20}/>}</button><button onClick={toggleCamera} aria-label={isCameraEnabled ? 'Turn off attention camera' : 'Turn on attention camera'} aria-pressed={isCameraEnabled}>{isCameraEnabled ? <CameraIcon size={20}/> : <CameraOffIcon size={20}/>}</button></div></header>
        <div className="personality-picker" aria-label="Conversation style">{['companion','teacher','assistant'].map(item=><button key={item} aria-pressed={role===item} onClick={()=>handleRoleChange(item)}>{item[0].toUpperCase()+item.slice(1)}</button>)}</div>
        <p className="mode-description">{role==='teacher' ? 'Explore an idea, one step at a time.' : role==='assistant' ? 'Think it through. Find your next step.' : 'Talk about your day, or whatever comes next.'}</p>
        <MoodCheckin />
        <div className="message-list" role="log" aria-live="polite">{messages.map(message=><article key={message.id} className={'message '+message.sender}><span className="message-author">{message.sender==='user' ? 'You' : 'Mirage'}</span><p>{message.text}</p>{message.moodAnalysis?.status === "estimated" && <small className="mood-estimate">Possible emotion: {message.moodAnalysis.emotion}. This is an estimate.</small>}{["uncertain", "unsupported_language"].includes(message.moodAnalysis?.status) && <small className="mood-estimate">Mood unclear � not included in your mood trend.</small>}<time>{message.timestamp.toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'})}</time></article>)}{isTyping && <p className="thinking-status" role="status">Mirage is thinking…</p>}<div ref={scrollRef}/></div>
        <footer className="composer-area">{cameraError && <p role="status" className="audio-notice">{cameraError}</p>}{audioNotice && <p role="status" className="audio-notice">{audioNotice}</p>}<div className="conversation-status" role="status"><span>{isMicRecording ? 'Recording — press the microphone to finish' : isLoading ? 'Preparing your reply…' : 'Press the microphone to interrupt and speak'}</span><span>{isCameraEnabled ? attentionStatus==='LOOKING' ? 'Attention on' : 'Waiting for your attention' : 'Attention off'}</span></div><form className="composer" onSubmit={handleSendMessage}><button type="button" className={isMicRecording ? 'recording' : ''} onClick={toggleRecording} disabled={isLoading} aria-label={isMicRecording ? 'Stop recording' : 'Interrupt and record'} aria-pressed={isMicRecording}><MicIcon size={20}/></button><input aria-label="Message" value={inputValue} onChange={e=>setInputValue(e.target.value)} placeholder="Start anywhere…" disabled={isLoading || isMicRecording}/><button className="send-button" type="submit" disabled={isLoading || isMicRecording || !inputValue.trim()} aria-label="Send message"><SendIcon size={19}/></button></form><p className="composer-note">AI responses can be imperfect. Make room for your own judgment.</p></footer>
      </section>
    </main>
  );
}
