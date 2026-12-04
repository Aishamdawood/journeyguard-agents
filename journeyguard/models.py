from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class Touchpoint:
    id: str
    name: str
    stage: str
    channel: str  # "digital" | "physical"
    metrics: tuple


JOURNEY = (
    Touchpoint("web_booking", "Booking site & app", "Plan", "digital", ("error_rate", "p95_latency_ms", "sentiment")),
    Touchpoint("checkin_app", "Mobile check-in", "Pre-trip", "digital", ("error_rate", "p95_latency_ms", "sentiment")),
    Touchpoint("airport_bagdrop", "Bag drop", "Departure", "physical", ("queue_minutes", "sentiment")),
    Touchpoint("security", "Security screening", "Departure", "physical", ("queue_minutes", "sentiment")),
    Touchpoint("flight", "Flight operations", "Transit", "physical", ("delay_minutes", "sentiment")),
    Touchpoint("immigration", "Arrival immigration", "Arrival", "physical", ("queue_minutes", "sentiment")),
    Touchpoint("transfer", "Ground transfer", "Arrival", "physical", ("wait_minutes", "sentiment")),
    Touchpoint("hotel_checkin", "Hotel check-in", "Stay", "physical", ("queue_minutes", "sentiment")),
    Touchpoint("experience", "Tour / attraction entry", "Experience", "physical", ("queue_minutes", "sentiment")),
)
TP = {t.id: t for t in JOURNEY}
ORDER = {t.id: i for i, t in enumerate(JOURNEY)}
UNITS = {"error_rate": "%", "p95_latency_ms": "ms", "queue_minutes": "min",
         "wait_minutes": "min", "delay_minutes": "min", "sentiment": ""}
SEVERITY_RANK = {"critical": 3, "high": 2, "medium": 1}


@dataclass
class Evidence:
    id: str
    touchpoint: str
    metric: str
    value: float
    unit: str
    tool: str
    source: str
    observed_at: str


@dataclass
class Finding:
    id: str
    touchpoint: str
    metric: str
    value: float
    threshold: float
    op: str
    standard_id: str
    severity: str
    evidence_ids: list
    claim: str
    sustained: Optional[bool] = None


@dataclass
class Step:
    touchpoint: str
    metric: str
    tool: str


@dataclass
class Plan:
    steps: list = field(default_factory=list)
    rationale: str = ""
