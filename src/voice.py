# src/voice.py : Whisper local (gratuit). 1er lancement : télécharge ~500 Mo (modèle "small")
from faster_whisper import WhisperModel
_w = None
def transcribe(path):
    global _w
    _w = _w or WhisperModel("small", compute_type="int8")
    seg, info = _w.transcribe(path)                 # langue auto-détectée (le dialecte tunisien reste fragile)
    return " ".join(s.text for s in seg).strip(), info.language