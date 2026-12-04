import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
try:
    from fastapi.testclient import TestClient
    from journeyguard.api_fastapi import app
except Exception:  # optional dependency not installed
    app = None


@unittest.skipIf(app is None, "fastapi/httpx not installed")
class ApiTests(unittest.TestCase):
    def test_inspect_endpoint(self):
        c = TestClient(app)
        r = c.post("/inspect", json={"scenario": "security_surge", "seed": 1})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["report"]["incidents"])
        self.assertEqual(c.post("/inspect", json={"scenario": "nope"}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
