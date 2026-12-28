import os
from pathlib import Path
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
SLOTS = ("09-11", "11-13", "14-16", "16-18")


def load_settings(offline=False):
    load_dotenv(ROOT / ".env")
    if offline:
        os.environ["LANGSMITH_TRACING"] = "false"
    if not offline and os.getenv("LANGSMITH_TRACING", "").lower() == "true":
        if not os.getenv("LANGSMITH_API_KEY"):
            raise ValueError("Add LANGSMITH_API_KEY to .env or disable tracing temporarily.")


def tomorrow():
    return (datetime.now(ZoneInfo(os.getenv("APP_TIMEZONE", "Asia/Kolkata"))).date()
            + timedelta(days=1)).isoformat()


def env(name, default=None):
    value = os.getenv(name, default)
    if not value:
        raise ValueError(f"Missing {name}; check .env")
    return value
