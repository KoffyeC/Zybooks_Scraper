# Loads settings from the .env file next to this file.
# Nothing secret is written in the code: every value comes from .env (or the real environment).
import os
from pathlib import Path

from dotenv import load_dotenv

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "data"

# override=False means a value already set in the terminal wins over the .env file
load_dotenv(APP_DIR / ".env", override=False)


def get(name, default=None):
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return value.strip()


def get_bool(name, default):
    value = get(name)
    if value is None:
        return default
    return value.lower() in ("1", "true", "yes", "on")


# Canvas (canvas_client.py reads these through os.getenv, exactly like before)
CANVAS_BASE_URL = get("CANVAS_BASE_URL")
CANVAS_TOKEN = get("CANVAS_TOKEN")

# zyBooks login
ZYBOOKS_EMAIL = get("ZYBOOKS_EMAIL")
ZYBOOKS_PASSWORD = get("ZYBOOKS_PASSWORD")
HEADLESS = get_bool("HEADLESS", True)

# AI: AI_PROVIDER picks which service summarizer.py calls ("gemini" or "anthropic")
AI_PROVIDER = (get("AI_PROVIDER", "gemini") or "gemini").lower()
ANTHROPIC_API_KEY = get("ANTHROPIC_API_KEY")
GEMINI_API_KEY = get("GEMINI_API_KEY")
DEFAULT_MODELS = {"anthropic": "claude-opus-5-5", "gemini": "gemini-3.8-flash"}
MODEL = get("MODEL", DEFAULT_MODELS.get(AI_PROVIDER))
