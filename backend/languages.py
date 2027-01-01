"""Language catalog. 'Listed' does NOT mean 'tested'. Capability flags describe what the
provider documents, and must be verified per language before you advertise it."""
# code, English name, native name, browser BCP-47, rtl, whisper code (None = no server speech), ui translated
_ROWS = [
    ("en", "English", "English", "en-IN", False, "en", True),
    ("hi", "Hindi", "हिन्दी", "hi-IN", False, "hi", True),
    ("mr", "Marathi", "मराठी", "mr-IN", False, "mr", True),
    ("ta", "Tamil", "தமிழ்", "ta-IN", False, "ta", False),
    ("te", "Telugu", "తెలుగు", "te-IN", False, "te", False),
    ("kn", "Kannada", "ಕನ್ನಡ", "kn-IN", False, "kn", False),
    ("ml", "Malayalam", "മലയാളം", "ml-IN", False, "ml", False),
    ("bn", "Bengali", "বাংলা", "bn-IN", False, "bn", False),
    ("gu", "Gujarati", "ગુજરાતી", "gu-IN", False, "gu", False),
    ("pa", "Punjabi", "ਪੰਜਾਬੀ", "pa-IN", False, "pa", False),
    ("ur", "Urdu", "اردو", "ur-IN", True, "ur", False),
    ("or", "Odia", "ଓଡ଼ିଆ", "or-IN", False, None, False),
    ("as", "Assamese", "অসমীয়া", "as-IN", False, "as", False),
    ("sa", "Sanskrit", "संस्कृतम्", "sa-IN", False, "sa", False),
    ("ne", "Nepali", "नेपाली", "ne-NP", False, "ne", False),
    ("kok", "Konkani", "कोंकणी", "kok-IN", False, None, False),
    ("sd", "Sindhi", "سنڌي", "sd-IN", True, "sd", False),
    ("ks", "Kashmiri", "कॉशुर", "ks-IN", False, None, False),
    ("zh-Hans", "Chinese (Simplified)", "简体中文", "zh-CN", False, "zh", False),
    ("zh-Hant", "Chinese (Traditional)", "繁體中文", "zh-TW", False, "zh", False),
    ("ja", "Japanese", "日本語", "ja-JP", False, "ja", False),
    ("ko", "Korean", "한국어", "ko-KR", False, "ko", False),
    ("es", "Spanish", "Español", "es-ES", False, "es", False),
    ("fr", "French", "Français", "fr-FR", False, "fr", False),
    ("de", "German", "Deutsch", "de-DE", False, "de", False),
    ("it", "Italian", "Italiano", "it-IT", False, "it", False),
    ("pt", "Portuguese", "Português", "pt-BR", False, "pt", False),
    ("ru", "Russian", "Русский", "ru-RU", False, "ru", False),
    ("ar", "Arabic", "العربية", "ar-SA", True, "ar", False),
    ("tr", "Turkish", "Türkçe", "tr-TR", False, "tr", False),
    ("id", "Indonesian", "Bahasa Indonesia", "id-ID", False, "id", False),
    ("th", "Thai", "ไทย", "th-TH", False, "th", False),
    ("vi", "Vietnamese", "Tiếng Việt", "vi-VN", False, "vi", False),
    ("nl", "Dutch", "Nederlands", "nl-NL", False, "nl", False),
    ("pl", "Polish", "Polski", "pl-PL", False, "pl", False),
    ("sw", "Swahili", "Kiswahili", "sw-KE", False, "sw", False),
]
LANGUAGES = [
    {"code": c, "name": n, "native": nat, "bcp47": b, "rtl": rtl,
     "server_speech": w is not None, "whisper": w, "ui": ui}
    for c, n, nat, b, rtl, w, ui in _ROWS
]
_BY_KEY = {}
for _l in LANGUAGES:
    _BY_KEY[_l["code"].lower()] = _l
    _BY_KEY[_l["name"].lower()] = _l

def resolve(value):
    """Accept a code ('hi') or English name ('Hindi'). Returns the entry or None."""
    if not isinstance(value, str):
        return None
    return _BY_KEY.get(value.strip().lower())

def public_catalog():
    """Safe to send to browsers/apps (no internal provider codes)."""
    return [{k: v for k, v in l.items() if k != "whisper"} for l in LANGUAGES]
