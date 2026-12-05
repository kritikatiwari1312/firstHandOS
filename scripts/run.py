"""One command: build frontend if needed, then serve API + console.

    python scripts/run.py
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
DIST = FRONTEND / "dist"


def ensure_frontend() -> None:
    if (DIST / "index.html").exists():
        return
    print("Building frontend…")
    subprocess.check_call(["npm", "run", "build"], cwd=FRONTEND, shell=os.name == "nt")


def main() -> int:
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("PYTHONPATH", str(ROOT))
    if "--skip-build" not in sys.argv:
        try:
            ensure_frontend()
        except Exception as exc:  # noqa: BLE001
            print(f"Frontend build skipped/failed: {exc}")
            print("API will still start; open /api/health")
    import uvicorn
    from server import config
    print(f"FirstHandOS -> http://{config.HOST}:{config.PORT}")
    uvicorn.run("server.main:app", host=config.HOST, port=config.PORT, reload=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
