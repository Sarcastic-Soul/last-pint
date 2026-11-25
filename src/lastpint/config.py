"""Settings read from Lambda environment variables, with safe defaults.

Every cost-related limit lives here so it is easy to audit in one place.
"""

import os


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


TABLE = os.environ.get("TABLE_NAME", "last-pint")
STACK = os.environ.get("STACK_NAME", "last-pint")
REGION = os.environ.get("AWS_REGION", "us-east-1")
STATE_MACHINE_ARN = os.environ.get("STATE_MACHINE_ARN", "")
SIMULATOR_FN = os.environ.get("SIMULATOR_FN", "")
API_URL = os.environ.get("API_URL", "").rstrip("/")

MODEL_ID = os.environ.get("MODEL_ID", "mistral.ministral-3-14b-instruct")
FALLBACK_MODEL_ID = os.environ.get("FALLBACK_MODEL_ID", "us.amazon.nova-2-lite-v1:0")
PRICE_IN_PER_M = float(os.environ.get("PRICE_IN_PER_M", "0.20"))
PRICE_OUT_PER_M = float(os.environ.get("PRICE_OUT_PER_M", "0.20"))

TZ_NAME = os.environ.get("TZ_NAME", "Asia/Kolkata")
ORG_NAME = os.environ.get("ORG_NAME", "City Blood Bank")

# Mail: "ses" sends real email to hero donors only; "log" writes every message to the outbox.
MAIL_MODE = os.environ.get("MAIL_MODE", "log")
SENDER_EMAIL = os.environ.get("SENDER_EMAIL", "")
# Real email only goes to addresses on this list (and SES sandbox only allows verified ones anyway).
MAIL_ALLOWLIST = {e.strip().lower() for e in os.environ.get("MAIL_ALLOWLIST", "").split(",") if e.strip()}

# Demo clock: how many demo seconds pass per real second. 180 = 1 real second is 3 demo minutes.
DEMO_SCALE = _int("DEMO_SCALE", 180)
# Hard cap on how long one wave waits in real seconds, so a demo never stalls.
MAX_WAVE_REAL_SECONDS = _int("MAX_WAVE_REAL_SECONDS", 75)
SIMULATE = os.environ.get("SIMULATE", "true") == "true"
# Simulated donors say yes at this fraction of their historic rate (a "busy weekend").
SIM_MOOD = float(os.environ.get("SIM_MOOD", "0.8"))

# Shared secret for creating needs. Empty = open to anyone (still rate limited and capped).
CREATE_KEY = os.environ.get("CREATE_KEY", "")

# --- Per-need limits ---
MAX_TEXT_CHARS = 280
MAX_COUNT = _int("MAX_COUNT", 20)
MAX_WAVES = _int("MAX_WAVES", 3)
MAX_WAVE_SIZE = _int("MAX_WAVE_SIZE", 40)
MAX_DEADLINE_DAYS = 14
ELIGIBILITY_DAYS = _int("ELIGIBILITY_DAYS", 90)  # days between whole-blood donations
NEED_TTL_DAYS = 3

# --- Per-IP rate limits (fixed windows) ---
RL_CREATE_PER_HOUR = _int("RL_CREATE_PER_HOUR", 3)
RL_RESPOND_PER_MIN = _int("RL_RESPOND_PER_MIN", 20)
RL_READ_PER_MIN = _int("RL_READ_PER_MIN", 90)

# --- Global daily budgets (whole app, reset at 00:00 UTC) ---
DAILY_NEEDS = _int("DAILY_NEEDS", 25)
DAILY_AI_CALLS = _int("DAILY_AI_CALLS", 300)
DAILY_EMAILS = _int("DAILY_EMAILS", 60)
