"""Triage one file: python scripts/run.py data/inbox/project_x_000.xlsx"""
import sys
from pathlib import Path

from dotenv import load_dotenv
from langgraph.types import Command

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from triage.graph import build_graph  # noqa: E402
from triage.llm import make_model  # noqa: E402


def main(file):
    load_dotenv(ROOT / ".env")
    graph = build_graph(make_model())
    config = {"configurable": {"thread_id": file}}
    state = graph.invoke({
        "file": file, "contract_path": str(ROOT / "contracts/project_x.yaml"),
        "last_good": str(ROOT / "data/clean/project_x_clean_0.xlsx"),
        "out_dir": str(ROOT / "outbox")}, config)
    if "__interrupt__" in state:
        print(state["__interrupt__"][0].value)
        ok = input("Apply this fix? [y/N] ").strip().lower() == "y"
        state = graph.invoke(Command(resume="approve" if ok else "reject"), config)
    if not state["issues"]:
        print("File is valid.")
        return
    print(f"Report: {state['report']}  |  cost: ${state['cost_usd']:.5f}")


if __name__ == "__main__":
    main(sys.argv[1])
