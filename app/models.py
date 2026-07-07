"""Pydantic response models for the DataFacts Verifier API."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class DataFactsResponse(BaseModel):
    """Metadata response for GET /api/v1/datafacts?dataset={name}.

    This is the discover step — an agent reads this before fetching the payload.
    """

    dataset: str = Field(description="Dataset name identifier")
    data_facts_url: str = Field(
        description="URL to retrieve the dataset payload",
        examples=["/api/v1/dataset/retrieve?dataset=climate_trends"],
    )
    ttl_seconds: int = Field(description="Time-to-live in seconds for freshness")
    checksum_sha256: str = Field(
        description="SHA-256 hex digest of the dataset payload bytes"
    )
    updated_at: datetime = Field(description="ISO 8601 timestamp of last data update")
    is_stale: bool = Field(
        description="True if age > ttl_seconds — data may be outdated"
    )
    description: str = Field(description="Human-readable description of the dataset")


class HealthResponse(BaseModel):
    """Response for GET /health — always returns 200 OK."""

    status: str = Field(default="ok")
    timestamp: datetime = Field(description="Server UTC timestamp")
    service: str = Field(default="datafacts-verifier")


class ErrorResponse(BaseModel):
    """Error response body."""

    error: str
    detail: str = ""
