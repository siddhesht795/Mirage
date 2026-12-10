"""Local English text-emotion estimates; scores are not mood intensity."""
import json
import os
import re
import threading
import time
from pathlib import Path
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer
from langid.langid import LanguageIdentifier, model as language_model

MODEL_ID = "SamLowe/roberta-base-go_emotions-onnx:int8"
MODEL_DIR = Path(os.getenv("EMOTION_MODEL_DIR", str(Path(__file__).resolve().parents[1] / "models" / "emotion")))
POSITIVE = {"admiration", "amusement", "approval", "caring", "desire", "excitement", "gratitude", "joy", "love", "optimism", "pride", "relief"}
NEGATIVE = {"anger", "annoyance", "disappointment", "disapproval", "disgust", "embarrassment", "fear", "grief", "nervousness", "remorse", "sadness"}
AVATAR = {"joy":"happy", "love":"happy", "gratitude":"happy", "amusement":"happy", "excitement":"excited", "anger":"angry", "annoyance":"angry", "sadness":"sad", "grief":"sad", "disappointment":"sad", "fear":"confused", "nervousness":"confused", "confusion":"confused", "relief":"calm"}

class EmotionAnalyzer:
    def __init__(self):
        self.lock = threading.Lock()
        self.session = None
        self.language = None

    def _load(self):
        if self.session is not None:
            return
        tokenizer = Tokenizer.from_file(str(MODEL_DIR / "tokenizer.json"))
        tokenizer.enable_truncation(max_length=512)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        session = ort.InferenceSession(str(MODEL_DIR / "onnx/model_quantized.onnx"), sess_options=options, providers=["CPUExecutionProvider"])
        self.labels = json.loads((MODEL_DIR / "config.json").read_text())["id2label"]
        self.tokenizer = tokenizer
        self.language = LanguageIdentifier.from_modelstring(language_model, norm_probs=True)
        self.session = session

    def analyze(self, text):
        started = time.perf_counter()
        result = {"status":"uncertain", "emotion":None, "confidence":None, "valence":None, "avatar_emotion":"neutral", "model":MODEL_ID, "confirmed":False}
        try:
            words = re.findall(r"[a-z]+", text.lower())
            if not text.strip():
                result["reason"] = "empty_text"
            elif re.search(r"[\u0900-\u097f]", text) or set(words) & {"hai", "hoon", "mujhe", "mera", "bahut", "nahi", "aaj", "kyunki", "yaar", "karna", "lagta"}:
                result.update(status="unsupported_language", reason="English-only model; mixed-language text needs confirmation")
            elif len(words) < 3:
                result["reason"] = "too_little_context"
            else:
                with self.lock:
                    self._load()
                    language, language_score = self.language.classify(text)
                    if language != "en" or language_score < 0.8:
                        result.update(status="unsupported_language", reason="English not confidently detected")
                    else:
                        encoded = self.tokenizer.encode(text)
                        values = {"input_ids":encoded.ids, "attention_mask":encoded.attention_mask, "token_type_ids":encoded.type_ids}
                        inputs = {item.name:np.array([values[item.name]],dtype=np.int64) for item in self.session.get_inputs()}
                        logits = self.session.run(None, inputs)[0][0]
                        probabilities = 1 / (1 + np.exp(-np.clip(logits, -40, 40)))
                        scores = {self.labels[str(i)]:float(score) for i,score in enumerate(probabilities)}
                        top = sorted(scores, key=scores.get, reverse=True)
                        result.update(emotion=top[0], confidence=round(scores[top[0]],4), top_emotions=[{"label":label,"score":round(scores[label],4)} for label in top[:3]])
                        positive = sum(scores.get(label,0) for label in POSITIVE)
                        negative = sum(scores.get(label,0) for label in NEGATIVE)
                        if scores[top[0]] < 0.5 or (positive > 0.5 and negative > 0.5):
                            result["reason"] = "low_confidence_or_mixed_emotions"
                        else:
                            result.update(status="estimated", valence=round((positive-negative)/max(sum(scores.values()),1e-9),4), avatar_emotion=AVATAR.get(top[0],"neutral"))
        except Exception as exc:
            result.update(status="unavailable", reason=type(exc).__name__)
        result["analysis_ms"] = round((time.perf_counter()-started)*1000,2)
        return result

analyzer = EmotionAnalyzer()
