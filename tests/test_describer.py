"""Tests for the lean metadata library (run with: python -m pytest, or the
bundled tiny runner). Cover reading, analysis, description, passport,
structure and Schema.org export."""

import io
import json

import pandas as pd

import describer as D


def _csv(df: pd.DataFrame, sep: str = ",") -> bytes:
    return df.to_csv(index=False, sep=sep).encode("utf-8")


def test_read_csv_semicolon_and_comma():
    df = pd.DataFrame({"a": [1, 2], "b": ["x", "y"]})
    got = D.read_dataset(_csv(df, ";"), "d.csv")
    assert list(got.columns) == ["a", "b"] and len(got) == 2
    got2 = D.read_dataset(_csv(df, ","), "d.csv")
    assert len(got2) == 2


def test_read_cp1251_csv():
    df = pd.DataFrame({"город": ["Москва", "Казань"]})
    raw = df.to_csv(index=False).encode("cp1251")
    got = D.read_dataset(raw, "d.csv")
    assert "город" in got.columns


def test_read_xml_catalog():
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?><catalog><array>'
        "<item><Name>Библиотека 1</Name><Area>ЦАО</Area></item>"
        "<item><Name>Библиотека 2</Name><Area>САО</Area></item>"
        "<item><Name>Библиотека 3</Name><Area>ЮАО</Area></item>"
        "</array></catalog>"
    )
    df = D.read_dataset(xml.encode("utf-8"), "d.xml")
    assert len(df) == 3 and "Name" in df.columns


def test_analyze_types_and_dupes():
    df = pd.DataFrame({
        "id": [1, 2, 3, 3],
        "price": [10.0, 20.0, 30.0, 30.0],
        "city": ["A", "B", "C", "C"],
    })
    raw = _csv(df)
    ds = D.analyze(raw, "d.csv", D.read_dataset(raw, "d.csv"))
    assert ds.rows == 4 and ds.cols == 3
    assert ds.duplicates == 1
    roles = {c.name: c.role for c in ds.columns}
    assert roles["price"] == "numeric"
    assert roles["city"] in ("categorical", "text")


def test_describe_heuristic_short_full_keywords():
    df = pd.DataFrame({
        "kind": ["библиотека", "музей", "театр"] * 5,
        "district": ["ЦАО", "САО", "ЮАО"] * 5,
    })
    raw = _csv(df)
    ds = D.analyze(raw, "culture.csv", D.read_dataset(raw, "culture.csv"))
    desc = D.describe(ds, n_keywords=15, use_llm=False)
    assert desc.backend == "heuristic"
    assert desc.short and desc.full
    assert len(desc.full) >= len(desc.short)
    kws = " ".join(desc.keywords)
    assert any(w in kws for w in ("библиотека", "музей", "театр"))


def test_passport_csv_format():
    df = pd.DataFrame({"a": [1, 2, 3], "b": ["x", "y", "z"]})
    raw = _csv(df)
    ds = D.analyze(raw, "Библиотеки.csv", D.read_dataset(raw, "Библиотеки.csv"))
    desc = D.describe(ds, use_llm=False)
    p = D.build_passport_data(
        title="Библиотеки", description=desc.full, keywords=desc.keywords,
        data_format=ds.data_format,
        requisites=D.SupplierRequisites(inn="7702155262", short_name="library"),
    )
    out = D.to_meta_csv(p)
    assert out.startswith('"property","value";\n')
    assert out.endswith(";\n")
    assert '"identifier","7702155262-library"' in out
    assert '"format","CSV"' in out


def test_passport_json_publisher():
    df = pd.DataFrame({"a": [1, 2]})
    raw = _csv(df)
    ds = D.analyze(raw, "t.json", D.read_dataset(raw, "t.csv"))
    desc = D.describe(ds, use_llm=False)
    p = D.build_passport_data(
        title="T", description="D", keywords=["k"],
        data_format="JSON",
        requisites=D.SupplierRequisites(inn="1", publishername="Иванов", publishermbox="a@b.ru"),
    )
    obj = json.loads(D.to_meta_json(p))
    assert obj["format"] == "JSON"
    assert obj["publisher"]["name"] == "Иванов"


def test_structure_csv_rows_and_headers():
    df = pd.DataFrame({"a": [1.0, 2.0, 3.0], "b": ["x", "y", "z"], "c": [1, 2, 3]})
    raw = _csv(df)
    ds = D.analyze(raw, "t.csv", D.read_dataset(raw, "t.csv"))
    out = D.to_structure_csv(ds)
    lines = out.splitlines()
    assert lines[0] == ",".join(f'"{h}"' for h in
                                ["field name", "english description", "russian description", "format"])
    assert len(lines) == len(ds.columns) + 1


def test_structure_json_schema():
    df = pd.DataFrame({"price": [10.5, 22.0, 7.3, 99.9, 4.2], "b": ["x", "y", "z", "p", "q"]})
    raw = _csv(df)
    ds = D.analyze(raw, "t.csv", D.read_dataset(raw, "t.csv"))
    schema = json.loads(D.to_structure_json(ds, title="Demo"))
    assert schema["type"] == "array"
    assert schema["$schema"].endswith("draft-04/schema#")
    assert schema["items"]["properties"]["price"]["type"] == "number"


def test_schemaorg_jsonld():
    df = pd.DataFrame({"a": [1, 2], "b": ["x", "y"]})
    raw = _csv(df)
    ds = D.analyze(raw, "t.csv", D.read_dataset(raw, "t.csv"))
    desc = D.describe(ds, use_llm=False)
    obj = json.loads(D.to_json_ld_string(ds, desc))
    assert obj["@type"] == "Dataset"
    assert obj["keywords"] == desc.keywords
    assert obj["size"]["value"] == ds.rows


def test_readme_has_sections():
    df = pd.DataFrame({"a": [1, 2], "b": ["x", "y"]})
    raw = _csv(df)
    ds = D.analyze(raw, "t.csv", D.read_dataset(raw, "t.csv"))
    desc = D.describe(ds, use_llm=False)
    md = D.to_readme(ds, desc)
    assert "## Краткое описание" in md
    assert "## Ключевые слова" in md
    assert "## Поля" in md


def test_list_models_and_pick_without_ollama():
    # With no Ollama running, listing yields [] and pick yields None — no crash.
    models = D.list_models()
    assert isinstance(models, list)
    assert D.pick_model() is None or isinstance(D.pick_model(), str)


def test_describe_with_explicit_model_falls_back():
    # Passing a model name when Ollama is absent still returns a heuristic result.
    df = pd.DataFrame({"a": ["x", "y", "z"], "b": [1, 2, 3]})
    raw = _csv(df)
    ds = D.analyze(raw, "t.csv", D.read_dataset(raw, "t.csv"))
    desc = D.describe(ds, use_llm=True, model="qwen2.5:7b-instruct")
    assert desc.short and desc.full  # heuristic fallback populated
