"""Sadə .env oxuyucu (əlavə paket yoxdur). Mövcud mühit dəyişənlərini dəyişmir."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load():
    for name in (".env", ".env.txt", ".env.example"):
        p = ROOT / name
        if not p.is_file():
            continue
        for line in p.read_text(encoding="utf-8-sig", errors="ignore").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip().removeprefix("export ").strip(), v.strip().strip('"').strip("'")
            if k and v and not os.environ.get(k):
                os.environ[k] = v


load()
