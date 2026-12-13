import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"

SAMPLE_RATE = 16000
ASR_MODEL_DIR = Path(os.getenv("COACH_ASR_MODEL", MODELS / "nemotron-en-560ms"))
VAD_MODEL = Path(os.getenv("COACH_VAD_MODEL", MODELS / "silero_vad.onnx"))
WHISPER_MODEL_DIR = Path(os.getenv("COACH_WHISPER_MODEL", MODELS / "faster-whisper-small"))  # Bahasa mode
DB_PATH = Path(os.getenv("COACH_DB", ROOT / "data" / "sessions.db"))
UPLOADS_DIR = Path(os.getenv("COACH_UPLOADS", ROOT / "data" / "uploads"))
AUTH_SECRET_PATH = Path(os.getenv("COACH_AUTH_SECRET", ROOT / "data" / ".auth_secret"))

NUM_THREADS = int(os.getenv("COACH_THREADS", 0)) or max(1, (os.cpu_count() or 2) // 2)
PROVIDER = os.getenv("COACH_PROVIDER", "cpu")  # "coreml" on Mac is optional

PACE_BAND = (130, 160)  # target words per minute
# Bahasa mode scales the band: Indonesian words are longer. The same 4 speakers reading the same talk at
# normal speed: 142 WPM in English, 102 in pure Indonesian, 124 mixed (EN-A / ID-A / MIX-A recordings).
BAHASA_PACE_FACTOR = 0.8
UNCLEAR_CONF = 0.65     # ASR word confidence threshold for "Unclear word" underline
