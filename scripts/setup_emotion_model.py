"""Run with the project venv once to install local emotion model assets."""
from pathlib import Path
from huggingface_hub import snapshot_download
snapshot_download("SamLowe/roberta-base-go_emotions-onnx", local_dir=Path(__file__).resolve().parents[1]/"models/emotion", allow_patterns=["config.json","tokenizer.json","tokenizer_config.json","special_tokens_map.json","vocab.json","merges.txt","onnx/model_quantized.onnx"])
