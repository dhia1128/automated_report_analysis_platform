import os

from dotenv import load_dotenv

load_dotenv()

GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
DB_PATH = os.getenv("DB_PATH", "reports.db")
APP_API_KEY = os.getenv("APP_API_KEY", "")
RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", "20"))
MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = int(os.getenv("MAX_ROWS", "200000"))
MAX_COLS = int(os.getenv("MAX_COLS", "200"))
HISTORY_LIMIT = 10
MAX_STEPS = int(os.getenv("MAX_STEPS", "5"))
USE_YDATA_PROFILE = os.getenv("USE_YDATA_PROFILE", "1") != "0"
MAX_TOOL_CHARS = 6000
REPORT_MAX_CHARS = 12000
ANSWER_MAX_CHARS = 6000
