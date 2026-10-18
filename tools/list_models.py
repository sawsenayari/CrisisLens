"""List models available on the local Ollama server."""
import os

import requests
from dotenv import load_dotenv

load_dotenv()
response = requests.get(os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/") + "/api/tags", timeout=10)
response.raise_for_status()
for model in response.json().get("models", []):
    print(model["name"])
