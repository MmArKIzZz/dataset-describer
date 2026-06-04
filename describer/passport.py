"""Russian open-data *passport* (паспорт набора ОД) — meta.csv and meta.json.

Implements the format from the "Методические рекомендации по публикации
открытых данных" (версия 4.0), matching the reference examples from
data.mos.ru: meta.csv uses ``"property","value"`` rows, comma-separated, every
line terminated by ``;\\n`` (UTF-8); meta.json is a nested object with a
``publisher`` sub-object and ``data`` / ``structure`` arrays.
"""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from .analyze import Dataset

STANDARD_VERSION_URL = (
    "https://data.gov.ru/metodicheskie-rekomendacii-po-publikacii-"
    "otkrytyh-dannyh-versiya-40"
)

CSV_PROPERTY_ORDER = [
    "standardversion", "identifier", "title", "description", "creator",
    "created", "modified", "subject", "format", "provenance", "valid",
    "publishername", "publisherphone", "publishermbox", "structure-dynamicdata",
]


@dataclass
class SupplierRequisites:
    inn: str = ""
    short_name: str = ""
    creator: str = ""
    publishername: str = ""
    publisherphone: str = ""
    publishermbox: str = ""
    provenance: str = "Выпуск релиза"
    data_url: str = ""
    structure_url: str = ""


def _translit(text: str) -> str:
    table = {
        "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
        "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
        "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
        "ф": "f", "х": "h", "ц": "c", "ч": "ch", "ш": "sh", "щ": "sch",
        "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    }
    slug = "".join(table.get(ch, ch) for ch in text.lower())
    return re.sub(r"[^a-z0-9]+", "", slug) or "dataset"


def build_identifier(req: SupplierRequisites, title: str) -> str:
    short = req.short_name.strip() or _translit(title)[:24]
    short = re.sub(r"[^A-Za-z0-9]+", "", short) or "dataset"
    inn = re.sub(r"\D", "", req.inn) or "0000000000"
    return f"{inn}-{short}"


def _fmt(d: date | None) -> str:
    return d.isoformat() if d else ""


@dataclass
class PassportData:
    standardversion: str
    identifier: str
    title: str
    description: str
    creator: str
    created: str
    modified: str
    subject: str
    format: str
    provenance: str
    valid: str
    publishername: str
    publisherphone: str
    publishermbox: str
    structure_dynamicdata: str
    data_url: str = ""
    structure_url: str = ""


def build_passport_data(
    *,
    title: str,
    description: str,
    keywords: list[str],
    data_format: str,
    requisites: SupplierRequisites,
    created: date | None = None,
    modified: date | None = None,
    valid: date | None = None,
) -> PassportData:
    created = created or datetime.now().date()
    if valid is None:
        valid = (modified or created) + timedelta(days=365)
    subject = ", ".join(k.strip() for k in keywords if k.strip())
    return PassportData(
        standardversion=STANDARD_VERSION_URL,
        identifier=build_identifier(requisites, title),
        title=title,
        description=description.strip(),
        creator=requisites.creator.strip(),
        created=_fmt(created),
        modified=_fmt(modified),
        subject=subject,
        format=data_format.upper(),
        provenance=requisites.provenance.strip() or "Выпуск релиза",
        valid=_fmt(valid),
        publishername=requisites.publishername.strip(),
        publisherphone=requisites.publisherphone.strip(),
        publishermbox=requisites.publishermbox.strip(),
        structure_dynamicdata=requisites.structure_url.strip(),
        data_url=requisites.data_url.strip(),
        structure_url=requisites.structure_url.strip(),
    )


def to_meta_csv(p: PassportData) -> str:
    values = {
        "standardversion": p.standardversion, "identifier": p.identifier,
        "title": p.title, "description": p.description, "creator": p.creator,
        "created": p.created, "modified": p.modified, "subject": p.subject,
        "format": p.format, "provenance": p.provenance, "valid": p.valid,
        "publishername": p.publishername, "publisherphone": p.publisherphone,
        "publishermbox": p.publishermbox, "structure-dynamicdata": p.structure_dynamicdata,
    }

    def _row(a: str, b: str) -> str:
        buf = io.StringIO()
        csv.writer(buf, quoting=csv.QUOTE_ALL, lineterminator="").writerow([a, b])
        return buf.getvalue()

    out = [_row("property", "value")]
    for key in CSV_PROPERTY_ORDER:
        if key in values:
            out.append(_row(key, values[key]))
    return ";\n".join(out) + ";\n"


def to_meta_json(p: PassportData) -> str:
    obj: dict[str, Any] = {
        "standardversion": p.standardversion, "identifier": p.identifier,
        "title": p.title, "description": p.description, "creator": p.creator,
        "created": p.created, "modified": p.modified, "subject": p.subject,
        "format": p.format,
        "publisher": {
            "name": p.publishername, "phone": p.publisherphone, "mbox": p.publishermbox,
        },
        "data": [], "structure": [],
    }
    if p.data_url:
        obj["data"].append({"source": p.data_url, "created": p.created, "provenance": p.provenance})
    if p.structure_url:
        obj["structure"].append({"source": p.structure_url, "created": p.created})
    return json.dumps(obj, ensure_ascii=False, indent=1)
