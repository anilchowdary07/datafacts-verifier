"""Tests for the DataFacts Verifier API.

Covers: health check, metadata endpoint, retrieve endpoint, integrity verification,
and the full DataFacts workflow (discover → retrieve → verify checksum).
"""

from __future__ import annotations

import hashlib

import pytest
from fastapi.testclient import TestClient

from app.datasets import list_datasets
from app.main import app

client = TestClient(app)


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------


class TestHealth:
    def test_health_returns_200(self) -> None:
        resp = client.get("/health")
        assert resp.status_code == 200

    def test_health_response_shape(self) -> None:
        resp = client.get("/health")
        data = resp.json()
        assert data["status"] == "ok"
        assert data["service"] == "datafacts-verifier"
        assert "timestamp" in data

    def test_health_is_fast(self) -> None:
        import time

        start = time.perf_counter()
        resp = client.get("/health")
        elapsed_ms = (time.perf_counter() - start) * 1000
        assert resp.status_code == 200
        # Should be well under 200ms in test; this is just a regression guard
        assert elapsed_ms < 5000  # generous for CI


# ---------------------------------------------------------------------------
# DataFacts metadata endpoint
# ---------------------------------------------------------------------------


class TestDataFactsMetadata:
    @pytest.mark.parametrize("name", ["climate_trends", "agent_registry", "market_index"])
    def test_all_datasets_return_200(self, name: str) -> None:
        resp = client.get(f"/api/v1/datafacts?dataset={name}")
        assert resp.status_code == 200

    def test_response_shape(self) -> None:
        resp = client.get("/api/v1/datafacts?dataset=climate_trends")
        data = resp.json()
        required = {
            "dataset",
            "data_facts_url",
            "ttl_seconds",
            "checksum_sha256",
            "updated_at",
            "is_stale",
            "description",
        }
        assert required.issubset(data.keys()), f"Missing keys: {required - data.keys()}"

    def test_checksum_is_64_hex_chars(self) -> None:
        resp = client.get("/api/v1/datafacts?dataset=climate_trends")
        checksum = resp.json()["checksum_sha256"]
        assert len(checksum) == 64
        assert all(c in "0123456789abcdef" for c in checksum)

    def test_ttl_positive_integer(self) -> None:
        resp = client.get("/api/v1/datafacts?dataset=market_index")
        assert resp.json()["ttl_seconds"] > 0

    def test_unknown_dataset_returns_404(self) -> None:
        resp = client.get("/api/v1/datafacts?dataset=does_not_exist")
        assert resp.status_code == 404

    def test_data_facts_url_contains_dataset_name(self) -> None:
        resp = client.get("/api/v1/datafacts?dataset=market_index")
        url = resp.json()["data_facts_url"]
        assert "market_index" in url


# ---------------------------------------------------------------------------
# Dataset retrieval endpoint
# ---------------------------------------------------------------------------


class TestDatasetRetrieve:
    @pytest.mark.parametrize("name", ["climate_trends", "agent_registry", "market_index"])
    def test_retrieve_returns_200(self, name: str) -> None:
        resp = client.get(f"/api/v1/dataset/retrieve?dataset={name}")
        assert resp.status_code == 200

    def test_retrieve_returns_json_bytes(self) -> None:
        resp = client.get("/api/v1/dataset/retrieve?dataset=climate_trends")
        # Should parse as valid JSON
        import json

        data = json.loads(resp.content)
        assert "dataset" in data

    def test_retrieve_unknown_dataset_returns_404(self) -> None:
        resp = client.get("/api/v1/dataset/retrieve?dataset=phantom")
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# DataFacts workflow — THE CRITICAL TEST
# Step 1: GET /api/v1/datafacts   → checksum
# Step 3: GET /api/v1/dataset/retrieve → raw bytes
# Step 4: sha256(raw_bytes) == checksum_sha256
# ---------------------------------------------------------------------------


class TestIntegrityWorkflow:
    @pytest.mark.parametrize("name", ["climate_trends", "agent_registry", "market_index"])
    def test_checksum_matches_payload(self, name: str) -> None:
        """The core DataFacts guarantee: checksum_sha256 must match sha256(payload bytes)."""
        # Step 1: discover
        meta_resp = client.get(f"/api/v1/datafacts?dataset={name}")
        assert meta_resp.status_code == 200
        expected_checksum = meta_resp.json()["checksum_sha256"]

        # Step 3: retrieve
        payload_resp = client.get(f"/api/v1/dataset/retrieve?dataset={name}")
        assert payload_resp.status_code == 200

        # Step 4: verify
        actual_checksum = hashlib.sha256(payload_resp.content).hexdigest()
        assert actual_checksum == expected_checksum, (
            f"Integrity failure for dataset '{name}': "
            f"expected {expected_checksum}, got {actual_checksum}"
        )

    def test_tampered_payload_would_fail_checksum(self) -> None:
        """If the payload is tampered, the checksum would NOT match.

        This test validates the threat-model works by computing a checksum
        over tampered bytes and asserting it differs from the declared checksum.
        """
        meta_resp = client.get("/api/v1/datafacts?dataset=climate_trends")
        expected_checksum = meta_resp.json()["checksum_sha256"]

        payload_resp = client.get("/api/v1/dataset/retrieve?dataset=climate_trends")
        tampered = payload_resp.content + b"  # injected garbage"
        tampered_checksum = hashlib.sha256(tampered).hexdigest()

        assert tampered_checksum != expected_checksum, (
            "Tampered payload should produce a different checksum"
        )


# ---------------------------------------------------------------------------
# Dataset listing
# ---------------------------------------------------------------------------


class TestDatasetListing:
    def test_list_datasets_returns_all_three(self) -> None:
        resp = client.get("/api/v1/datasets")
        assert resp.status_code == 200
        names = set(resp.json()["datasets"])
        assert names == {"climate_trends", "agent_registry", "market_index"}

    def test_list_datasets_matches_internal_registry(self) -> None:
        resp = client.get("/api/v1/datasets")
        api_names = set(resp.json()["datasets"])
        internal_names = set(list_datasets())
        assert api_names == internal_names
