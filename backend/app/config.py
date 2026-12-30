"""All settings in one place. Secrets come only from environment variables."""
import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).parents[2]
load_dotenv(ROOT / ".env")

GEMINI_KEY = os.getenv("GEMINI_FDE_TALENT_HUNT_KEY", "")
GEMINI_BASE_URL = os.getenv(
    "GEMINI_BASE_URL", "https://fde-talent-hunt-geminikeys.onrender.com"
)
TEXT_MODEL = "gemini-3.1-flash-lite"
EMBEDDING_MODEL = "gemini-embedding-001"
MCP_URL = os.getenv("ALUMNX_MCP_URL", "")
KB_CHUNKS_PATH = ROOT / "backend" / "data" / "kb_chunks.json"

# US dollars per 1M tokens, from Google's pricing page on 30 Dec 2026.
PRICES = {
    TEXT_MODEL: {"input": 0.25, "cached": 0.025, "output": 1.50},
    EMBEDDING_MODEL: {"input": 0.15, "cached": 0.15, "output": 0.0},
}

INR_PER_USD = 93.6  # 30 Dec 2026, used only for display

DB_PATH = os.getenv("DB_PATH", str(ROOT / "backend" / "data" / "app.db"))
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "true").lower() != "false"

# Each user has one continuous chat. After this gap, a message starts a new
# conversation inside it, so old messages no longer affect the answer.
CONVERSATION_GAP = timedelta(hours=float(os.getenv("CONVERSATION_GAP_HOURS", "2")))

# The key allows 30 requests a minute for all users together, so stay below it.
REQUESTS_PER_MINUTE = 25
MAX_PARALLEL_REQUESTS = 4
MAX_WAIT_SECONDS = 20
MESSAGES_PER_USER_PER_DAY = int(os.getenv("MESSAGES_PER_USER_PER_DAY", "40"))
# Sign-up is open, so this protects the monthly budget ($0.55) from many new accounts.
# Admins are not stopped by it. 0.10 is about 75 questions.
SITE_USD_PER_DAY = float(os.getenv("SITE_USD_PER_DAY", "0.10"))
FAILED_LOGINS_PER_15_MIN = 10  # from one address
SIGN_UPS_PER_HOUR = 10         # from one address

WEB_BUILD = ROOT / "frontend" / "dist"
LOGIN_LIFETIME = timedelta(days=7)
