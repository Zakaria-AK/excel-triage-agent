"""Read-only investigation tools, plus the schema the model uses to answer."""
import json
from typing import Literal

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from .fixes import read_raw


class Operation(BaseModel):
    """One repair step.
    shift_header: use header_row as the header.
    rename_column: rename column to new_name.
    parse_date: convert column from date_format (required) to the contract format.
    cast_type: strip a trailing unit word from a number ("3 units" -> 3).
    quarantine_rows: set aside rows that still fail checks, and remove extra
    copies of exact duplicate rows."""

    op: Literal["shift_header", "rename_column", "parse_date", "cast_type", "quarantine_rows"]
    column: str | None = Field(None, description="column to rename, parse or cast")
    new_name: str | None = Field(None, description="rename_column only")
    date_format: str | None = Field(None, description="parse_date only: the wrong strptime format found")
    header_row: int | None = Field(None, description="shift_header only: 0-based row holding the header")


class submit_diagnosis(BaseModel):
    """Submit the final diagnosis. Call this once you understand the problem."""
    issue: str = Field(description="what is wrong, one or two sentences")
    cause: str = Field(description="most likely reason it happened")
    severity: Literal["info", "warning", "critical"]
    operations: list[Operation] = Field(description="ordered fix operations")
    needs_human: bool = Field(False, description=(
        "true when the data cannot settle which fix is right, or no operation can "
        "repair it. Do not guess: a plausible wrong value is worse than no load."))


def row_facts(file, contract, issues):
    """Facts that code can settle, so the model does not have to page for them."""
    raw = read_raw(file).dropna(how="all")
    keys = [i for i, spec in enumerate(contract["columns"].values()) if spec.get("unique")]
    conflicting = []
    if keys:
        distinct = raw.drop_duplicates()
        repeated = distinct[distinct[keys[0]].notna() & distinct[keys[0]].duplicated()]
        conflicting = sorted({str(v)[:60] for v in repeated[keys[0]]})
    failing = sorted({i["index"] for i in issues if i["index"] is not None})[:6]
    data = read_raw(file)
    return {
        "exact_copy_rows": int(raw.duplicated().sum()),
        "ids_shared_by_rows_that_differ": conflicting[:10],
        # assumes the header is on the first row, as these row-level issues do
        "failing_rows_sample": [[str(v)[:60] for v in data.iloc[n + 1]] for n in failing],
    }


def build_tools(file, contract, last_good=None):
    def rows(path, start, count):
        frame = read_raw(path).iloc[start:start + min(count, 8)]
        return json.dumps([[str(v)[:60] for v in r] for r in frame.values.tolist()])

    @tool
    def sample_rows(start: int = 0, count: int = 6) -> str:
        """Raw rows of the broken file, header included. Max 8 rows per call."""
        return rows(file, max(start, 0), count)

    @tool
    def last_good_file() -> str:
        """First raw rows of the last extraction that loaded correctly."""
        return rows(last_good, 0, 4) if last_good else "none available"

    return [sample_rows, last_good_file]
