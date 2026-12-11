"""Tiny pilot.env loader (KEY=VALUE lines, optional quotes). Existing env vars win."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env(path: Path = ROOT / "pilot.env"):
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        os.environ.setdefault(k.strip(), v)
    tok = os.environ.get("GMAIL_TOKEN_FILE")
    if tok and not Path(tok).is_absolute():
        os.environ["GMAIL_TOKEN_FILE"] = str(ROOT / tok)
