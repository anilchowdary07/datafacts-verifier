"""DataFacts Verifier Service — dataset registry with SHA-256 integrity and TTL freshness.

Implements the NANDA DataFacts pattern: an agent queries metadata for a dataset,
receives a ``data_facts_url``, ``ttl_seconds``, ``checksum_sha256``, and ``updated_at``,
then must verify integrity before trusting the payload.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Real SHA-256 checksums — computed at import time from actual file content
# ---------------------------------------------------------------------------

_DATA_DIR = Path(__file__).parent.parent / "data"


def _load_file(filename: str) -> tuple[bytes, dict[str, Any]]:
    """Load a JSON data file and return (raw_bytes, parsed_dict)."""
    path = _DATA_DIR / filename
    raw = path.read_bytes()
    parsed: dict[str, Any] = json.loads(raw)
    canonical_raw = json.dumps(parsed, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return canonical_raw, parsed


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------------------
# Dataset registry — metadata + payload indexed by name
# ---------------------------------------------------------------------------

# Each entry: name -> {meta fields, raw_bytes for checksum, parsed payload}
_DATASETS: dict[str, dict[str, Any]] = {}


def _register_all() -> None:
    """Load all seed datasets and compute real SHA-256 checksums at startup."""
    datasets = [
        {
            "name": "climate_trends",
            "filename": "climate_trends.json",
            # TTL 3600 s (1 hour) — climate data updates hourly
            "ttl_seconds": 3600,
            # Fixed past update time so freshness check is demonstrable
            "updated_at": datetime(2026, 7, 6, 12, 0, 0, tzinfo=timezone.utc),
            "description": "Monthly global surface temperature anomalies (NASA GISS)",
        },
        {
            "name": "agent_registry",
            "filename": "agent_registry.json",
            # TTL 300 s (5 minutes) — agent registry updates frequently
            "ttl_seconds": 300,
            "updated_at": datetime(2026, 7, 6, 11, 45, 0, tzinfo=timezone.utc),
            "description": "NANDA-compatible AI agent capability registry snapshot",
        },
        {
            "name": "market_index",
            "filename": "market_index.json",
            # TTL 86400 s (1 day) — daily market data
            "ttl_seconds": 86400,
            "updated_at": datetime(2026, 7, 6, 9, 0, 0, tzinfo=timezone.utc),
            "description": "Composite AI services market index (daily OHLCV)",
        },
    ]

    for entry in datasets:
        raw, payload = _load_file(entry["filename"])  # type: ignore[arg-type]
        checksum = _sha256(raw)
        _DATASETS[entry["name"]] = {  # type: ignore[index]
            "name": entry["name"],
            "filename": entry["filename"],
            "ttl_seconds": entry["ttl_seconds"],
            "updated_at": entry["updated_at"],
            "description": entry["description"],
            "checksum_sha256": checksum,
            "raw_bytes": raw,
            "payload": payload,
        }


_register_all()


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def get_dataset_meta(name: str) -> dict[str, Any] | None:
    """Return metadata dict for a named dataset, or None if not found."""
    return _DATASETS.get(name)


def get_dataset_payload(name: str) -> bytes | None:
    """Return the raw bytes payload for a named dataset, or None if not found."""
    entry = _DATASETS.get(name)
    if entry is None:
        return None
    raw: bytes = entry["raw_bytes"]
    return raw


def is_stale(name: str) -> bool:
    """Return True if the dataset's age exceeds its TTL."""
    entry = _DATASETS.get(name)
    if entry is None:
        return True
    updated_at: datetime = entry["updated_at"]
    ttl: int = entry["ttl_seconds"]
    age = (datetime.now(tz=timezone.utc) - updated_at).total_seconds()
    return age > ttl


def list_datasets() -> list[str]:
    """Return names of all registered datasets."""
    return list(_DATASETS.keys())
