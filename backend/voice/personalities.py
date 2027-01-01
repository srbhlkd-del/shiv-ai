"""Voice personalities. All voices are synthetic provider voices. Nothing impersonates a real person.
'child_friendly' is a speaking STYLE (bright, slow, simple), not a child's voice."""
PERSONALITIES = [
    {"id": "male", "label": "Male Voice", "description": "Neutral synthetic male-sounding voice.",
     "openai_voice": "onyx", "speed": 1.0, "browser": {"gender": "male", "pitch": 0.9, "rate": 1.0}},
    {"id": "female", "label": "Female Voice", "description": "Neutral synthetic female-sounding voice.",
     "openai_voice": "nova", "speed": 1.0, "browser": {"gender": "female", "pitch": 1.1, "rate": 1.0}},
    {"id": "friendly_teacher", "label": "Friendly Teacher Voice", "description": "Warm and clear, like a kind teacher.",
     "openai_voice": "nova", "speed": 0.95, "browser": {"gender": "female", "pitch": 1.05, "rate": 0.95}},
    {"id": "child_friendly", "label": "Child-Friendly Voice", "description": "Bright, gentle, slow. A speaking style, not a child's voice.",
     "openai_voice": "shimmer", "speed": 0.9, "browser": {"gender": "female", "pitch": 1.25, "rate": 0.9}},
    {"id": "professional", "label": "Professional Voice", "description": "Clear and measured.",
     "openai_voice": "echo", "speed": 1.0, "browser": {"gender": "male", "pitch": 0.95, "rate": 1.0}},
    {"id": "calm", "label": "Calm Voice", "description": "Slow and soothing.",
     "openai_voice": "fable", "speed": 0.85, "browser": {"gender": "male", "pitch": 0.95, "rate": 0.85}},
    {"id": "energetic", "label": "Energetic Voice", "description": "Quick and lively.",
     "openai_voice": "alloy", "speed": 1.15, "browser": {"gender": "female", "pitch": 1.15, "rate": 1.15}},
    {"id": "caring", "label": "Caring Voice", "description": "Soft and reassuring.",
     "openai_voice": "shimmer", "speed": 0.92, "browser": {"gender": "female", "pitch": 1.05, "rate": 0.92}},
]
_BY_ID = {p["id"]: p for p in PERSONALITIES}
def get(pid): return _BY_ID.get(pid)
def public(): return [{k: v for k, v in p.items() if k != "openai_voice"} for p in PERSONALITIES]
