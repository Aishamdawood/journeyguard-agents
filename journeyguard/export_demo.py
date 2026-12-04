"""Record real engine runs and write a static demo (docs/) that GitHub Pages can serve."""
from __future__ import annotations
import json
import shutil
from pathlib import Path
from .agents import Orchestrator
from .evals import run_suite
from .models import JOURNEY
from .signals import SCENARIOS

STATIC = Path(__file__).parent / "static"


def export(out_dir="docs", seeds=(1, 2, 3), kb_dir=None) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    runs = {}
    for scenario in SCENARIOS:
        for seed in seeds:
            for chaos in (False, True):
                events = []
                res = Orchestrator(scenario, seed, chaos, "mock", events.append, kb_dir=kb_dir).run()
                runs[f"{scenario}|{seed}|{int(chaos)}"] = {
                    "events": events, "result": {k: res[k] for k in ("report", "stats", "usage")}}
    data = {"meta": {"journey": [t.__dict__ for t in JOURNEY],
                     "scenarios": {k: v["desc"] for k, v in SCENARIOS.items()}, "seeds": list(seeds)},
            "runs": runs, "evals": run_suite("mock", seeds=seeds, kb_dir=kb_dir)}
    payload = json.dumps(data, separators=(",", ":"))
    (out / "demo-data.js").write_text("window.DEMO_DATA=" + payload + ";\n", encoding="utf-8")
    shutil.copy(STATIC / "index.html", out / "index.html")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    return out
