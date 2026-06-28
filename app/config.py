"""
app/config.py
─────────────────────────────────────────────────────────────────
Central configuration proxy for all environment variables.

Usage in other modules:
    from app.config import MONGO_URI, TWILIO_ACCOUNT_SID, ...

All secrets are read ONCE at startup. If a required variable is
missing, the app raises RuntimeError immediately with a clear
message pointing to .env.example — preventing silent failures.
"""

import os
from dotenv import load_dotenv

load_dotenv()


def _require(key: str) -> str:
    """Read a required env var; raise a clear error if missing."""
    value = os.getenv(key)
    if not value:
        raise RuntimeError(
            f"\n\n[CONFIG ERROR] Required environment variable '{key}' is not set.\n"
            f"  → Copy .env.example to .env and fill in your values.\n"
            f"  → See README.md for setup instructions.\n"
        )
    return value


def _optional(key: str, default: str = "") -> str:
    """Read an optional env var with a safe default."""
    return os.getenv(key, default)


# ── MongoDB ──────────────────────────────────────────────────
MONGO_URI: str = _require("MONGO_URI")

# ── Public URL (ngrok / deployed domain) ─────────────────────
# Optional at startup — set after first deploy via: gcloud run services update
PUBLIC_URL: str = _optional("PUBLIC_URL", "")

# ── Appyflow GST Lookup ───────────────────────────────────────
APPYFLOW_API_KEY: str = _optional("APPYFLOW_API_KEY")

# ── Default Business (single-tenant / Twilio sandbox mode) ───
DEFAULT_BUSINESS_ID: str = _optional("DEFAULT_BUSINESS_ID")

# ── Twilio ────────────────────────────────────────────────────
TWILIO_ACCOUNT_SID: str = _optional("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN: str = _optional("TWILIO_AUTH_TOKEN")
TWILIO_WHATSAPP_NUMBER: str = _optional(
    "TWILIO_WHATSAPP_NUMBER", "whatsapp:+14155238886"
)

# ── Meta Cloud API (optional — production) ───────────────────
META_VERIFY_TOKEN: str = _optional("META_VERIFY_TOKEN")
