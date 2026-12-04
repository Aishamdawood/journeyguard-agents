"""Evaluation harness: task success, precision/recall, hallucination catch rate, cost and latency."""
from __future__ import annotations
from .agents import Orchestrator
from .signals import SCENARIOS, ground_truth


def run_suite(llm="mock", seeds=(1, 2, 3), kb_dir=None) -> dict:
    rows = []
    for scenario in SCENARIOS:
        for chaos in (False, True):
            for seed in seeds:
                res = Orchestrator(scenario, seed, chaos, llm, kb_dir=kb_dir).run()
                found = {(i["touchpoint"], i["metric"]) for i in res["report"]["incidents"]}
                truth = ground_truth(scenario)
                tp = len(found & truth)
                rows.append({"scenario": scenario, "chaos": chaos, "seed": seed,
                             "success": found == truth, "tp": tp, "fp": len(found - truth), "fn": len(truth - found),
                             "fab": res["stats"]["fabricated_emitted"], "leak": res["stats"]["fabricated_leaked"],
                             "ms": res["stats"]["elapsed_ms"], "usd": res["usage"]["usd"],
                             "tokens": res["usage"]["tokens_in"] + res["usage"]["tokens_out"]})
    tp, fp, fn = (sum(r[k] for r in rows) for k in ("tp", "fp", "fn"))
    fab, leak = sum(r["fab"] for r in rows), sum(r["leak"] for r in rows)
    n = len(rows)
    summary = {"runs": n, "task_success_rate": round(sum(r["success"] for r in rows) / n, 3),
               "precision": round(tp / (tp + fp), 3) if tp + fp else 1.0,
               "recall": round(tp / (tp + fn), 3) if tp + fn else 1.0,
               "fabricated_findings_injected": fab, "fabricated_findings_leaked": leak,
               "hallucination_catch_rate": round(1 - leak / fab, 3) if fab else 1.0,
               "avg_latency_ms": round(sum(r["ms"] for r in rows) / n, 1),
               "avg_cost_usd": round(sum(r["usd"] for r in rows) / n, 5),
               "avg_tokens": round(sum(r["tokens"] for r in rows) / n)}
    return {"summary": summary, "rows": rows}
