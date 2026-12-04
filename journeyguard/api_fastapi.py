"""Optional typed REST/OpenAPI surface. Run: uvicorn journeyguard.api_fastapi:app"""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from . import __version__
from .agents import Orchestrator
from .evals import run_suite
from .signals import SCENARIOS

app = FastAPI(title="JourneyGuard API", version=__version__)


class InspectRequest(BaseModel):
    scenario: str = "normal"
    seed: int = 7
    chaos: bool = False
    llm: str = "mock"


@app.get("/scenarios")
def scenarios():
    return {k: v["desc"] for k, v in SCENARIOS.items()}


@app.post("/inspect")
def inspect(req: InspectRequest):
    if req.scenario not in SCENARIOS:
        raise HTTPException(400, f"unknown scenario {req.scenario}")
    return Orchestrator(req.scenario, req.seed, req.chaos, req.llm).run()


@app.get("/evals")
def evals():
    return run_suite()
