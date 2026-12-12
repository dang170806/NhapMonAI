"""Environment-backed application settings."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[3]
load_dotenv(ROOT / ".env", override=False)


def env(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name, default)
    return value.strip() if value else value


DATABASE_URL = env("DATABASE_URL")
API_HOST = env("API_HOST", "127.0.0.1")
API_PORT = int(env("API_PORT", "8000"))
APP_TITLE = env("APP_TITLE", "HK Water Quality AI")
APP_VERSION = "1.0.0"
MODEL_DIR = ROOT / "models" / "saved"
PRODUCT_MODEL_DIR = MODEL_DIR / "product"
HK_DATA_FILE = ROOT / "data" / "raw" / "hk" / "HK-dataset-final.csv"

