from __future__ import annotations

import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
LOG_DIR = ROOT / ".tmp"
STDOUT_LOG = LOG_DIR / "uvicorn.out.log"
STDERR_LOG = LOG_DIR / "uvicorn.err.log"
HEALTH_URL = "http://127.0.0.1:8000/healthz"


def app_is_running() -> bool:
    try:
        with urllib.request.urlopen(HEALTH_URL, timeout=3) as response:
            return response.status == 200
    except (OSError, urllib.error.URLError):
        return False


def main() -> int:
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    if app_is_running():
        return 0

    if not PYTHON.exists():
        STDERR_LOG.write_text(f"Python executable not found: {PYTHON}\n", encoding="utf-8")
        return 0

    creationflags = 0
    if sys.platform == "win32":
        creationflags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS

    with STDOUT_LOG.open("ab") as stdout, STDERR_LOG.open("ab") as stderr:
        subprocess.Popen(
            [
                str(PYTHON),
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8000",
            ],
            cwd=ROOT,
            stdout=stdout,
            stderr=stderr,
            stdin=subprocess.DEVNULL,
            close_fds=True,
            creationflags=creationflags,
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
