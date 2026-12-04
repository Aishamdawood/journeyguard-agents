"""Live signal layer. SimulatedWorld is a drop-in stand-in for real providers
(queue cameras / Wi-Fi sensing, synthetic monitoring, flight-ops feeds, review APIs)."""
from __future__ import annotations
import random
from datetime import datetime, timedelta, timezone
from .models import Evidence, UNITS

BASELINE = {
    ("web_booking", "error_rate"): 0.4, ("web_booking", "p95_latency_ms"): 1400,
    ("checkin_app", "error_rate"): 0.5, ("checkin_app", "p95_latency_ms"): 1200,
    ("airport_bagdrop", "queue_minutes"): 6, ("security", "queue_minutes"): 8,
    ("flight", "delay_minutes"): 10, ("immigration", "queue_minutes"): 14,
    ("transfer", "wait_minutes"): 7, ("hotel_checkin", "queue_minutes"): 4,
    ("experience", "queue_minutes"): 10,
}
SENTIMENT_BASE = 0.35

SCENARIOS = {
    "normal": {"desc": "Healthy day: every touchpoint within standard.", "overrides": {}},
    "security_surge": {
        "desc": "Security queue spikes and boarding slips.",
        "overrides": {("security", "queue_minutes"): 38, ("security", "sentiment"): -0.55,
                      ("flight", "delay_minutes"): 35}},
    "checkin_outage": {
        "desc": "Check-in app degrades; travellers flood the bag-drop desk.",
        "overrides": {("checkin_app", "error_rate"): 14.0, ("checkin_app", "p95_latency_ms"): 6400,
                      ("checkin_app", "sentiment"): -0.6, ("airport_bagdrop", "queue_minutes"): 21}},
    "arrival_cascade": {
        "desc": "Long flight delay cascades through arrival, transfer and hotel.",
        "overrides": {("flight", "delay_minutes"): 95, ("immigration", "queue_minutes"): 31,
                      ("transfer", "wait_minutes"): 42, ("transfer", "sentiment"): -0.45,
                      ("hotel_checkin", "queue_minutes"): 26}},
}

METRIC_TOOL = {"queue_minutes": "queue_probe", "wait_minutes": "queue_probe",
               "error_rate": "synthetic_probe", "p95_latency_ms": "synthetic_probe",
               "delay_minutes": "flight_ops_feed", "sentiment": "review_sentiment"}
TOOL_DOC = {
    "queue_probe": "Live physical queue / wait time in minutes at a touchpoint",
    "synthetic_probe": "Synthetic transaction against a digital touchpoint: error rate %, p95 latency ms",
    "flight_ops_feed": "Flight operations feed: departure delay in minutes",
    "review_sentiment": "Rolling sentiment score (-1..1) of fresh traveller reviews and social posts",
}


def ground_truth(scenario: str) -> set:
    return set(SCENARIOS[scenario]["overrides"].keys())


class SimulatedWorld:
    T0 = datetime(2026, 12, 3, 8, 0, tzinfo=timezone.utc)

    def __init__(self, scenario: str = "normal", seed: int = 7):
        if scenario not in SCENARIOS:
            raise ValueError(f"unknown scenario {scenario!r}; choose from {sorted(SCENARIOS)}")
        self.scenario, self.seed = scenario, seed
        self.overrides = SCENARIOS[scenario]["overrides"]
        self.source = f"simulated:{scenario}"

    def read(self, tp: str, metric: str, tick: int = 0):
        rnd = random.Random(f"{self.seed}|{tp}|{metric}|{tick}")
        base = self.overrides.get((tp, metric),
                                  SENTIMENT_BASE if metric == "sentiment" else BASELINE[(tp, metric)])
        value = round(base * (1 + rnd.uniform(-0.04, 0.04)), 2)
        return value, (self.T0 + timedelta(minutes=5 * tick)).isoformat()


class Ledger:
    """Append-only evidence store. Every claim an agent makes must point into it."""

    def __init__(self):
        self.items: dict = {}
        self._e = 0
        self._f = 0

    def record(self, tool, tp, metric, value, observed_at, source) -> Evidence:
        self._e += 1
        ev = Evidence(f"E{self._e}", tp, metric, value, UNITS[metric], tool, source, observed_at)
        self.items[ev.id] = ev
        return ev

    def get(self, evidence_id):
        return self.items.get(evidence_id)

    def next_finding_id(self) -> str:
        self._f += 1
        return f"F{self._f}"

    def touchpoints_seen(self) -> set:
        return {e.touchpoint for e in self.items.values()}


def call_tool(name, world, ledger, tp, metric, tick=0) -> Evidence:
    if METRIC_TOOL.get(metric) != name:
        raise ValueError(f"tool {name!r} cannot read metric {metric!r}")
    value, ts = world.read(tp, metric, tick)
    return ledger.record(name, tp, metric, value, ts, world.source)
