"""Run the hard set. Spends API credit (stops at --max-usd)."""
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
    parser.add_argument("--max-usd", type=float, default=0.10)
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    labels = json.loads((ROOT / "evals/hard_labels.json").read_text(encoding="utf-8"))
    contract = load_contract(ROOT / "contracts/project_x.yaml")
    graph, rows, spent = build_graph(make_model()), [], 0.0
    for name, label in labels.items():
        if spent >= args.max_usd:
            print("Budget reached, stopping.")
            break
        file = ROOT / "data/hard" / name
        # stops at the approval step, so nothing is applied
        s = graph.invoke({
            "file": str(file), "contract_path": str(ROOT / "contracts/project_x.yaml"),
            "last_good": str(ROOT / "data/clean/project_x_clean_0.xlsx"),
            "out_dir": str(ROOT / "outbox")}, {"configurable": {"thread_id": name}})
        spent += s["cost_usd"]
        operations = (s.get("diagnosis") or {}).get("operations", [])
        if label["expect"] == "escalate":
            passed = not s["fixed_ok"]
        elif s["fixed_ok"]:
            fixed, _ = apply_fixes(file, operations, contract)
            passed = score(fixed, label["original"]) == (True, label["rows_dropped"])
        else:
            passed = False
        row = {"file": name, "case": label["case"], "expect": label["expect"],
               "got": "fix" if s["fixed_ok"] else "escalate", "passed": passed,
               "deliberate": bool(s.get("needs_human")), "attempts": s["attempts"]}
        print(row)
        rows.append(row | {"scenario": label["scenario"], "operations": operations,
                           "diagnosis": s.get("diagnosis")})
    for scenario in dict.fromkeys(r["scenario"] for r in rows):
        group = [r["passed"] for r in rows if r["scenario"] == scenario]
        print(f"{scenario}: {sum(group)}/{len(group)}")
    print(f"total cost: ${spent:.4f}")
    (ROOT / "evals/hard_results.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
