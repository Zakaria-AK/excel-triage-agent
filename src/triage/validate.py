"""Deterministic checks of an extraction against its data contract (no LLM)."""
from pathlib import Path

import pandas as pd
import pandera.pandas as pa
import yaml


def load_contract(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _column(spec):
    checks = []
    kind = spec["type"]
    if kind == "date":
        fmt = spec["format"]
        checks.append(pa.Check(
            lambda s: pd.to_datetime(s.astype(str), format=fmt, errors="coerce").notna(),
            error=f"date not in {fmt}"))
    if kind in ("int", "float"):
        def numeric(s, kind=kind, low=spec.get("min")):
            n = pd.to_numeric(s, errors="coerce")
            ok = n.notna()
            if kind == "int":
                ok &= n.fillna(0) % 1 == 0
            if low is not None:
                ok &= n.fillna(low) >= low
            return ok
        checks.append(pa.Check(numeric, error=f"not a valid {kind}"))
    if "allowed" in spec:
        checks.append(pa.Check.isin(spec["allowed"]))
    return pa.Column(checks=checks, unique=spec.get("unique", False), nullable=False)


def check_frame(df, contract):
    """Return a list of issues. An empty list means the data can be loaded."""
    schema = pa.DataFrameSchema(
        {name: _column(spec) for name, spec in contract["columns"].items()},
        strict=True)
    try:
        schema.validate(df, lazy=True)
    except pa.errors.SchemaErrors as e:
        cases = e.failure_cases[["column", "check", "failure_case", "index"]]
        return [{
            "column": None if pd.isna(c["column"]) else str(c["column"]),
            "check": str(c["check"]),
            "failure_case": str(c["failure_case"]),
            "index": None if pd.isna(c["index"]) else int(c["index"]),
        } for c in cases.to_dict("records")]
    return []


def validate(file, contract):
    return check_frame(pd.read_excel(file, dtype=object), contract)
