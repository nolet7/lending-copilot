import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = Path(os.environ.get("COPILOT_CONFIG", ROOT / "config"))
DATA = Path(os.environ.get("COPILOT_DATA", ROOT / "sample_data"))
STATE = Path(os.environ.get("COPILOT_STATE", ROOT / "state"))
OUT = Path(os.environ.get("COPILOT_OUT", ROOT / "out"))
# The owner's private channel for approval codes. Claude's tools never read this.
# In production: Slack DM to the owner, or the approval inbox page.
OWNER_CHANNEL = STATE / "owner_channel.log"


def load(name: str):
    return json.loads((CONFIG / name).read_text())


SETTINGS = load("settings.json")
