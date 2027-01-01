"""Writes shared/languages.json for the website and mobile app. Run from repo root:
python scripts/export_languages.py"""
import json, os, sys
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(root, "backend"))
from languages import public_catalog  # noqa: E402
with open(os.path.join(root, "shared", "languages.json"), "w", encoding="utf-8") as f:
    json.dump(public_catalog(), f, ensure_ascii=False, indent=1)
    f.write("\n")
print("wrote shared/languages.json")
