"""Schema.org/Dataset JSON-LD export (+ a simple README), adapted to the lean
metadata model. JSON-LD remains alongside the Russian passport as an
international, search-engine-friendly representation (Google Dataset Search).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from .analyze import Dataset
from .describe import Description

_MEDIA = {
    "csv": "text/csv",
    "json": "application/json",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "xls": "application/vnd.ms-excel",
    "xml": "application/xml",
}


def _media_type(filename: str) -> str:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    return _MEDIA.get(ext, "application/octet-stream")


def to_json_ld(ds: Dataset, desc: Description, language: str = "ru") -> dict[str, Any]:
    variables = []
    for c in ds.columns:
        prop: dict[str, Any] = {
            "@type": "PropertyValue",
            "name": c.name,
            "additionalType": c.role,
        }
        if c.role == "numeric":
            prop["minValue"] = c.min
            prop["maxValue"] = c.max
        variables.append(prop)
    return {
        "@context": "https://schema.org/",
        "@type": "Dataset",
        "name": ds.filename.rsplit(".", 1)[0],
        "description": desc.full or desc.short,
        "inLanguage": language,
        "encodingFormat": _media_type(ds.filename),
        "dateCreated": datetime.now(timezone.utc).isoformat(),
        "keywords": desc.keywords,
        "variableMeasured": variables,
        "size": {"@type": "QuantitativeValue", "unitText": "rows", "value": ds.rows},
        "identifier": ds.sha256,
    }


def to_json_ld_string(ds: Dataset, desc: Description, language: str = "ru") -> str:
    return json.dumps(to_json_ld(ds, desc, language), ensure_ascii=False, indent=2)


def to_readme(ds: Dataset, desc: Description, language: str = "ru") -> str:
    base = ds.filename.rsplit(".", 1)[0]
    lines = [
        f"# {base}",
        "",
        "## Краткое описание",
        desc.short,
        "",
        "## Полное описание",
        desc.full,
        "",
        "## Ключевые слова",
        ", ".join(desc.keywords),
        "",
        "## О наборе",
        f"- Формат: {ds.data_format}",
        f"- Строк: {ds.rows}",
        f"- Столбцов: {ds.cols}",
        f"- Дубликаты: {ds.duplicates} ({ds.duplicate_pct * 100:.2f}%)",
        "",
        "## Поля",
        "",
        "| Поле | Тип | Пропуски | Уникальных |",
        "| --- | --- | --- | --- |",
    ]
    for c in ds.columns:
        lines.append(
            f"| {c.name} | {c.role} | {c.missing_pct * 100:.1f}% | {c.unique} |"
        )
    return "\n".join(lines) + "\n"
