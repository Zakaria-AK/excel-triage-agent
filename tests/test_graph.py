"""Offline tests with a scripted model: no API calls, no cost."""
import json
from pathlib import Path

from generate_data import main as generate
from langchain_core.messages import AIMessage
from langgraph.types import Command

from triage.fixes import apply_fixes
from triage.graph import build_graph, severity_floor
from triage.validate import check_frame, load_contract, validate

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = str(ROOT / "contracts/project_x.yaml")


class FakeModel:
    def __init__(self, operations):
        self.operations = list(operations)

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        args = {"issue": "i", "cause": "c", "severity": "info",
                "operations": self.operations.pop(0)}
        return AIMessage("", tool_calls=[{"name": "submit_diagnosis", "args": args, "id": "1"}])


def start(tmp_path, file, operations):
    graph = build_graph(FakeModel(operations))
    config = {"configurable": {"thread_id": "t"}}
    state = graph.invoke({"file": str(file), "contract_path": CONTRACT,
                          "out_dir": str(tmp_path / "out")}, config)
    return graph, config, state


def test_retry_then_approve(tmp_path):
    generate(tmp_path)
    duplicated = tmp_path / "data/inbox/project_x_020.xlsx"
    graph, config, state = start(tmp_path, duplicated, [[], [{"op": "quarantine_rows"}]])
    assert state["attempts"] == 2 and state["severity"] == "critical"
    state = graph.invoke(Command(resume="approve"), config)
    assert (tmp_path / "out/project_x_020_fixed.xlsx").exists()
    assert Path(state["report"]).exists()


def test_escalates_after_three_failures(tmp_path):
    generate(tmp_path)
    _, _, state = start(tmp_path, tmp_path / "data/inbox/project_x_000.xlsx", [[]] * 3)
    assert state["attempts"] == 3 and not state["fixed_ok"]
    assert "ESCALATED" in Path(state["report"]).read_text()


def test_quarantine_limit_and_duplicates(tmp_path):
    generate(tmp_path)
    contract = load_contract(CONTRACT)
    for i in range(20, 25):
        fixed, bad = apply_fixes(tmp_path / f"data/inbox/project_x_{i:03d}.xlsx",
                                 [{"op": "quarantine_rows"}], contract)
        assert len(fixed) == 50 and len(bad) >= 1
        assert check_frame(fixed, contract) == []


def test_severity_floor_matches_labels(tmp_path):
    generate(tmp_path)
    contract = load_contract(CONTRACT)
    labels = json.loads((tmp_path / "evals/labels.json").read_text())
    for name, label in labels.items():
        issues = validate(tmp_path / "data/inbox" / name, contract)
        assert severity_floor(issues) == label["severity"], name


def test_needs_human_stops_without_retry(tmp_path):
    generate(tmp_path)

    class Unsure(FakeModel):
        def invoke(self, messages):
            reply = super().invoke(messages)
            reply.tool_calls[0]["args"]["needs_human"] = True
            return reply

    graph = build_graph(Unsure([[]]))
    state = graph.invoke({"file": str(tmp_path / "data/inbox/project_x_000.xlsx"),
                          "contract_path": CONTRACT, "out_dir": str(tmp_path / "out")},
                         {"configurable": {"thread_id": "h"}})
    assert state["attempts"] == 1 and not state["fixed_ok"]
    assert "needs a human" in Path(state["report"]).read_text()
