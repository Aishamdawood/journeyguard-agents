# JourneyGuard
![CI](https://github.com/Aishamdawood/journeyguard-agents/docs/journeyguard-agents)
**[Live demo](https://aishamdawood.github.io/journeyguard-agents/)** · Python 3.10+ · zero runtime dependencies · MIT
**A multi-agent system that inspects every traveller touchpoint in real time, finds where the journey is breaking, and proves each claim before it reaches an operator.**

A traveller's trip is a chain of touchpoints: booking, check-in, bag drop, security, flight, immigration, transfer, hotel, experience. When one degrades, the damage cascades down the chain. JourneyGuard watches the whole chain, measures each touchpoint against written service standards, separates real incidents from noise, traces the probable origin of a cascade, and recommends the playbook action for each incident.

> \*\*Live demo (runs from this repo via GitHub Pages): https://`<your-github-username>`.github.io/journeyguard-agents/\*\*
> The page replays recorded runs of the real engine (every scenario, seeds 1 to 3, with and without injected hallucinations). To execute the agents live, run it locally in 10 seconds (below).
> Everything runs on a \*\*simulated world\*\* with injected incidents so results are reproducible and scorable. Real signal providers plug into one interface (see \[Going to production](#going-to-production)).

!\[The traveller's road: nine touchpoints with live stats, verified incidents and a cascade origin](docs/screenshot-road.png)

## The demo UI

The traveller travels a winding road through nine stops. Each stop card shows live readings as bars against the written standard (the tick marks the threshold), a status pill, and tags once the agents verify, re-measure and group incidents (`verified`, `sustained`, `cascade`, `origin`).

|Control|What it does|
|-|-|
|Scenario, Seed|Choose the planted incident pattern and the random seed|
|Inject fabricated findings|Simulates model hallucinations so you can watch the verifier reject them|
|Run, Pause, Step|Play the inspection, freeze it, or advance one agent event at a time|
|Speed|0.5× to 4× playback|
|Click a stop|Shows its readings, governing standard, verified incidents and playbook|
|Run evals|Scores 24 runs against ground truth|

## Enable the hosted demo (one time)

The `docs/` folder is a static copy of the demo. In your GitHub repo go to **Settings → Pages → Build and deployment → Deploy from a branch → `main` / `/docs` → Save**. After about a minute the page is live at the URL above. Regenerate it after any engine change with `python -m journeyguard export-demo`, then commit `docs/`.

## Run it

```bash
git clone <this repo> \&\& cd journeyguard-agents
python -m journeyguard serve            # http://127.0.0.1:8000, zero dependencies
python -m journeyguard run --scenario arrival\_cascade --chaos
python -m journeyguard eval
python -m journeyguard export-demo      # rebuild docs/ for GitHub Pages
python -m unittest discover -s tests -v
```

## Architecture

!\[JourneyGuard solution architecture](docs/architecture.svg)

**Reasoning loop.** Plan → inspect → verify → critique → (re-measure or fill coverage gaps) → verify again → synthesize. The loop is bounded (`max\_rounds`) and ends as soon as the critic has nothing left to ask for.

|Agent|Pattern|What it does|Model tier|
|-|-|-|-|
|Planner|planning|Turns the journey and tool catalogue into a check plan; output is schema-validated, invalid steps are dropped, an empty plan falls back to a default sweep|strong|
|Inspector|executor / tool orchestration|Calls typed tools, writes every reading to the evidence ledger, retrieves the governing standard, raises findings|none (deterministic)|
|Verifier|verifier|Re-derives each finding from the ledger and the standards corpus: evidence exists, belongs to this touchpoint and metric, value matches, threshold matches, severity follows|none (deterministic)|
|Critic|critic|Requests a second reading to separate sustained incidents from blips, flags coverage gaps, groups adjacent incidents into a cascade and names the probable origin|strong|
|Synthesizer|summariser|Writes the duty-manager summary from verified facts only, attaches the playbook for each incident|strong|

**Design rule: models plan, critique and narrate; code measures and verifies.** A language model never decides whether a number is true.

## Techniques worth reading in the code

* **Retrieval (`knowledge.py`).** Hybrid RAG over the service-standards corpus: BM25 ranks candidate chunks, then structured metadata (touchpoint, metric) selects the governing standard, with specific standards beating cross-cutting ones. No embeddings needed at this corpus size; the retriever interface is where a vector index drops in.
* **Grounding by construction (`signals.py`, `agents.py`).** Every finding must cite evidence ids from an append-only ledger. A finding that cites missing evidence, evidence from another touchpoint, a mismatched value, a wrong threshold or a wrong severity is rejected and shown struck through in the trace.
* **Schema-validated structured output (`agents.validate\_plan`, `Critic.review`).** Model JSON is filtered against the real touchpoint, metric and tool catalogues before it can drive any action.
* **Tiered model routing and cost metering (`llm.py`).** Reasoning roles use the strong tier; the meter tracks calls, tokens and cost per role. Cost figures use illustrative prices; set your own in `PRICES`.
* **Graceful degradation.** If the model call fails or returns malformed JSON, `ClaudeLLM` falls back to the deterministic backend rather than failing the inspection.
* **Streaming trace.** The orchestrator emits typed events (`probe`, `finding`, `verified`, `rejected`, `critique`, `report`) consumed by the UI over SSE.

## Evaluation beyond accuracy

`python -m journeyguard eval` runs every scenario, with and without injected hallucinations, across several seeds, and scores against the scenario's ground-truth incident set.

|Metric|Result (mock backend, 24 runs)|
|-|-|
|Task success (exact incident set recovered)|1.0|
|Precision / recall|1.0 / 1.0|
|Fabricated findings injected / leaked past the verifier|24 / 0|
|Avg tokens per inspection / illustrative cost|\~1.6k / \~$0.011|

Read these honestly: the scenarios are simulated and fairly clean, so perfect task success shows the pipeline and verifier work, not that real-world accuracy is perfect. The useful parts are the harness and its metrics (task success, grounding, hallucination catch rate, cost, latency), which carry over unchanged when real signals and a real model are plugged in. Run it with `--llm claude` to measure model-driven planning and critique.

## Going to production

The code boundary for real data is `SimulatedWorld.read(tp, metric, tick)`. Replace it with providers for queue sensing (cameras, Wi-Fi or BLE counting), synthetic monitoring, airline and airport ops feeds (e.g. A-CDM, flight status APIs) and review ingestion. A target deployment, as a design rather than something implemented here:

```mermaid
flowchart LR
  subgraph Edge
    A\[Airport and hotel sensors] --> B\[Event stream]
    M\[Synthetic monitors] --> B
    O\[Ops feeds, reviews] --> B
  end
  B --> N\[Normaliser + signal store]
  N --> W\[Inspection workers<br/>autoscaled, one per journey cohort]
  W <--> LLM\[Model gateway: routing, caching, rate limits]
  W <--> VS\[(Standards index + playbooks)]
  W --> E\[(Evidence ledger, immutable)]
  W --> AL\[Alerting, ticketing, comms]
  E --> OBS\[Tracing, eval replay, cost dashboards]
```

Availability comes from stateless workers behind a queue across multiple zones, an immutable ledger for audit and replay, and a model gateway with provider failover. Every run is replayable from its ledger, which makes regression evals on real incidents possible.

## Troubleshooting

* **Page is blank or 404 on GitHub Pages:** the repo must be public on a free plan, and Settings → Pages must point to `main` / `/docs`. Allow a minute after saving.
* **Opening `docs/index.html` by double-click:** works (replay mode). Use `python -m journeyguard serve` for the live version.
* **`python` not found:** use `python3` (macOS/Linux) or `py` (Windows). Python 3.10 or newer is required.
* **Port already in use:** `python -m journeyguard serve --port 9000`.
* **"No service standards found":** the `knowledge/` folder is missing; set `JG\_KB\_DIR` to its path.

## Layout

```
journeyguard/
  models.py       journey, touchpoints, evidence, findings
  signals.py      simulated live signals, tools, evidence ledger
  knowledge.py    standards parser and BM25 retrieval
  llm.py          mock and Claude backends, tier routing, cost meter
  agents.py       planner, inspector, verifier, critic, synthesizer, orchestrator
  evals.py        evaluation harness
  server.py       zero-dependency SSE demo server
  api\_fastapi.py  optional typed REST/OpenAPI surface (uvicorn journeyguard.api\_fastapi:app)
  export\_demo.py  records engine runs into the static demo
  static/         single-page demo UI (works live over SSE or as a replay)
docs/             GitHub Pages demo (index.html + demo-data.js) and architecture notes
knowledge/        service standards and playbooks
tests/            unit, scenario, verifier and server tests
```

## Limitations and roadmap

* Signals are simulated; the interface for real ones is defined but not implemented.
* The Claude backend is implemented behind the same interface but is exercised by running with `--llm claude` and an API key, not by CI.
* Roadmap: multi-journey fan-out, per-airport standards with versioned retrieval, human-in-the-loop approval for playbook actions, replay-based regression evals, embedding retrieval for large standards corpora.

MIT licensed.

