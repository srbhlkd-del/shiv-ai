
"""Development server only."""
from pathlib import Path

from dotenv import load_dotenv

# Load the project's root .env file before reading settings.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env", override=False)

from config import Settings
from app import create_app

settings = Settings.from_env()

if settings.is_production:
    raise SystemExit(
        "Refusing to run the Flask dev server in production. "
        "Use gunicorn or waitress."
    )

create_app(settings).run(
    host="127.0.0.1",
    port=5000,
    debug=False,
)
