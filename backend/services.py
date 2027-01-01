from dataclasses import dataclass
from typing import Any
from flask import current_app

@dataclass
class Services:
    settings: Any
    repo: Any
    ai: Any
    embedder: Any
    verifier: Any
    profiles: Any
    voice_stt: Any = None
    voice_tts: Any = None
    moderator: Any = None
    runtime: Any = None
    billing: Any = None

def svc() -> Services: return current_app.extensions["shiv"]
