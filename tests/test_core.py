import json
import sys
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from journeyguard.agents import Orchestrator, validate_plan
from journeyguard.evals import run_suite
from journeyguard.knowledge import KnowledgeBase
from journeyguard.server import make_handler
from journeyguard.signals import SCENARIOS, ground_truth

KB = str(Path(__file__).resolve().parent.parent / "knowledge")


class CoreTests(unittest.TestCase):
    def test_every_scenario_detects_exactly_the_injected_incidents(self):
        for scenario in SCENARIOS:
            for seed in (1, 2, 3):
                res = Orchestrator(scenario, seed, kb_dir=KB).run()
                found = {(i["touchpoint"], i["metric"]) for i in res["report"]["incidents"]}
                self.assertEqual(found, ground_truth(scenario), (scenario, seed))

    def test_normal_day_has_no_false_alarms_and_full_health(self):
        res = Orchestrator("normal", 5, kb_dir=KB).run()
        self.assertEqual(res["report"]["incidents"], [])
        self.assertEqual(res["report"]["health_score"], 100)

    def test_verifier_catches_every_fabricated_finding(self):
        res = Orchestrator("security_surge", 2, chaos=True, kb_dir=KB).run()
        self.assertEqual(res["stats"]["fabricated_emitted"], 2)
        self.assertEqual(res["stats"]["fabricated_leaked"], 0)
        self.assertEqual(len(res["stats"]["rejected"]), 2)

    def test_findings_are_sustained_after_reprobe(self):
        res = Orchestrator("checkin_outage", 1, kb_dir=KB).run()
        self.assertTrue(all(i["sustained"] for i in res["report"]["incidents"]))

    def test_cascade_origin_is_most_upstream_touchpoint(self):
        res = Orchestrator("arrival_cascade", 1, kb_dir=KB).run()
        self.assertEqual(res["report"]["clusters"][0]["probable_origin"], "flight")

    def test_retrieval_returns_governing_standard(self):
        kb = KnowledgeBase(KB)
        self.assertEqual(kb.standard_for("security", "queue_minutes").id, "STD-SEC-01")
        self.assertEqual(kb.standard_for("transfer", "sentiment").id, "STD-SEN-01")
        self.assertIsNone(kb.standard_for("security", "error_rate"))

    def test_plan_validation_drops_invalid_model_output(self):
        raw = {"steps": [{"touchpoint": "security", "metric": "queue_minutes", "tool": "queue_probe"},
                         {"touchpoint": "security", "metric": "queue_minutes", "tool": "flight_ops_feed"},
                         {"touchpoint": "moon_base", "metric": "queue_minutes", "tool": "queue_probe"}]}
        self.assertEqual(len(validate_plan(raw)), 1)

    def test_eval_suite_summary(self):
        s = run_suite(kb_dir=KB)["summary"]
        self.assertEqual(s["task_success_rate"], 1.0)
        self.assertEqual(s["hallucination_catch_rate"], 1.0)


class ExportTests(unittest.TestCase):
    def test_static_demo_export(self):
        import tempfile
        from journeyguard.export_demo import export
        with tempfile.TemporaryDirectory() as d:
            out = export(d, seeds=(1,), kb_dir=KB)
            data = json.loads((out / "demo-data.js").read_text().split("=", 1)[1].rstrip(";\n"))
            self.assertEqual(len(data["runs"]), len(SCENARIOS) * 2)
            self.assertTrue((out / "index.html").exists())
            run = data["runs"]["security_surge|1|1"]
            self.assertEqual(run["result"]["stats"]["fabricated_leaked"], 0)
            self.assertEqual(run["events"][-1]["kind"], "done")


class ServerTests(unittest.TestCase):
    def test_sse_stream_ends_with_result(self):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler("mock", pace=0, kb_dir=KB))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        try:
            self.assertEqual(json.load(urllib.request.urlopen(base + "/healthz"))["status"], "ok")
            body = urllib.request.urlopen(base + "/api/run?scenario=security_surge&seed=1").read().decode()
            self.assertIn("event: result", body)
            self.assertIn("event: end", body)
            self.assertIn("security", body)
            self.assertIn(b"JourneyGuard", urllib.request.urlopen(base + "/").read())
        finally:
            srv.shutdown()


if __name__ == "__main__":
    unittest.main()
