import sys
from pathlib import Path

print("QAIDO launcher started...", flush=True)

from streamlit.web import cli as stcli

APP_ROOT = Path(__file__).resolve().parent
APP_PATH = APP_ROOT / "app.py"

if not APP_PATH.exists():
    raise FileNotFoundError(f"app.py not found: {APP_PATH}")

sys.argv = [
    "streamlit",
    "run",
    str(APP_PATH),
    "--global.developmentMode=false",
    "--server.headless=true",
]

print("Starting QAIDO dashboard...", flush=True)

stcli.main()

