"""LLM abstraction: tiered routing, cost metering, schema-validated JSON, graceful fallback.
MockLLM is deterministic (offline demo + CI). ClaudeLLM calls the Anthropic API."""
from __future__ import annotations
import json
import os
import re
import time
from .models import ORDER, TP
from .signals import METRIC_TOOL

# Illustrative USD per million tokens (input, output). Replace with your contract rates.
PRICES = {"fast": (1.0, 5.0), "strong": (3.0, 15.0)}


class CostMeter:
    def __init__(self):
        self.calls = []

    def record(self, role, tier, tin, tout, secs):
        self.calls.append({"role": role, "tier": tier, "in": tin, "out": tout, "secs": secs})

    def summary(self):
        usd = sum(c["in"] * PRICES[c["tier"]][0] + c["out"] * PRICES[c["tier"]][1] for c in self.calls) / 1e6
        return {"llm_calls": len(self.calls), "tokens_in": sum(c["in"] for c in self.calls),
                "tokens_out": sum(c["out"] for c in self.calls), "usd": round(usd, 5),
                "llm_secs": round(sum(c["secs"] for c in self.calls), 3)}


class MockLLM:
    """Rule-based stand-in with the same interface and JSON contracts as the real model."""
    name = "mock"

    def __init__(self, meter: CostMeter):
        self.meter = meter

    def complete_json(self, role, payload, tier="fast"):
        t0 = time.perf_counter()
        out = getattr(self, f"_{role}")(payload)
        self.meter.record(role, tier, len(json.dumps(payload)) // 4, len(json.dumps(out)) // 4,
                          time.perf_counter() - t0)
        return out

    def complete_text(self, role, payload, tier="strong"):
        t0 = time.perf_counter()
        out = getattr(self, f"_{role}")(payload)
        self.meter.record(role, tier, len(json.dumps(payload)) // 4, len(out) // 4, time.perf_counter() - t0)
        return out

    def _planner(self, p):
        steps = [{"touchpoint": t["id"], "metric": m, "tool": METRIC_TOOL[m]}
                 for t in p["journey"] for m in t["metrics"]]
        return {"steps": steps, "rationale": "Sweep every touchpoint in journey order; read each metric with its dedicated tool."}

    def _critic(self, p):
        reprobe = [f["id"] for f in p["findings"] if f.get("sustained") is None]
        incident_tps = sorted({f["touchpoint"] for f in p["findings"]}, key=ORDER.get)
        clusters, run = [], []
        for tp in incident_tps:
            if run and ORDER[tp] - ORDER[run[-1]] != 1:
                clusters.append(run)
                run = []
            run.append(tp)
        if run:
            clusters.append(run)
        out = [{"touchpoints": c, "probable_origin": c[0]} for c in clusters if len(c) > 1]
        gaps = [t for t in p["all_touchpoints"] if t not in p["covered"]]
        return {"reprobe": reprobe, "clusters": out, "coverage_gaps": gaps}

    def _synthesizer(self, p):
        if not p["incidents"]:
            return f"All {p['covered']} touchpoints are within standard. Journey health {p['health']}/100."
        top = p["incidents"][0]
        s = (f"Journey health {p['health']}/100 with {len(p['incidents'])} verified incident(s). "
             f"Most urgent: {TP[top['touchpoint']].name} ({top['severity']}).")
        if p["clusters"]:
            c = p["clusters"][0]
            s += (f" The degradation looks connected: probable origin is {TP[c['probable_origin']].name}, "
                  f"affecting {len(c['touchpoints']) - 1} downstream touchpoint(s).")
        return s


SYSTEM = {
    "planner": ("You plan live inspections of a traveller journey. Return ONLY JSON: "
                '{"steps":[{"touchpoint":str,"metric":str,"tool":str}],"rationale":str}. '
                "Use only the given touchpoints, metrics and tools."),
    "critic": ("You review verified findings of a travel-journey inspection. Return ONLY JSON: "
               '{"reprobe":[finding ids to re-measure],"clusters":[{"touchpoints":[ids in journey order],'
               '"probable_origin":id}],"coverage_gaps":[touchpoint ids never inspected]}. '
               "Reprobe findings whose sustained flag is null. Propose clusters only for adjacent touchpoints."),
    "synthesizer": ("Write a 2-3 sentence operations summary for a duty manager from the given verified incidents. "
                    "Use only facts in the input. No speculation."),
}


class ClaudeLLM:
    """Anthropic API backend. Override models with JG_FAST_MODEL / JG_STRONG_MODEL."""
    name = "claude"

    def __init__(self, meter: CostMeter, fallback: MockLLM):
        import anthropic  # pip install anthropic
        self.client = anthropic.Anthropic()
        self.meter, self.fallback = meter, fallback
        self.models = {"fast": os.getenv("JG_FAST_MODEL", "claude-haiku-5-5"),
                       "strong": os.getenv("JG_STRONG_MODEL", "claude-sonnet-5-5")}

    def _call(self, role, payload, tier):
        t0 = time.perf_counter()
        msg = self.client.messages.create(
            model=self.models[tier], max_tokens=1200, system=SYSTEM[role],
            messages=[{"role": "user", "content": json.dumps(payload)}])
        self.meter.record(role, tier, msg.usage.input_tokens, msg.usage.output_tokens, time.perf_counter() - t0)
        return "".join(b.text for b in msg.content if b.type == "text")

    def complete_json(self, role, payload, tier="fast"):
        try:
            text = self._call(role, payload, tier)
            return json.loads(re.search(r"\{.*\}", text, re.S).group(0))
        except Exception:  # network, auth or malformed JSON: degrade, never crash the run
            return self.fallback.complete_json(role, payload, tier)

    def complete_text(self, role, payload, tier="strong"):
        try:
            return self._call(role, payload, tier).strip()
        except Exception:
            return self.fallback.complete_text(role, payload, tier)


def get_llm(kind: str, meter: CostMeter):
    mock = MockLLM(meter)
    if kind == "claude":
        return ClaudeLLM(meter, mock)
    return mock
