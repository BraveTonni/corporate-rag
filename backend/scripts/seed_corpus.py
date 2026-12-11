"""Register the provided corpus from pre-computed MinerU output.

Run after the API is up (``python scripts/seed_corpus.py`` from ``backend/``).
The script assigns source files to the three contest enterprises by file name
and calls the ``documents/import-processed`` endpoint, so no MinerU/GPU run is
needed for the initial demo corpus.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import httpx

EXTERNAL = Path(__file__).resolve().parent.parent / "knowledge" / "external"

ENTERPRISES: dict[str, tuple[str, ...]] = {
    "mielta": ("МИЭЛТА", "Миелта", "Эскорт", "Метка BLE", "Метка_BLE"),
    "smartagro": (
        "Galileosky",
        "Omnicomm",
        "Wialon",
        "EGTS",
        "SMART",
        "START",
        "ONE MAX",
        "АСН",
        "Датчики",
        "Контроль уровня",
        "Инструкция по сливам",
        "Комманды",
    ),
}


def assign(filename: str) -> str:
    """Return the enterprise id for one source file name."""
    lowered = filename.lower()
    for enterprise, keywords in ENTERPRISES.items():
        if any(keyword.lower() in lowered for keyword in keywords):
            return enterprise
    return "agrodinamika"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--timeout", type=float, default=600.0)
    args = parser.parse_args()

    files = sorted(
        path.name
        for path in EXTERNAL.iterdir()
        if path.is_file() and path.name != ".gitkeep"
    )
    grouped: dict[str, list[str]] = {}
    for filename in files:
        grouped.setdefault(assign(filename), []).append(filename)

    with httpx.Client(base_url=args.api, timeout=args.timeout, trust_env=False) as client:
        health = client.get("/health")
        health.raise_for_status()
        total_created = 0
        total_skipped = 0
        for enterprise, filenames in grouped.items():
            response = client.post(
                f"/api/v1/enterprises/{enterprise}/knowledge/documents/import-processed",
                json={"filenames": filenames},
            )
            response.raise_for_status()
            payload = response.json()
            created = len(payload["created"])
            total_created += created
            total_skipped += int(payload["skipped"])
            print(f"{enterprise}: created={created} skipped={payload['skipped']}")
        print(f"total: created={total_created} skipped={total_skipped}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
