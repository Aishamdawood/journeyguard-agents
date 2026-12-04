"""Planner -> Inspector -> Verifier -> Critic -> Synthesizer, coordinated by an Orchestrator.

Design rule: LLMs plan, critique and narrate; deterministic code measures and verifies."""
from __future__ import annotations
import time
from dataclasses import asdict
from .knowledge import KnowledgeBase
from .llm import CostMeter, get_llm
from .models import JOURNEY, ORDER, SEVERITY_RANK, TP, UNITS, Finding, Plan, Step
from .signals import METRIC_TOOL, TOOL_DOC, Ledger, SimulatedWorld, call_tool


class Trace:
    def __init__(self, on_event=None):
        self.events, self.on_event = [], on_event

    def emit(self, agent, kind, message, **data):
        ev = {"t": len(self.events), "agent": agent, "kind": kind, "message": message, "data": data}
        self.events.append(ev)
        if self.on_event:
            self.on_event(ev)


def validate_plan(raw) -> list:
    """Never trust model output: keep only steps that name a real touchpoint, metric and matching tool."""
    steps, seen = [], set()
    for s in (raw or {}).get("steps", []):
        tp = TP.get(s.get("touchpoint"))
        m, tool = s.get("metric"), s.get("tool")
        if tp and m in tp.metrics and METRIC_TOOL.get(m) == tool and (tp.id, m) not in seen:
            seen.add((tp.id, m))
            steps.append(Step(tp.id, m, tool))
    return steps


class Planner:
    def __init__(self, llm, trace):
        self.llm, self.trace = llm, trace

    def plan(self) -> Plan:
        payload = {"goal": "Inspect every traveller touchpoint against service standards",
                   "journey": [{"id": t.id, "name": t.name, "channel": t.channel, "metrics": list(t.metrics)}
                               for t in JOURNEY], "tools": TOOL_DOC}
        raw = self.llm.complete_json("planner", payload, "strong")
        steps = validate_plan(raw)
        if not steps:
            self.trace.emit("planner", "guardrail", "Model plan failed validation; using default sweep")
            steps = validate_plan(self.llm.fallback.complete_json("planner", payload, "strong")
                                  if hasattr(self.llm, "fallback") else None)
        self.trace.emit("planner", "plan", f"Plan: {len(steps)} checks across {len({s.touchpoint for s in steps})} touchpoints",
                        rationale=raw.get("rationale", ""), steps=[asdict(s) for s in steps])
        return Plan(steps, raw.get("rationale", ""))


