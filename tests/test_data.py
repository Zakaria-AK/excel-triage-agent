from pathlib import Path

from generate_data import main
from triage.validate import load_contract, validate

CONTRACT = Path(__file__).resolve().parents[1] / "contracts/project_x.yaml"


def test_clean_pass_and_broken_fail(tmp_path):
    main(tmp_path)
    contract = load_contract(CONTRACT)
    clean = list((tmp_path / "data/clean").glob("*.xlsx"))
    broken = list((tmp_path / "data/inbox").glob("*.xlsx"))
    assert len(clean) == 3 and len(broken) == 25
    assert all(validate(f, contract) == [] for f in clean)
    assert all(validate(f, contract) for f in broken)
