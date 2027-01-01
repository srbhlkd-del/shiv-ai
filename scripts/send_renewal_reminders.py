"""Send renewal reminder emails (run once a day from cron / Task Scheduler / a scheduled job). Needs SMTP_* in .env.
Linux:   0 9 * * *  cd /path/to/shiv-ai/backend && .venv/bin/python ../scripts/send_renewal_reminders.py
Windows: schedule  backend\\.venv\\Scripts\\python.exe scripts\\send_renewal_reminders.py"""
import json, os, sys
from datetime import datetime, timezone
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(root, "backend"))
from dotenv import load_dotenv
load_dotenv(os.path.join(root, ".env"))
from config import Settings
from repo import SupabaseRepo
from billing.reminders import send_renewal_reminders
s = Settings.from_env()
print(json.dumps(send_renewal_reminders(s, SupabaseRepo(s), datetime.now(timezone.utc))))
