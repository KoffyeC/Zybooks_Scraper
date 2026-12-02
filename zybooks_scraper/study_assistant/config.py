# Loads settings for the app. Nothing secret is written in the code.
# Each person types their own logins and keys into the app the first time it runs (`setup`).
# They can choose to save them to a private .env file on their own computer. That file is
# git-ignored, so it never goes to GitHub. Real environment variables also work and win over .env.
import os
from getpass import getpass
from pathlib import Path

from dotenv import load_dotenv, set_key

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "data"
ENV_PATH = APP_DIR / ".env"

# override=False means a value already set in the terminal wins over the .env file
load_dotenv(ENV_PATH, override=False)

DEFAULT_MODELS = {"anthropic": "claude-opus-5-5", "gemini": "gemini-3.8-flash"}

# (name, question, hidden while typing?)
CANVAS_SETTINGS = [
    ("CANVAS_BASE_URL", "Canvas web address (e.g. https://yourschool.instructure.com)", False),
    ("CANVAS_TOKEN", "Canvas access token (Canvas > Account > Settings > New Access Token)", True),
]
ZYBOOKS_SETTINGS = [
    ("ZYBOOKS_EMAIL", "zyBooks email", False),
    ("ZYBOOKS_PASSWORD", "zyBooks password", True),
]
AI_KEY_SETTINGS = {
    "gemini": ("GEMINI_API_KEY", "Gemini API key (aistudio.google.com > Get API key)", True),
    "anthropic": ("ANTHROPIC_API_KEY", "Anthropic API key (platform.claude.com > API keys)", True),
}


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


def reload():
    """Read every setting from the environment into this module's variables."""
    global CANVAS_BASE_URL, CANVAS_TOKEN, ZYBOOKS_EMAIL, ZYBOOKS_PASSWORD, HEADLESS
    global AI_PROVIDER, ANTHROPIC_API_KEY, GEMINI_API_KEY, MODEL
    # Canvas (canvas_client.py reads these through os.getenv)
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
    MODEL = get("MODEL", DEFAULT_MODELS.get(AI_PROVIDER))


reload()


def needed_settings():
    """Every setting the app needs, for the AI service currently chosen."""
    return CANVAS_SETTINGS + ZYBOOKS_SETTINGS + [AI_KEY_SETTINGS.get(AI_PROVIDER, AI_KEY_SETTINGS["gemini"])]


def missing_settings():
    return [name for name, _, _ in needed_settings() if not get(name)]


def _ask(question, hidden, current):
    if current:
        shown = "saved, hidden" if hidden else current
        question = f"{question} [{shown}, press Enter to keep]"
    answer = (getpass if hidden else input)(f"  {question}: ").strip()
    return answer or current


def run_setup(only_missing=False):
    """Ask for logins and keys in the terminal. Returns True if anything changed.

    Secret answers are hidden while typing. At the end the user chooses whether to save them
    to .env on this computer (git-ignored) or just use them until the app closes.
    """
    print("Enter your own logins and keys. Secret ones stay hidden while you type.")
    changes = {}

    if not only_missing or not get("AI_PROVIDER"):
        while True:
            provider = input(f"  AI service, gemini or anthropic [{AI_PROVIDER}]: ").strip().lower() or AI_PROVIDER
            if provider in AI_KEY_SETTINGS:
                break
            print("  Please type gemini or anthropic.")
        changes["AI_PROVIDER"] = provider
        os.environ["AI_PROVIDER"] = provider
        reload()

    for name, question, hidden in needed_settings():
        current = get(name)
        if only_missing and current:
            continue
        value = _ask(question, hidden, current)
        if value and value != current:
            changes[name] = value

    if not changes:
        print("Nothing changed.")
        return False

    for name, value in changes.items():
        os.environ[name] = value
    reload()

    answer = input("Save these on this computer so you don't have to type them next time? (y/n) ").strip().lower()
    if answer in ("y", "yes"):
        if not ENV_PATH.exists():
            ENV_PATH.touch(mode=0o600) # Only your user account can read it
        for name, value in changes.items():
            set_key(ENV_PATH, name, value)
        print(f"Saved to {ENV_PATH} (this file is never uploaded to GitHub).")
    else:
        print("OK, using them only until you quit.")
    return True
