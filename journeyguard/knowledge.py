"""Hybrid retrieval over the service-standards corpus: BM25 ranking + metadata filters."""
from __future__ import annotations
import math
import re
from collections import Counter
from dataclasses import dataclass
import os
from pathlib import Path

DEFAULT_KB = os.getenv("JG_KB_DIR") or str(Path(__file__).resolve().parent.parent / "knowledge")

STD_RE = re.compile(r"^- (STD-[A-Z]+-\d+) \| touchpoint=(\S+) \| metric=(\S+) \| (max|min)=(-?[\d.]+) \| (.+)$")
TOKEN = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class Standard:
    id: str
    touchpoint: str
    metric: str
    op: str
    threshold: float
    text: str
    playbook: str

    def assess(self, value: float):
        """Return a severity string if value breaches the standard, else None."""
        if self.op == "max":
            if value <= self.threshold:
                return None
            ratio = value / self.threshold
            return "critical" if ratio >= 2 else "high" if ratio >= 1.4 else "medium"
        if value >= self.threshold:
            return None
        return "high" if value < -0.5 else "medium"


def _tokens(text: str):
    return TOKEN.findall(text.lower().replace("_", " "))


class KnowledgeBase:
    def __init__(self, directory=None):
        directory = directory or DEFAULT_KB
        self.standards: dict = {}
        self.chunks: list = []  # (text, standard_id | None)
        for path in sorted(Path(directory).glob("*.md")):
            for line in path.read_text(encoding="utf-8").splitlines():
                m = STD_RE.match(line.strip())
                if m:
                    sid, tp, metric, op, thr, rest = m.groups()
                    rule, _, playbook = rest.partition("Playbook:")
                    std = Standard(sid, tp, metric, op, float(thr), rule.strip(), playbook.strip())
                    self.standards[sid] = std
                    self.chunks.append((f"{tp} {metric} {rule}", sid))
                elif line.strip() and not line.startswith(("#", "-", "`")):
                    self.chunks.append((line.strip(), None))
        if not self.standards:
            raise FileNotFoundError(f"No service standards found in {Path(directory).resolve()}. "
                                    "Run from the repo root or set JG_KB_DIR.")
        self._docs = [Counter(_tokens(t)) for t, _ in self.chunks]
        self._avg = sum(sum(d.values()) for d in self._docs) / max(len(self._docs), 1)
        df = Counter(tok for d in self._docs for tok in d)
        n = len(self._docs)
        self._idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def search(self, query: str, k: int = 3):
        q, scored = _tokens(query), []
        for i, d in enumerate(self._docs):
            dl, score = sum(d.values()), 0.0
            for t in q:
                f = d.get(t, 0)
                if f:
                    score += self._idf[t] * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * dl / self._avg))
            if score > 0:
                scored.append((score, i))
        scored.sort(reverse=True)
        return [self.chunks[i] + (round(s, 3),) for s, i in scored[:k]]

    def standard_for(self, touchpoint: str, metric: str):
        """Retrieve the governing standard (BM25 candidates, then exact metadata match)."""
        hits = self.search(f"{touchpoint} {metric}", k=8)
        cands = [self.standards[sid] for _, sid, _ in hits
                 if sid and self.standards[sid].metric == metric
                 and self.standards[sid].touchpoint in (touchpoint, "*")]
        cands.sort(key=lambda s: s.touchpoint == "*")  # specific beats generic
        return cands[0] if cands else None

    def by_id(self, sid: str):
        return self.standards.get(sid)

    def notes(self, k: int = 2):
        return [t for t, sid in self.chunks if sid is None][:k]
