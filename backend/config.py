import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def provider_configured():
    return (os.getenv("PROCUREIQ_MODEL_MODE") == "openai"
            and bool(os.getenv("OPENAI_API_KEY"))
            and bool(os.getenv("PROCUREIQ_MODEL")))


def bridge_secret():
    # Reuse the existing server secret for existing installations.
    value = os.getenv("PROCUREIQ_AI_SECRET") or os.getenv("BETTER_AUTH_SECRET", "")
    if len(value) < 32:
        raise RuntimeError("Configure a server secret of at least 32 characters")
    return value
