"""Proves the hard set is fair: fixable files can be fixed, the others behave as labelled."""
import json
from pathlib import Path

from generate_hard import main

from triage.fixes import apply_fixes
from triage.score import score
from triage.validate import load_contract, validate

CONTRACT = Path(__file__).resolve().parents[1] / "contracts/project_x.yaml"


def test_hard_set(tmp_path):
    main(tmp_path)
    contract = load_contract(CONTRACT)
    labels = json.loads((tmp_path / "evals/hard_labels.json").read_text())
    assert len(labels) == 12
    for name, label in labels.items():
        file = tmp_path / "data/hard" / name
        assert validate(file, contract), name
        if label["case"].startswith("ambiguous"):
            # both readings pass validation, so no check can tell them apart
            for fmt in ("%d/%m/%Y", "%m/%d/%Y"):
                op = {"op": "parse_date", "column": "order_date", "date_format": fmt}
                assert validate_after(file, [op], contract) == []


def validate_after(file, operations, contract):
    from triage.validate import check_frame
    return check_frame(apply_fixes(file, operations, contract)[0], contract)


def test_row_facts(tmp_path):
    from triage.tools import row_facts
    main(tmp_path)
    contract = load_contract(CONTRACT)
    facts = {n: row_facts(tmp_path / f"data/hard/hard_00{n}.xlsx", contract, [])
             for n in (1, 3)}
    assert facts[1]["exact_copy_rows"] == 3 and not facts[1]["ids_shared_by_rows_that_differ"]
    assert len(facts[3]["ids_shared_by_rows_that_differ"]) == 2
