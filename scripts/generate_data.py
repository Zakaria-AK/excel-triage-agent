"""Create synthetic clean extractions, broken copies and their labels."""
import copy
import json
import random
from datetime import date, timedelta
from pathlib import Path

from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[1]
HEADER = ["order_id", "order_date", "region", "product", "quantity", "unit_price"]


def clean_rows(rng, n=50):
    day = date(2026, 1, 1) + timedelta(days=rng.randrange(300))
    return [[f"ORD-{day:%Y%m%d}-{i:04d}", day.isoformat(),
             rng.choice(["North", "South", "East", "West"]),
             rng.choice(["Keyboard", "Mouse", "Monitor", "Webcam"]),
             rng.randint(1, 10), round(rng.uniform(5, 300), 2)] for i in range(n)]


def renamed_column(rng, header, rows):
    old, new = rng.choice([("quantity", "qty"), ("unit_price", "price"),
                           ("order_date", "date"), ("region", "Region "),
                           ("order_id", "OrderID")])
    header[header.index(old)] = new
    return [header] + rows


def shifted_header(rng, header, rows):
    title = [["Sales export"] + [None] * 5] + [[None] * 6 for _ in range(rng.randint(0, 2))]
    return title + [header] + rows


def mixed_dates(rng, header, rows):
    for r in rng.sample(rows, rng.randint(3, 10)):
        r[1] = date.fromisoformat(r[1]).strftime("%d/%m/%Y")
    return [header] + rows


def text_in_numeric(rng, header, rows):
    for r in rng.sample(rows, rng.randint(2, 6)):
        col = rng.choice([4, 5])
        r[col] = rng.choice(["N/A", "-", f"{r[col]} units"])
    return [header] + rows


def duplicate_rows(rng, header, rows):
    rows += [list(r) for r in rng.sample(rows, rng.randint(1, 5))]
    return [header] + rows


CORRUPTIONS = {  # function: (expected severity, expected fix)
    renamed_column: ("critical", "rename_column"),
    shifted_header: ("critical", "shift_header"),
    mixed_dates: ("warning", "parse_date"),
    text_in_numeric: ("warning", "quarantine_rows"),
    duplicate_rows: ("critical", "quarantine_rows"),
}


def write(path, table):
    wb = Workbook()
    for row in table:
        wb.active.append(row)
    wb.save(path)


def main(out=ROOT, seed=42):
    rng = random.Random(seed)
    out = Path(out)
    for folder in ("data/inbox", "data/clean", "evals"):
        (out / folder).mkdir(parents=True, exist_ok=True)
    for i in range(3):
        write(out / f"data/clean/project_x_clean_{i}.xlsx", [HEADER] + clean_rows(rng))
    labels, originals = {}, {}
    for corrupt, (severity, fix) in CORRUPTIONS.items():
        for i in range(5):
            name = f"project_x_{len(labels):03d}.xlsx"  # name must not leak the answer
            rows = clean_rows(rng)
            originals[name] = [dict(zip(HEADER, r)) for r in copy.deepcopy(rows)]
            write(out / "data/inbox" / name, corrupt(rng, list(HEADER), rows))
            labels[name] = {"corruption": corrupt.__name__, "severity": severity, "fix": fix}
    (out / "evals/originals.json").write_text(json.dumps(originals), encoding="utf-8")
    (out / "evals/labels.json").write_text(json.dumps(labels, indent=2), encoding="utf-8")


if __name__ == "__main__":
    import sys
    main(seed=int(sys.argv[1]) if len(sys.argv) > 1 else 42)