class Inspector:
    """Executor. Calls tools, records evidence, retrieves the governing standard, raises findings."""

    def __init__(self, world, ledger, kb, trace, chaos=False):
        self.world, self.ledger, self.kb, self.trace, self.chaos = world, ledger, kb, trace, chaos
        self.fabricated: set = set()
        self.checks = 0

    def execute(self, steps, tick=0) -> list:
        findings = []
        for s in steps:
            ev = call_tool(s.tool, self.world, self.ledger, s.touchpoint, s.metric, tick)
            self.checks += 1
            std = self.kb.standard_for(s.touchpoint, s.metric)
            sev = std.assess(ev.value) if std else None
            self.trace.emit("inspector", "probe", f"{TP[s.touchpoint].name} · {s.metric} = {ev.value}{ev.unit}",
                            touchpoint=s.touchpoint, metric=s.metric, value=ev.value, evidence=ev.id,
                            standard=std.id if std else None, status=sev or "ok", tick=tick,
                            threshold=std.threshold if std else None, op=std.op if std else None, unit=ev.unit)
            if sev:
                claim = (f"{TP[s.touchpoint].name}: {s.metric} {ev.value}{ev.unit} breaches "
                         f"{std.op} {std.threshold}{ev.unit} ({std.id})")
                f = Finding(self.ledger.next_finding_id(), s.touchpoint, s.metric, ev.value, std.threshold,
                            std.op, std.id, sev, [ev.id], claim)
                findings.append(f)
                self.trace.emit("inspector", "finding", claim, finding=f.id, severity=sev, touchpoint=s.touchpoint)
        if self.chaos and tick == 0:
            findings += self._fabricate()
        return findings

    def reprobe(self, finding, tick):
        step = Step(finding.touchpoint, finding.metric, METRIC_TOOL[finding.metric])
        ev = call_tool(step.tool, self.world, self.ledger, step.touchpoint, step.metric, tick)
        std = self.kb.by_id(finding.standard_id)
        finding.sustained = bool(std and std.assess(ev.value))
        finding.evidence_ids.append(ev.id)
        self.trace.emit("inspector", "reprobe", f"{finding.id} re-measured: {ev.value}{ev.unit} "
                        f"({'sustained' if finding.sustained else 'transient'})",
                        finding=finding.id, touchpoint=finding.touchpoint, value=ev.value)

    def _fabricate(self):
        """Demo-only: simulate model hallucinations so the verifier has something to catch."""
        out = [Finding(self.ledger.next_finding_id(), "hotel_checkin", "queue_minutes", 31, 10, "max",
                       "STD-HOT-01", "critical", ["E999"], "Hotel check-in: queue_minutes 31min breaches max 10min (STD-HOT-01)")]
        real = next((e for e in self.ledger.items.values()
                     if e.touchpoint == "security" and e.metric == "queue_minutes"), None)
        if real:
            out.append(Finding(self.ledger.next_finding_id(), "security", "queue_minutes", 41, 15, "max",
                               "STD-SEC-01", "critical", [real.id],
                               "Security screening: queue_minutes 41min breaches max 15min (STD-SEC-01)"))
        for f in out:
            self.fabricated.add(f.id)
        self.trace.emit("inspector", "chaos", f"[demo] injected {len(out)} fabricated findings to test the verifier",
                        findings=[f.id for f in out])
        return out


class Verifier:
    """Deterministic. Re-derives every claim from the ledger and the standards corpus."""

    def __init__(self, ledger, kb, trace):
        self.ledger, self.kb, self.trace = ledger, kb, trace

    def check(self, f: Finding):
        if not f.evidence_ids:
            return "no evidence cited"
        evs = [self.ledger.get(i) for i in f.evidence_ids]
        if any(e is None for e in evs):
            return "cited evidence does not exist"
        if any(e.touchpoint != f.touchpoint or e.metric != f.metric for e in evs):
            return "evidence belongs to a different touchpoint or metric"
        if abs(evs[0].value - f.value) > 1e-9:
            return f"claimed value {f.value} does not match evidence {evs[0].value}"
        std = self.kb.by_id(f.standard_id)
        if not std or std.metric != f.metric or std.touchpoint not in (f.touchpoint, "*"):
            return "standard does not govern this touchpoint and metric"
        if std.threshold != f.threshold or std.op != f.op:
            return "threshold does not match the cited standard"
        if std.assess(evs[0].value) != f.severity:
            return "severity does not follow from value and standard"
        return None

    def verify(self, findings):
        ok, bad = [], []
        for f in findings:
            reason = self.check(f)
            if reason:
                bad.append((f, reason))
                self.trace.emit("verifier", "rejected", f"{f.id} rejected: {reason}", finding=f.id)
            else:
                ok.append(f)
                self.trace.emit("verifier", "verified", f"{f.id} verified against {f.standard_id}", finding=f.id)
        return ok, bad


class Critic:
    def __init__(self, llm, trace):
        self.llm, self.trace = llm, trace

    def review(self, verified, covered):
        payload = {"findings": [{"id": f.id, "touchpoint": f.touchpoint, "metric": f.metric,
                                 "severity": f.severity, "sustained": f.sustained} for f in verified],
                   "covered": sorted(covered), "all_touchpoints": [t.id for t in JOURNEY]}
        out = self.llm.complete_json("critic", payload, "strong")
        valid = {f.id for f in verified}
        out["reprobe"] = [i for i in out.get("reprobe", []) if i in valid]
        out["coverage_gaps"] = [t for t in out.get("coverage_gaps", []) if t in TP]
        out["clusters"] = [c for c in out.get("clusters", [])
                           if c.get("probable_origin") in TP and all(t in TP for t in c.get("touchpoints", []))]
        self.trace.emit("critic", "critique",
                        f"Critic: {len(out['reprobe'])} to re-measure, {len(out['clusters'])} cluster(s), "
                        f"{len(out['coverage_gaps'])} coverage gap(s)", **out)
        return out


