"""Zero-dependency demo server: static UI + Server-Sent Events stream of the agent trace."""
from __future__ import annotations
import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from .agents import Orchestrator
from .evals import run_suite
from .models import JOURNEY
from .signals import SCENARIOS

STATIC = Path(__file__).parent / "static"


def make_handler(llm="mock", pace=0.12, kb_dir=None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _json(self, obj, code=200):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            url, q = urlparse(self.path), parse_qs(urlparse(self.path).query)
            if url.path == "/":
                body = (STATIC / "index.html").read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif url.path == "/healthz":
                self._json({"status": "ok", "llm": llm})
            elif url.path == "/api/journey":
                self._json({"journey": [t.__dict__ for t in JOURNEY],
                            "scenarios": {k: v["desc"] for k, v in SCENARIOS.items()}})
            elif url.path == "/api/evals":
                self._json(run_suite(llm, kb_dir=kb_dir))
            elif url.path == "/api/run":
                self._run(q)
            else:
                self._json({"error": "not found"}, 404)

        def _run(self, q):
            scenario = q.get("scenario", ["normal"])[0]
            if scenario not in SCENARIOS:
                return self._json({"error": f"unknown scenario {scenario}"}, 400)
            try:
                seed = int(q.get("seed", ["7"])[0])
            except ValueError:
                return self._json({"error": "seed must be an integer"}, 400)
            chaos = q.get("chaos", ["0"])[0] == "1"
            try:
                delay = min(max(float(q.get("pace", [pace])[0]), 0.0), 1.0)
            except ValueError:
                delay = pace
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()

            def send(data, event=None):
                msg = (f"event: {event}\n" if event else "") + f"data: {json.dumps(data)}\n\n"
                self.wfile.write(msg.encode())
                self.wfile.flush()

            def on_event(ev):
                send(ev)
                time.sleep(delay)

            try:
                result = Orchestrator(scenario, seed, chaos, llm, on_event, kb_dir=kb_dir).run()
                send({k: result[k] for k in ("report", "stats", "usage")}, "result")
                send({}, "end")
            except (BrokenPipeError, ConnectionResetError):
                pass

    return Handler


def serve(host="127.0.0.1", port=8000, llm="mock", pace=0.12, kb_dir=None):
    srv = ThreadingHTTPServer((host, port), make_handler(llm, pace, kb_dir))
    print(f"JourneyGuard demo on http://{host}:{srv.server_address[1]}  (llm={llm})")
    srv.serve_forever()


if __name__ == "__main__":
    serve(port=int(os.getenv("PORT", "8000")))
