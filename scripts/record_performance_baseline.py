#!/usr/bin/env python
"""Record lightweight API and migration sanity checks for performance baselines."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = BASE_DIR / "backend"
OUTPUT = BASE_DIR / "docs" / "performance-baseline.json"


def main() -> int:
    os.chdir(BACKEND_DIR)
    sys.path.insert(0, str(BACKEND_DIR))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    os.environ.setdefault("USE_SQLITE", "1")

    import django

    django.setup()

    from django.core.management import call_command
    from io import StringIO

    buffer = StringIO()
    call_command("makemigrations", "--check", "--dry-run", stdout=buffer)
    migration_check = buffer.getvalue().strip() or "No changes detected"

    payload = {
        "migration_check": migration_check,
        "notes": [
            "Run frontend build and capture dist/assets sizes after deploy.",
            "Compare API p50/p95 with the same auth token and page_size.",
            "Re-run after performance changes using identical datasets.",
        ],
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