class Synthesizer:
    PENALTY = {"critical": 25, "high": 15, "medium": 7}

    def __init__(self, llm, kb, trace):
        self.llm, self.kb, self.trace = llm, kb, trace

    def report(self, scenario, verified, clusters, covered):
        inc = sorted(verified, key=lambda f: (-SEVERITY_RANK[f.severity], ORDER[f.touchpoint]))
        health = max(0, 100 - sum(self.PENALTY[f.severity] for f in inc))
        incidents = []
        for f in inc:
            d = asdict(f)
            d["playbook"] = self.kb.by_id(f.standard_id).playbook
            d["touchpoint_name"] = TP[f.touchpoint].name
            incidents.append(d)
        payload = {"incidents": incidents, "clusters": clusters, "health": health, "covered": len(covered)}
        narrative = self.llm.complete_text("synthesizer", payload, "strong")
        self.trace.emit("synthesizer", "report", narrative, health=health)
        return {"scenario": scenario, "health_score": health, "incidents": incidents,
                "clusters": clusters, "narrative": narrative}


class Orchestrator:
    def __init__(self, scenario="normal", seed=7, chaos=False, llm="mock", on_event=None, max_rounds=2,
                 kb_dir=None):
        self.scenario, self.seed, self.chaos, self.max_rounds = scenario, seed, chaos, max_rounds
        self.trace = Trace(on_event)
        self.meter = CostMeter()
        self.llm = get_llm(llm, self.meter)
        self.kb = KnowledgeBase(kb_dir)
        self.world = SimulatedWorld(scenario, seed)

    def run(self) -> dict:
        t0 = time.perf_counter()
        ledger = Ledger()
        tr = self.trace
        tr.emit("orchestrator", "start", f"Inspection started · scenario={self.scenario} · llm={self.llm.name}")
        inspector = Inspector(self.world, ledger, self.kb, tr, self.chaos)
        verifier, critic = Verifier(ledger, self.kb, tr), Critic(self.llm, tr)
        plan = Planner(self.llm, tr).plan()
        findings = inspector.execute(plan.steps, tick=0)
        verified, rejected = verifier.verify(findings)
        clusters = []
        for rnd in range(1, self.max_rounds + 1):
            critique = critic.review(verified, ledger.touchpoints_seen())
            clusters = critique["clusters"]
            gap_steps = [Step(t, m, METRIC_TOOL[m]) for t in critique["coverage_gaps"] for m in TP[t].metrics]
            targets = [f for f in verified if f.id in critique["reprobe"]]
            if not gap_steps and not targets:
                break
            tr.emit("orchestrator", "loop", f"Round {rnd}: acting on critique")
            more = inspector.execute(gap_steps, tick=rnd) if gap_steps else []
            for f in targets:
                inspector.reprobe(f, tick=rnd)
            new_ok, new_bad = verifier.verify(more)
            verified += new_ok
            rejected += new_bad
            verified, again_bad = verifier.verify(verified) if targets else (verified, [])
            rejected += again_bad
        report = Synthesizer(self.llm, self.kb, tr).report(self.scenario, verified, clusters, ledger.touchpoints_seen())
        rejected_ids = {f.id for f, _ in rejected}
        stats = {"checks": inspector.checks, "findings_raised": len(findings), "verified": len(verified),
                 "rejected": [{"finding": f.id, "reason": r} for f, r in rejected],
                 "fabricated_emitted": len(inspector.fabricated),
                 "fabricated_leaked": len(inspector.fabricated - rejected_ids),
                 "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1)}
        tr.emit("orchestrator", "done", "Inspection complete", stats=stats)
        return {"report": report, "stats": stats, "usage": self.meter.summary(),
                "evidence": [asdict(e) for e in ledger.items.values()]}
