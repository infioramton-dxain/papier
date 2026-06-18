import csv
from pathlib import Path


def load_symbols(path: str | Path) -> list[str]:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"symbols file not found: {path}")
    out: list[str] = []
    with path.open() as f:
        reader = csv.reader(f)
        rows = list(reader)
    if not rows:
        return []
    has_header = any(c.strip().lower() == "symbol" for c in rows[0])
    start = 1 if has_header else 0
    seen: set[str] = set()
    for row in rows[start:]:
        if not row:
            continue
        sym = row[0].strip().upper()
        if not sym or sym in seen:
            continue
        seen.add(sym)
        out.append(sym)
    return out
