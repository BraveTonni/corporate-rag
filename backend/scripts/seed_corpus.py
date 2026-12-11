"""Register the provided corpus from pre-computed MinerU output.

Run after the API is up (``uv run python scripts/seed_corpus.py`` from
``backend/``). The enterprise assignment comes from
``scripts/corpus-enterprise-map.json``; files missing from the map fall back to
keyword matching. The script calls the ``documents/import-processed`` endpoint,
so no MinerU/GPU run is needed for the initial demo corpus.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import httpx

EXTERNAL = Path(__file__).resolve().parent.parent / "knowledge" / "external"
MAP = Path(__file__).resolve().with_name("corpus-enterprise-map.json")

KEYWORDS: dict[str, tuple[str, ...]] = {
    "mielta": ("МИЭЛТА", "Миелта", "Эскорт", "Метка BLE", "Метка_BLE"),
    "smartagro": (
        "SMART",
        "START",
        "АСН",
        "Инструкция по сливам",
        "Комманды",
        "КСЗ",
        "РНИС",
        "Абонентское",
        "Контроль уровня",
    ),
    "agrodinamika": (
        "Galileosky",
        "Omnicomm",
        "Wialon",
        "EGTS",
        "ONE MAX",
        "Датчики уровня",
    ),
}


def load_assignment() -> dict[str, str]:
    """Return ``filename -> enterprise`` from the committed map, if present."""
    if not MAP.is_file():
        return {}
    payload = json.loads(MAP.read_text(encoding="utf-8-sig"))
    enterprises = payload.get("enterprises", {})
    assignment: dict[str, str] = {}
    for enterprise, details in enterprises.items():
        for filename in details.get("files", []):
            assignment[filename] = enterprise
    return assignment


def fallback(filename: str) -> str:
    """Assign a file by keywords when the map has no entry."""
    lowered = filename.lower()
    for enterprise, keywords in KEYWORDS.items():
        if any(keyword.lower() in lowered for keyword in keywords):
            return enterprise
    return "agrodinamika"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--timeout", type=float, default=600.0)
    args = parser.parse_args()

    assignment = load_assignment()
    files = sorted(
        path.name
        for path in EXTERNAL.iterdir()
        if path.is_file() and path.name != ".gitkeep"
    )
    grouped: dict[str, list[str]] = {}
    for filename in files:
        grouped.setdefault(assignment.get(filename, fallback(filename)), []).append(filename)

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
