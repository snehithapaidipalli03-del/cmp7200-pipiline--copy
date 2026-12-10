# ============================================================
# config.py — settings loaded from .env (keeps secrets out of source)
# Edit values in the .env file, not here.
# ============================================================

import os
from dotenv import load_dotenv

load_dotenv()

# Secrets / settings come from .env
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
TARGET_URL = os.getenv("TARGET_URL", "http://opencart.abstracta.us")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

RUNS_PER_TEST = int(os.getenv("RUNS_PER_TEST", "5"))
MAX_REPAIR_CYCLES = int(os.getenv("MAX_REPAIR_CYCLES", "3"))

TEST_EMAIL = os.getenv("TEST_EMAIL", "testuser_snehitha@gmail.com")
TEST_PASSWORD = os.getenv("TEST_PASSWORD", "Test@1234")
TEST_FIRSTNAME = os.getenv("TEST_FIRSTNAME", "Snehitha")
TEST_LASTNAME = os.getenv("TEST_LASTNAME", "Test")
