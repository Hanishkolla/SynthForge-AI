"""Versioned, strictly separated public and private pilot task contracts."""
from __future__ import annotations

import calendar
import hashlib
import json
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SCHEMA_VERSION = "0.1"
GENERATOR_VERSION = "1"
FAMILY = "analytics.monthly_paid_revenue"
PUBLIC_FILES = {"customers.csv", "orders.csv", "database.sqlite"}
REGIONS = ("East", "North", "South", "West")


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class GenerationConfig(Contract):
    seed: int = Field(ge=0, le=2**32 - 1)
    month: str = "2025-01"
    random_orders: int = Field(default=24, ge=0, le=5000)

    @field_validator("month")
    @classmethod
    def valid_month(cls, value: str) -> str:
        if len(value) != 7 or value[4] != "-":
            raise ValueError("month must be YYYY-MM")
        try:
            start = date.fromisoformat(value + "-01")
        except ValueError as exc:
            raise ValueError("invalid calendar month") from exc
        if not 2000 <= start.year <= 2099:
            raise ValueError("year must be 2000–2099")
        return value

    def bounds(self) -> tuple[str, str]:
        start = date.fromisoformat(self.month + "-01")
        end = date(start.year + (start.month == 12), start.month % 12 + 1, 1)
        return start.isoformat(), end.isoformat()

    def last_day(self) -> str:
        start = date.fromisoformat(self.month + "-01")
        return date(start.year, start.month, calendar.monthrange(start.year, start.month)[1]).isoformat()


def task_id(config: GenerationConfig) -> str:
    payload = {
        "family": FAMILY,
        "generator_version": GENERATOR_VERSION,
        "schema_version": SCHEMA_VERSION,
        "config": config.model_dump(mode="json"),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return "sf-" + hashlib.sha256(canonical.encode()).hexdigest()[:24]


class ManifestEntry(Contract):
    name: Literal["customers.csv", "orders.csv", "database.sqlite"]
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size_bytes: int = Field(gt=0)


class PublicTask(Contract):
    schema_version: Literal["0.1"] = SCHEMA_VERSION
    generator_version: Literal["1"] = GENERATOR_VERSION
    task_id: str = Field(pattern=r"^sf-[0-9a-f]{24}$")
    domain: Literal["data_analytics"] = "data_analytics"
    family: Literal["analytics.monthly_paid_revenue"] = FAMILY
    title: str
    professional_context: str
    instructions: str
    available_tools: list[str]
    constraints: list[str]
    expected_columns: list[str]
    difficulty: Literal[1] = 1
    difficulty_calibrated: Literal[False] = False
    split: Literal["pilot"] = "pilot"
    config: GenerationConfig
    artifacts: list[ManifestEntry]
    generation_method: Literal["procedural"] = "procedural"
    provenance: Literal["synthetic; no external data"] = "synthetic; no external data"


class RevenueRow(Contract):
    region: Literal["East", "North", "South", "West"]
    revenue_cents: int = Field(gt=0)


class PrivateEvaluator(Contract):
    schema_version: Literal["0.1"] = SCHEMA_VERSION
    task_id: str = Field(pattern=r"^sf-[0-9a-f]{24}$")
    reference_sql: str
    expected_rows: list[RevenueRow]
    scoring: Literal["exact_ordered_integer_rows"] = "exact_ordered_integer_rows"
