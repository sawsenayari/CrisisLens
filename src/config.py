# src/config.py
import os
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
DATA, CORPUS, MODELS, EVAL = ROOT/"data", ROOT/"corpus", ROOT/"models", ROOT/"evaluation"
for p in (DATA, CORPUS, MODELS, EVAL): p.mkdir(exist_ok=True)
DB = Path(os.getenv("CRISISLENS_DB", ROOT/"crisislens.db"))

PROVIDER = os.getenv("LLM_PROVIDER", "gemini")
GEMINI_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest")
GEMINI_FALLBACKS = [m.strip() for m in os.getenv("GEMINI_FALLBACKS", "").split(",") if m.strip()]
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "gemma3:4b")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
LITE = os.getenv("LITE_MODE", "0") == "1"
SC_VOTES = 1 if LITE else int(os.getenv("SC_VOTES", "3"))
PROMPT_VERSION = os.getenv("PROMPT_VERSION", "v2")
GUARDRAILS = os.getenv("GUARDRAILS", "1") == "1"
TEXT_MODEL = os.getenv("TEXT_MODEL", "text_clf_r8")

EMB_MODEL = "intfloat/multilingual-e5-base"
RERANKER = "cross-encoder/ms-marco-MiniLM-L-6-v2"
RAG_MIN_SCORE = 0.78
DUP_COS, DUP_PHASH = 0.92, 6