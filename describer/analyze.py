"""Lean dataset analysis: per-column type, basic stats and sample values.

Only what is needed to build metadata (description, keywords, structure,
passport). No machine-learning analysis (no target detection, correlations,
class balance, leaders/outliers) — that is out of scope for metadata.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

# Column names that look like identifiers.
_ID_RE = re.compile(r"(^|[_\W])(id|uuid|guid|код|номер|number)([_\W]|$)", re.IGNORECASE)


@dataclass
class Column:
    name: str
    dtype: str
    role: str  # numeric | datetime | boolean | id | categorical | text
    missing: int
    missing_pct: float
    unique: int
    top_values: list[tuple[Any, int]] = field(default_factory=list)
    min: float | None = None
    max: float | None = None
    mean: float | None = None


@dataclass
class Dataset:
    filename: str
    data_format: str  # CSV | JSON | XLSX | XML
    rows: int
    cols: int
    sha256: str
    duplicates: int
    duplicate_pct: float
    columns: list[Column] = field(default_factory=list)


def _infer_role(name: str, s: pd.Series) -> str:
    non_null = s.dropna()
    nunique = int(non_null.nunique()) if len(non_null) else 0
    if _ID_RE.search(name) and nunique == len(non_null) and len(non_null) > 0:
        return "id"
    if pd.api.types.is_bool_dtype(s) or (nunique == 2 and nunique < len(non_null)):
        return "boolean"
    if pd.api.types.is_numeric_dtype(s):
        # A numeric column that is a unique sequence is more like an id.
        if _ID_RE.search(name) and nunique == len(non_null):
            return "id"
        return "numeric"
    if pd.api.types.is_datetime64_any_dtype(s):
        return "datetime"
    # Heuristic: try parsing as datetime.
    if non_null.dtype == object:
        sample = non_null.astype(str).head(20)
        parsed = pd.to_datetime(sample, errors="coerce", format="mixed")
        if parsed.notna().mean() > 0.8 and len(sample) > 0:
            return "datetime"
    # Distinguish categorical from free text by cardinality / length.
    if len(non_null):
        ratio = nunique / len(non_null)
        avg_len = non_null.astype(str).str.len().mean()
        if ratio < 0.5 or (avg_len is not None and avg_len <= 40):
            return "categorical"
    return "text"


def _column(name: str, s: pd.Series) -> Column:
    n = len(s)
    missing = int(s.isna().sum())
    try:
        nunique = int(s.nunique(dropna=True))
    except TypeError:
        # Unhashable cells (lists/dicts from nested JSON/XML) → stringify.
        s = s.apply(lambda v: str(v) if isinstance(v, (list, dict)) else v)
        nunique = int(s.nunique(dropna=True))
    role = _infer_role(name, s)

    col = Column(
        name=name,
        dtype=str(s.dtype),
        role=role,
        missing=missing,
        missing_pct=round(missing / n, 4) if n else 0.0,
        unique=nunique,
    )

    non_null = s.dropna()
    if role == "numeric" and len(non_null):
        num = pd.to_numeric(non_null, errors="coerce").dropna()
        if len(num):
            col.min = float(num.min())
            col.max = float(num.max())
            col.mean = round(float(num.mean()), 4)
    if role in ("categorical", "boolean", "text", "id"):
        try:
            top = non_null.astype(str).value_counts().head(8)
            col.top_values = [(idx, int(cnt)) for idx, cnt in top.items()]
        except Exception:
            col.top_values = []
    return col


def analyze(raw: bytes, filename: str, df: pd.DataFrame) -> Dataset:
    """Build the lean Dataset descriptor from a DataFrame."""
    ext = filename.rsplit(".", 1)[-1].upper() if "." in filename else "CSV"
    try:
        dup = int(df.duplicated().sum())
    except TypeError:
        dup = int(df.astype(str).duplicated().sum())
    cols = [_column(str(name), df[name]) for name in df.columns]
    return Dataset(
        filename=filename,
        data_format=ext,
        rows=int(len(df)),
        cols=int(len(df.columns)),
        sha256=hashlib.sha256(raw).hexdigest(),
        duplicates=dup,
        duplicate_pct=round(dup / len(df), 4) if len(df) else 0.0,
        columns=cols,
    )
