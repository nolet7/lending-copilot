import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = Path(os.environ.get("COPILOT_CONFIG", ROOT / "config"))
DATA = Path(os.environ.get("COPILOT_DATA", ROOT / "sample_data"))
STATE = Path(os.environ.get("COPILOT_STATE", ROOT / "state"))
OUT = Path(os.environ.get("COPILOT_OUT", ROOT / "out"))


def load(name: str):
    return json.loads((CONFIG / name).read_text())


SETTINGS = load("settings.json")
# Deploy-time overrides (pilot / production), e.g. ADAPTER_MODE=live
for _key, _env in {"adapter_mode": "ADAPTER_MODE", "borrower_email_mode": "BORROWER_EMAIL_MODE",
                   "owner_name": "OWNER_NAME", "booking_link": "BOOKING_LINK", "owner_email": "OWNER_EMAIL"}.items():
    if os.environ.get(_env):
        SETTINGS[_key] = os.environ[_env]
