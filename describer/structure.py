"""Open-data *structure* file (файл структуры набора ОД).

Per the methodical recommendations (v4.0):
* CSV datasets — a CSV whose first row holds four headers in order:
  ``field name``, ``english description``, ``russian description``, ``format``;
  one row per field (rows = fields + 1).
* JSON datasets — a JSON Schema (draft-04) describing the array of records.
"""

from __future__ import annotations

import csv
import io
import json

from .analyze import Column, Dataset

_ROLE_TO_FORMAT = {
    "numeric": "number", "boolean": "boolean", "datetime": "datetime",
    "id": "string", "categorical": "string", "text": "string",
}
_JSON_TYPE = {
    "numeric": "number", "boolean": "boolean", "datetime": "string",
    "id": "string", "categorical": "string", "text": "string",
}

STRUCTURE_HEADERS = ["field name", "english description", "russian description", "format"]


def _fallback_desc(col: Column) -> tuple[str, str]:
    ru_role = {
        "numeric": "числовой показатель", "boolean": "логический признак",
        "datetime": "дата или время", "id": "идентификатор записи",
        "categorical": "категориальный признак", "text": "текстовое поле",
    }.get(col.role, "поле набора данных")
    en_role = {
        "numeric": "numeric value", "boolean": "boolean flag",
        "datetime": "date or time", "id": "record identifier",
        "categorical": "categorical attribute", "text": "text field",
    }.get(col.role, "dataset field")
    return f"Field '{col.name}' — {en_role}.", f"Поле «{col.name}» — {ru_role}."


def to_structure_csv(
    ds: Dataset, descriptions: dict[str, tuple[str, str]] | None = None
) -> str:
    descriptions = descriptions or {}
    buf = io.StringIO()
    w = csv.writer(buf, quoting=csv.QUOTE_ALL, lineterminator="\n")
    w.writerow(STRUCTURE_HEADERS)
    for col in ds.columns:
        en, ru = descriptions.get(col.name) or _fallback_desc(col)
        w.writerow([col.name, en, ru, _ROLE_TO_FORMAT.get(col.role, "string")])
    return buf.getvalue()


def to_structure_json(
    ds: Dataset, descriptions: dict[str, tuple[str, str]] | None = None,
    title: str | None = None,
) -> str:
    descriptions = descriptions or {}
    properties: dict[str, dict] = {}
    required: list[str] = []
    for col in ds.columns:
        en = (descriptions.get(col.name) or _fallback_desc(col))[0]
        properties[col.name] = {"description": en, "type": _JSON_TYPE.get(col.role, "string")}
        if col.missing == 0:
            required.append(col.name)
    schema = {
        "$schema": "http://json-schema.org/draft-04/schema#",
        "title": title or ds.filename,
        "description": title or ds.filename,
        "type": "array",
        "minItems": 1,
        "items": {"description": "Record of the dataset.", "type": "object",
                  "properties": properties},
    }
    if required:
        schema["items"]["required"] = required
    return json.dumps(schema, ensure_ascii=False, indent=1)
