"""Monolithic web application for forming open-data metadata.

Single FastAPI app: serves the web UI, analyses an uploaded dataset, generates
short/full descriptions and keywords (local LLM with heuristic fallback), and
exports the Russian open-data passport, the structure file, Schema.org JSON-LD
and a README. No database — the last analysis per id is kept in memory, which
is sufficient for a local, single-user application.
"""

from __future__ import annotations

import secrets
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from describer import (
    SUPPORTED,
    SupplierRequisites,
    analyze,
    build_passport_data,
    describe,
    get_last_llm_error,
    list_models,
    llm_selftest,
    ollama_available,
    pick_model,
    pull_model,
    read_dataset,
    to_json_ld_string,
    to_meta_csv,
    to_meta_json,
    to_readme,
    to_structure_csv,
    to_structure_json,
)

app = FastAPI(title="Формирование метаданных открытых данных")

STATIC_DIR = Path(__file__).parent / "static"

# In-memory store of the last analyses: id -> (Dataset, Description).
_STORE: dict[str, tuple] = {}
_MAX_STORE = 32


def _remember(ds, desc) -> str:
    rid = secrets.token_hex(8)
    _STORE[rid] = (ds, desc)
    # Bound memory: drop oldest entries beyond the cap.
    while len(_STORE) > _MAX_STORE:
        _STORE.pop(next(iter(_STORE)))
    return rid


def _get(rid: str):
    item = _STORE.get(rid)
    if item is None:
        raise HTTPException(status_code=404, detail="Результат не найден. Загрузите файл заново.")
    return item


@app.get("/api/health")
def health() -> JSONResponse:
    return JSONResponse({
        "status": "ok",
        "llm": "ollama" if ollama_available() else "heuristic",
        "formats": SUPPORTED,
    })


@app.get("/api/llm-test")
def llm_test(model: str = "") -> JSONResponse:
    """Diagnose the LLM path: try a tiny generation and report the outcome.

    Open /api/llm-test in the browser to see whether Ollama generation works
    and, if not, the exact error.
    """
    return JSONResponse(llm_selftest(model or None))


@app.get("/api/models")
def models() -> JSONResponse:
    """List installed Ollama models and the auto-selected default."""
    available = ollama_available()
    installed = list_models() if available else []
    return JSONResponse({
        "ollama": available,
        "installed": installed,
        "selected": pick_model() if installed else None,
    })


# Lightweight catalogue of recommended models to offer for installation.
_SUGGESTED_MODELS = [
    {"name": "qwen2.5:7b-instruct", "note": "рекомендуется, хорошо знает русский (~4.7 ГБ)"},
    {"name": "llama3.1:8b", "note": "качественная многоязычная модель (~4.9 ГБ)"},
    {"name": "mistral", "note": "компактная и быстрая (~4.1 ГБ)"},
]


@app.get("/api/models/suggested")
def suggested_models() -> JSONResponse:
    return JSONResponse({"models": _SUGGESTED_MODELS})


@app.post("/api/models/pull")
def models_pull(model: str = Form(...)) -> StreamingResponse:
    """Download a model via Ollama, streaming progress as text lines."""
    if not ollama_available():
        raise HTTPException(status_code=503, detail="Ollama не запущена. Установите и запустите Ollama.")

    def _gen():
        try:
            for line in pull_model(model):
                yield line + "\n"
            yield "Готово.\n"
        except Exception as exc:
            yield f"error: {exc}\n"

    return StreamingResponse(_gen(), media_type="text/plain; charset=utf-8")


@app.post("/api/describe")
async def describe_endpoint(
    file: UploadFile = File(...),
    n_keywords: int = Form(20),
    use_llm: bool = Form(True),
    model: str = Form(""),
):
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Пустой файл.")
    try:
        df = read_dataset(raw, file.filename or "dataset.csv")
        ds = analyze(raw, file.filename or "dataset.csv", df)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Не удалось прочитать файл: {exc}")
    desc = describe(ds, n_keywords=n_keywords, use_llm=use_llm, model=model or None)
    rid = _remember(ds, desc)
    return JSONResponse({
        "id": rid,
        "filename": ds.filename,
        "data_format": ds.data_format,
        "rows": ds.rows,
        "cols": ds.cols,
        "duplicates": ds.duplicates,
        "duplicate_pct": ds.duplicate_pct,
        "backend": desc.backend,
        "model": desc.model,
        "llm_error": get_last_llm_error(),
        "summary_short": desc.short,
        "summary_full": desc.full,
        "keywords": desc.keywords,
        "columns": [
            {"name": c.name, "role": c.role, "missing_pct": c.missing_pct, "unique": c.unique}
            for c in ds.columns
        ],
    })


@app.post("/api/{rid}/passport")
def passport_endpoint(
    rid: str,
    fmt: str = Form("csv"),
    inn: str = Form(""),
    short_name: str = Form(""),
    creator: str = Form(""),
    publishername: str = Form(""),
    publisherphone: str = Form(""),
    publishermbox: str = Form(""),
    provenance: str = Form("Выпуск релиза"),
    data_url: str = Form(""),
    structure_url: str = Form(""),
):
    fmt = fmt.lower()
    if fmt not in ("csv", "json"):
        raise HTTPException(status_code=400, detail="fmt должен быть 'csv' или 'json'")
    ds, desc = _get(rid)
    req = SupplierRequisites(
        inn=inn, short_name=short_name, creator=creator,
        publishername=publishername, publisherphone=publisherphone,
        publishermbox=publishermbox, provenance=provenance or "Выпуск релиза",
        data_url=data_url, structure_url=structure_url,
    )
    pdata = build_passport_data(
        title=ds.filename.rsplit(".", 1)[0],
        description=desc.full or desc.short,
        keywords=desc.keywords,
        data_format=ds.data_format,
        requisites=req,
    )
    if fmt == "csv":
        return Response(
            to_meta_csv(pdata).encode("utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="meta.csv"'},
        )
    return Response(
        to_meta_json(pdata).encode("utf-8"),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="meta.json"'},
    )


@app.get("/api/{rid}/structure")
def structure_endpoint(rid: str, fmt: str = "csv"):
    fmt = fmt.lower()
    if fmt not in ("csv", "json"):
        raise HTTPException(status_code=400, detail="fmt должен быть 'csv' или 'json'")
    ds, _ = _get(rid)
    title = ds.filename.rsplit(".", 1)[0]
    if fmt == "csv":
        return Response(
            to_structure_csv(ds).encode("utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="structure.csv"'},
        )
    return Response(
        to_structure_json(ds, title=title).encode("utf-8"),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="structure.json"'},
    )


@app.get("/api/{rid}/schemaorg")
def schemaorg_endpoint(rid: str):
    ds, desc = _get(rid)
    return Response(
        to_json_ld_string(ds, desc).encode("utf-8"),
        media_type="application/ld+json; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="dataset.jsonld"'},
    )


@app.get("/api/{rid}/readme")
def readme_endpoint(rid: str):
    ds, desc = _get(rid)
    return Response(
        to_readme(ds, desc).encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="README.md"'},
    )


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return HTMLResponse(index_file.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>UI not found</h1>", status_code=404)


# Serve static assets (app.js, style.css) under /static.
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
