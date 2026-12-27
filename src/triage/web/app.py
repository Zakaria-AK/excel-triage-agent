"""The app: one FastAPI service serving the page and running the agent."""
import json
import os
import re
import uuid
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from langgraph.types import Command
from pydantic import BaseModel

from ..fixes import apply_fixes
from ..graph import build_graph
from ..llm import make_model
from ..validate import load_contract

ROOT = Path(__file__).resolve().parents[3]
STATIC = Path(__file__).parent / "static"
MAX_BYTES = 2_000_000


class Decision(BaseModel):
    approve: bool


def local_page(x_triage: str = Header(None)):
    """Other websites cannot set this header, so they cannot spend your credit."""
    if x_triage != "1":
        raise HTTPException(403, "missing X-Triage header")


def create_app(model=None, out_dir=ROOT / "outbox"):
    load_dotenv(ROOT / ".env")
    app = FastAPI(title="Excel triage agent")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    contract_path = ROOT / "contracts/project_x.yaml"
    runs, spend = {}, {"usd": 0.0}
    graph = None

    def get_graph():
        nonlocal graph
        if graph is None:
            graph = build_graph(model or make_model())
        return graph

    def view(run_id):
        """What the page needs to know about a run."""
        run = runs[run_id]
        state = get_graph().get_state(run["config"]).values
        data = {k: state.get(k) for k in (
            "severity", "diagnosis", "quarantined", "error", "attempts",
            "fixed_ok", "needs_human", "decision", "cost_usd")}
        data["id"] = run_id
        data["issues"] = len(state.get("issues") or [])
        data["waiting"] = run["waiting"]
        if run["waiting"]:
            fixed, _ = apply_fixes(state["file"], state["diagnosis"]["operations"],
                                   load_contract(contract_path))
            data["preview"] = {"columns": list(fixed.columns),
                               "rows": fixed.head(5).astype(str).values.tolist()}
        data["files"] = sorted(p.name for p in run["folder"].iterdir() if p.name != run["input"])
        return data

    def stream(run_id, payload):
        """One JSON line per finished graph step, then the final view."""
        run = runs[run_id]
        try:
            for update in get_graph().stream(payload, run["config"], stream_mode="updates"):
                for node, change in update.items():
                    if node == "__interrupt__":
                        run["waiting"] = True
                        continue
                    change = change or {}
                    step = {"step": node, "attempt": change.get("attempts"),
                            "error": change.get("error"),
                            "issues": len(change["issues"]) if "issues" in change else None}
                    yield json.dumps(step) + "\n"
            yield json.dumps({"result": view(run_id)}, default=str) + "\n"
        except (Exception, SystemExit) as e:  # show it on the page, not a dead spinner
            yield json.dumps({"failure": f"{type(e).__name__}: {str(e)[:300]}"}) + "\n"
        finally:
            state = get_graph().get_state(run["config"]).values if graph else {}
            spend["usd"] += state.get("cost_usd", 0) - run["counted"]
            run["counted"] = state.get("cost_usd", 0)

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @app.post("/api/runs", dependencies=[Depends(local_page)])
    def start(file: UploadFile):
        limit = float(os.environ.get("MAX_SESSION_USD") or 0.25)
        if spend["usd"] >= limit:
            raise HTTPException(429, f"session budget of ${limit} reached; restart to reset")
        content = file.file.read(MAX_BYTES + 1)
        if not (file.filename or "").lower().endswith(".xlsx") or len(content) > MAX_BYTES:
            raise HTTPException(400, "send an .xlsx file under 2 MB")
        try:
            get_graph()
        except (Exception, SystemExit) as e:
            raise HTTPException(500, str(e)[:300]) from None
        run_id = uuid.uuid4().hex[:12]
        folder = Path(out_dir) / run_id
        folder.mkdir(parents=True)
        stem = re.sub(r"[^A-Za-z0-9_-]", "_", Path(file.filename).stem)[:60] or "upload"
        path = folder / f"{stem}.xlsx"
        path.write_bytes(content)
        runs[run_id] = {"config": {"configurable": {"thread_id": run_id}}, "folder": folder,
                        "input": path.name, "waiting": False, "counted": 0.0}
        last_good = ROOT / "data/clean/project_x_clean_0.xlsx"
        payload = {"file": str(path), "contract_path": str(contract_path), "out_dir": str(folder),
                   "last_good": str(last_good) if last_good.exists() else ""}
        return StreamingResponse(stream(run_id, payload), media_type="application/x-ndjson")

    @app.post("/api/runs/{run_id}/decision", dependencies=[Depends(local_page)])
    def decide(run_id: str, decision: Decision):
        run = runs.get(run_id)
        if not run or not run["waiting"]:
            raise HTTPException(409, "nothing is waiting for approval")
        run["waiting"] = False  # one decision only
        answer = Command(resume="approve" if decision.approve else "reject")
        return StreamingResponse(stream(run_id, answer), media_type="application/x-ndjson")

    @app.get("/api/runs/{run_id}/files/{name}")
    def download(run_id: str, name: str):
        run = runs.get(run_id)
        if not run or name not in {p.name for p in run["folder"].iterdir()}:
            raise HTTPException(404, "no such file")
        return FileResponse(run["folder"] / name, filename=name)

    return app
