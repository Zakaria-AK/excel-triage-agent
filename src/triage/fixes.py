"""Fixed menu of repairs. The model picks operations; it never writes code."""
from datetime import datetime

import pandas as pd

from .validate import check_frame

MAX_QUARANTINE = 0.2  # dropping more than this is not a fix
OPERATIONS = ("shift_header", "rename_column", "parse_date", "cast_type", "quarantine_rows")


def read_raw(file):
    return pd.read_excel(file, header=None, dtype=object)


def with_header(raw, row=0):
    df = raw.iloc[row + 1:].reset_index(drop=True)
    df.columns = [str(c) for c in raw.iloc[row]]
    return df


def apply_fixes(file, operations, contract):
    """Apply operations to an in-memory copy. Returns (fixed, quarantined)."""
    raw = read_raw(file)
    header = next((o["header_row"] for o in operations if o["op"] == "shift_header"), 0)
    df = with_header(raw, header)
    bad = df.iloc[0:0]
    columns = contract["columns"]
    for o in operations:
        op, col = o["op"], o.get("column")
        if op == "shift_header":
            continue
        if op == "rename_column":
            if col not in df.columns or o.get("new_name") not in columns:
                raise ValueError(f"cannot rename {col!r} to {o.get('new_name')!r}")
            df = df.rename(columns={col: o["new_name"]})
        elif op in ("parse_date", "cast_type"):
            if col not in df.columns or col not in columns:
                raise ValueError(f"unknown column {col!r}")
            if op == "parse_date":
                formats = [columns[col]["format"], o.get("date_format")]
                df[col] = df[col].map(lambda v: _date(v, formats, columns[col]["format"]))
            else:
                number = pd.to_numeric(df[col].astype(str).str.extract(
                    r"^\s*(-?\d+(?:\.\d+)?)(?:\s+[A-Za-z]+)?\s*$")[0], errors="coerce")
                df[col] = number.astype(object).where(number.notna(), df[col])
        elif op == "quarantine_rows":
            rows = {i["index"] for i in check_frame(df, contract)
                    if i["index"] is not None and "uniqueness" not in i["check"]}
            # exact copies only: two different rows sharing an id need a human
            rows |= set(df.index[df.duplicated()])
            if len(rows) > MAX_QUARANTINE * len(df):
                raise ValueError(f"would quarantine {len(rows)} of {len(df)} rows")
            bad = df.loc[sorted(rows)]
            df = df.drop(index=sorted(rows))
        else:
            raise ValueError(f"unknown operation {op!r}")
    return df, bad


def _date(value, formats, target):
    for fmt in filter(None, formats):
        try:
            return datetime.strptime(str(value), fmt).strftime(target)
        except ValueError:
            pass
    return value
