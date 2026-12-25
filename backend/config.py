import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///queuecast.db")
PUBLIC_URL = os.getenv("PUBLIC_URL", "")

# Estimation settings (see synopsis, section 9)
FRESHNESS_WINDOW_MIN = 45     # W: only reports newer than this count
BAND = 0.20                   # displayed range is +/- 20%
MIN_WINDOW_MIN = 15           # window never shrinks below this
CHECKIN_COOLDOWN_MIN = 5      # one check-in per user per place per 5 min
FEEDBACK_COOLDOWN_MIN = 10    # one confirm/dispute per user per place per 10 min

# Time slots used for the historical view (hour ranges, 24h clock)
SLOTS = [("Morning", 0, 12), ("Afternoon", 12, 16), ("Evening", 16, 24)]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
