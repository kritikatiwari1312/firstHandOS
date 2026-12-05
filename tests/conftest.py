import os
import tempfile
from pathlib import Path

_root = Path(__file__).resolve().parents[1]
_tmp = Path(tempfile.mkdtemp(prefix="fh-test-"))
os.environ["DATA_DIR"] = str(_tmp)
os.environ["CASE_DB_NAME"] = "case.sqlite"
os.environ["GEMINI_API_KEY"] = ""
os.environ["GOOGLE_API_KEY"] = ""
os.environ["MODEL_PROVIDER"] = "mock"
os.environ["FIRSTHAND_SKIP_GCLOUD"] = "1"
os.environ["FIRSTHAND_SKIP_VERTEX"] = "1"
for _name in ("DEMO_PASSWORD", "GOOGLE_CLIENT_ID", "ACCESS_CODE", "GUEST_ACCESS", "OPEN_SIGNIN"):
    os.environ[_name] = ""  # sign-in off in tests unless a test turns it on
