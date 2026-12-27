"""Score the agent. Spends API credit: 3 files by default, --all for every file."""
import argparse
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from triage.fixes import apply_fixes  # noqa: E402
from triage.graph import build_graph  # noqa: E402
from triage.llm import make_model  # noqa: E402
from triage.score import score  # noqa: E402
from triage.validate import load_contract  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--max-usd", type=float, default=0.10, help="stop once spent")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    labels = json.loads((ROOT / "evals/labels.json").read_text(encoding="utf-8"))
    originals = json.loads((ROOT / "evals/originals.json").read_text(encoding="utf-8"))
    contract = load_contract(ROOT / "contracts/project_x.yaml")
    names = list(labels) if args.all else list(labels)[::5][:3]  # one per corruption type
    graph, rows, spent = build_graph(make_model()), [], 0.0
    for name in names:
        if spent >= args.max_usd:
            print("Budget reached, stopping.")
            break
        # stops at the approval step, so nothing is applied
        s = graph.invoke({
            "file": str(ROOT / "data/inbox" / name),
            "contract_path": str(ROOT / "contracts/project_x.yaml"),
            "last_good": str(ROOT / "data/clean/project_x_clean_0.xlsx"),
            "out_dir": str(ROOT / "outbox")}, {"configurable": {"thread_id": name}})
        operations = (s.get("diagnosis") or {}).get("operations", [])
        ops = [o["op"] for o in operations]
        values_ok, dropped = False, None
        if s["fixed_ok"]:
            fixed, _ = apply_fixes(ROOT / "data/inbox" / name, operations, contract)
            values_ok, dropped = score(fixed, originals[name])
        spent += s["cost_usd"]
        rows.append({"file": name, "severity_ok": s["severity"] == labels[name]["severity"],
                     "expected_op": labels[name]["fix"] in ops, "fixed": s["fixed_ok"],
                     "values_ok": values_ok, "rows_dropped": dropped,
                     "attempts": s["attempts"]})
        print(rows[-1])
        rows[-1]["operations"] = operations  # saved, so rescoring is free
    for key in ("severity_ok", "expected_op", "fixed", "values_ok"):
        print(f"{key}: {sum(r[key] for r in rows)}/{len(rows)}")
    print(f"total cost: ${spent:.4f}")
    (ROOT / "evals/results.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
