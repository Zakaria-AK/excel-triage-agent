"""Compare a repaired file with the data as it was before it got broken."""
import pandas as pd


def score(fixed, original):
    """Return (every kept value is right, number of original rows lost)."""
    truth = {row["order_id"]: row for row in original}
    ids = list(fixed["order_id"])
    ok = len(ids) == len(set(ids)) and all(
        r["order_id"] in truth and _same(r, truth[r["order_id"]])
        for r in fixed.to_dict("records"))
    return ok, len(set(truth) - set(ids))


def _same(row, truth):
    for column, expected in truth.items():
        value = row[column]
        if isinstance(expected, (int, float)):
            value = pd.to_numeric(value, errors="coerce")
            if pd.isna(value) or abs(value - expected) > 1e-9:
                return False
        elif str(value) != expected:
            return False
    return True
