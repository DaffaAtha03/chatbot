import os, secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = Path(os.getenv("PHC_DATA_DIR", ROOT / "data"))
STATE = Path(os.getenv("PHC_STATE_DIR", ROOT / "state"))
STATE.mkdir(parents=True, exist_ok=True)
OUT = STATE / "out"
OUT.mkdir(exist_ok=True)

# Set SESSION_SECRET kalau menjalankan lebih dari satu worker (default: acak per proses)
SESSION_SECRET = os.getenv("SESSION_SECRET") or secrets.token_urlsafe(32)
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "admin-demo")
DEMO_ENABLED = os.getenv("PHC_DEMO", "1") == "1"
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "")  # kosong = pakai origin request
SOP_URL_PREFIX = os.getenv("SOP_URL_PREFIX", "/demo/sop/")  # produksi: URL library SharePoint

SESSION_TTL = 30 * 60
LAUNCH_MAX_AGE = 120
FILE_URL_TTL = 10 * 60
FILE_RETENTION_DAYS = 7
RATE_LIMIT_PER_MIN = 30
