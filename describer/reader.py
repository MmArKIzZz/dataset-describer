"""Read tabular datasets from CSV, JSON, XLSX and XML into a DataFrame.

Reading is tolerant to encoding: Russian open-data portals frequently publish
in cp1251 even though the methodical guide mandates UTF-8, so we try UTF-8
first and fall back to cp1251 / latin-1.
"""

from __future__ import annotations

import io
import json
import xml.etree.ElementTree as ET

import pandas as pd


def decode_text(raw: bytes) -> str:
    """Decode bytes trying UTF-8 (with/without BOM), then cp1251, then latin-1."""
    for enc in ("utf-8-sig", "utf-8", "cp1251"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def _read_csv(raw: bytes) -> pd.DataFrame:
    text = decode_text(raw)
    # Sniff the delimiter: open-data CSVs often use ';'.
    sample = text[:4096]
    sep = ";" if sample.count(";") > sample.count(",") else ","
    return pd.read_csv(io.StringIO(text), sep=sep)


def _read_json(raw: bytes) -> pd.DataFrame:
    text = decode_text(raw)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return pd.read_json(io.StringIO(text), lines=True)
    if isinstance(data, list):
        return pd.json_normalize(data)
    if isinstance(data, dict):
        for v in data.values():
            if isinstance(v, list) and (not v or isinstance(v[0], dict)):
                return pd.json_normalize(v)
        return pd.json_normalize([data])
    raise ValueError("Неподдерживаемая структура JSON")


def _read_xlsx(raw: bytes) -> pd.DataFrame:
    return pd.read_excel(io.BytesIO(raw))


def _read_xml(raw: bytes) -> pd.DataFrame:
    """Read tabular XML where each row is a repeated child element.

    Handles shapes common on Russian open-data portals, e.g.
    ``<catalog><array><item><Field>..</Field>..</item>..</array></catalog>``.
    Picks the shallowest level with a substantial group of identically-tagged
    container elements as the dataset rows.
    """
    text = decode_text(raw)
    if text.lstrip().startswith("<?"):
        text = text.split("?>", 1)[1]
    root = ET.fromstring(text)

    queue: list[tuple[int, ET.Element]] = [(0, root)]
    candidates: list[tuple[int, int, list[ET.Element]]] = []
    while queue:
        depth, node = queue.pop(0)
        tag_counts: dict[str, int] = {}
        for child in node:
            if len(child):
                tag_counts[child.tag] = tag_counts.get(child.tag, 0) + 1
        if tag_counts:
            best_tag = max(tag_counts, key=lambda t: tag_counts[t])
            rows = [c for c in node if c.tag == best_tag and len(c)]
            if len(rows) >= 2:
                candidates.append((depth, len(rows), rows))
        queue.extend((depth + 1, c) for c in node)
    if not candidates:
        raise ValueError("Не удалось определить структуру XML: нет повторяющихся элементов.")
    candidates.sort(key=lambda x: (x[0], -x[1]))
    rows = candidates[0][2]

    records: list[dict] = []
    for row in rows:
        rec: dict = {}
        for k, v in row.attrib.items():
            rec[k] = v
        for child in row:
            if len(child) == 0:
                rec[child.tag] = (child.text or "").strip()
            else:
                for sub in child:
                    rec[f"{child.tag}.{sub.tag}"] = (sub.text or "").strip()
        records.append(rec)
    return pd.DataFrame(records)


_READERS = {
    "csv": _read_csv,
    "json": _read_json,
    "xlsx": _read_xlsx,
    "xls": _read_xlsx,
    "xml": _read_xml,
}

SUPPORTED = sorted(_READERS.keys())


def read_dataset(raw: bytes, filename: str) -> pd.DataFrame:
    """Read a dataset file into a DataFrame, dispatching by extension."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "csv"
    reader = _READERS.get(ext)
    if reader is None:
        raise ValueError(
            f"Формат .{ext} не поддерживается. Доступны: {', '.join(SUPPORTED)}."
        )
    df = reader(raw)
    if df.empty or len(df.columns) == 0:
        raise ValueError("Файл прочитан, но не содержит данных.")
    return df
