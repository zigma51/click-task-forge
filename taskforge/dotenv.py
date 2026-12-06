"""Tiny .env loader (no dependency). Real environment variables win over the file. Never logs values."""
from __future__ import annotations

import os
from pathlib import Path


def load_dotenv(*dirs: Path) -> list[Path]:
    """Read KEY=VALUE lines from `.env` in the given directories (default: cwd and the project root). Returns files used."""
    used: list[Path] = []
    for d in dirs or (Path.cwd(), Path(__file__).resolve().parents[1]):
        f = Path(d) / ".env"
        if not f.is_file() or f in used:
            continue
        for line in f.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip().removeprefix("export ").strip()
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            if key and value:
                os.environ.setdefault(key, value)
        used.append(f)
    return used
