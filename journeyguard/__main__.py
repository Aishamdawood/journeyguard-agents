import argparse
import json
import os
from .agents import Orchestrator
from .evals import run_suite
from .export_demo import export
from .server import serve
from .signals import SCENARIOS


def main():
    p = argparse.ArgumentParser(prog="journeyguard")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run one inspection and print the agent trace")
    r.add_argument("--scenario", default="security_surge", choices=sorted(SCENARIOS))
    r.add_argument("--seed", type=int, default=7)
    r.add_argument("--chaos", action="store_true", help="inject fabricated findings to test the verifier")
    r.add_argument("--llm", default="mock", choices=["mock", "claude"])
    r.add_argument("--json", action="store_true")
    e = sub.add_parser("eval", help="run the evaluation suite")
    e.add_argument("--llm", default="mock", choices=["mock", "claude"])
    s = sub.add_parser("serve", help="start the live demo")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=int(os.getenv("PORT", "8000")))
    s.add_argument("--llm", default="mock", choices=["mock", "claude"])
    x = sub.add_parser("export-demo", help="write the static GitHub Pages demo to docs/")
    x.add_argument("--out", default="docs")
    a = p.parse_args()

    if a.cmd == "run":
        out = Orchestrator(a.scenario, a.seed, a.chaos, a.llm,
                           None if a.json else lambda ev: print(f"[{ev['agent']:<12}] {ev['message']}")).run()
        if a.json:
            print(json.dumps(out, indent=2))
    elif a.cmd == "eval":
        res = run_suite(a.llm)
        for k, v in res["summary"].items():
            print(f"{k:<32}{v}")
    elif a.cmd == "export-demo":
        print(f"wrote static demo to {export(a.out)}")
    else:
        serve(a.host, a.port, a.llm)


main()
