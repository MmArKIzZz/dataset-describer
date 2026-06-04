"""Generate dataset descriptions (short + full) and domain keywords.

Uses a local LLM via Ollama when available, with a deterministic heuristic
fallback so the application always works offline. The LLM is prompted to write
a human, catalogue-style description and subject-matter keywords (not column
names), guided by column names and frequent category values.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass

try:
    import httpx
except Exception:  # pragma: no cover
    httpx = None

from .analyze import Dataset

_STOP = {
    "и", "в", "на", "по", "для", "с", "из", "до", "от", "за", "the", "of",
    "id", "код", "номер", "value", "name", "a", "an",
}


@dataclass
class Description:
    short: str
    full: str
    keywords: list[str]
    backend: str  # "ollama" | "heuristic"
    model: str | None = None


# --------------------------------------------------------------------------
# Context payload (compact, subject-focused)
# --------------------------------------------------------------------------

def _context(ds: Dataset) -> str:
    cols = []
    for c in ds.columns:
        item: dict = {"name": c.name, "role": c.role}
        if c.top_values:
            item["examples"] = [str(v) for v, _ in c.top_values[:6]]
        cols.append(item)
    payload = {"filename": ds.filename, "rows": ds.rows, "columns": cols}
    return json.dumps(payload, ensure_ascii=False, indent=2, default=str)


# --------------------------------------------------------------------------
# Heuristic fallback
# --------------------------------------------------------------------------

def _heuristic_keywords(ds: Dataset, n: int) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()

    def add(tok: str) -> None:
        t = re.sub(r"[^0-9a-zа-яё\- ]+", "", tok.strip().lower()).strip()
        if len(t) < 3 or t in seen or t in _STOP:
            return
        digits = sum(ch.isdigit() for ch in t)
        if digits and digits / len(t) > 0.3:
            return
        seen.add(t)
        out.append(t)

    for c in ds.columns:
        if c.role == "categorical" and c.top_values and c.unique <= 60:
            for val, _ in c.top_values[:6]:
                sval = str(val)
                if 3 <= len(sval) <= 40:
                    add(sval)
                for w in re.split(r"[\s,;/]+", sval):
                    add(w)
    for c in ds.columns:
        if c.role != "id":
            for w in re.split(r"[\s_,;/]+", c.name):
                add(w)
    return out[: max(1, n)]


def _heuristic_description(ds: Dataset) -> Description:
    base = ds.filename.rsplit(".", 1)[0]
    cols = ", ".join(c.name for c in ds.columns[:6])
    short = f"Набор данных «{base}» содержит {ds.rows} записей по {len(ds.columns)} полям."
    full = (
        f"{short} Основные поля: {cols}"
        + ("…" if len(ds.columns) > 6 else "")
        + ". Набор пригоден для анализа, агрегирования и публикации в качестве "
        "открытых данных."
    )
    return Description(short, full, _heuristic_keywords(ds, 20), backend="heuristic")


# --------------------------------------------------------------------------
# Ollama (local LLM)
# --------------------------------------------------------------------------

_OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
_OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b-instruct")
_OLLAMA_TIMEOUT = float(os.environ.get("OLLAMA_TIMEOUT", "300"))

# Preferred models for auto-selection, best-first. The first installed match
# is used when the caller does not specify a model.
_PREFERRED = [
    "qwen2.5:7b-instruct", "qwen2.5", "llama3.1:8b", "llama3.1", "llama3",
    "mistral", "gemma2",
]


def ollama_available() -> bool:
    if httpx is None:
        return False
    try:
        r = httpx.get(f"{_OLLAMA_HOST}/api/tags", timeout=2.0)
        return r.status_code == 200
    except Exception:
        return False


def list_models() -> list[str]:
    """Return names of models currently installed in the local Ollama."""
    if httpx is None:
        return []
    try:
        r = httpx.get(f"{_OLLAMA_HOST}/api/tags", timeout=3.0)
        r.raise_for_status()
        data = r.json()
        return [m.get("name", "") for m in data.get("models", []) if m.get("name")]
    except Exception:
        return []


def pick_model(preferred: str | None = None) -> str | None:
    """Auto-select an installed model.

    Order of preference: explicit ``preferred`` (if installed) → env
    OLLAMA_MODEL (if installed) → first match from the preferred list →
    first installed model of any kind. Returns None if nothing is installed.
    """
    installed = list_models()
    if not installed:
        return None

    def _match(want: str) -> str | None:
        for m in installed:
            if m == want or m.split(":")[0] == want.split(":")[0]:
                return m
        return None

    for cand in [preferred, _OLLAMA_MODEL, *_PREFERRED]:
        if cand:
            hit = _match(cand)
            if hit:
                return hit
    return installed[0]


def pull_model(model: str):
    """Stream Ollama's model download progress as plain text lines.

    Yields human-readable status strings; raises if httpx/Ollama unavailable.
    """
    if httpx is None:
        raise RuntimeError("httpx недоступен — установка модели невозможна")
    with httpx.stream(
        "POST", f"{_OLLAMA_HOST}/api/pull", json={"model": model, "stream": True},
        timeout=httpx.Timeout(None, connect=10.0),
    ) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line:
                continue
            try:
                obj = json.loads(line)
            except (json.JSONDecodeError, TypeError):
                continue
            if obj.get("error"):
                yield f"error: {obj['error']}"
                return
            status = obj.get("status", "")
            if "total" in obj and "completed" in obj and obj["total"]:
                pct = obj["completed"] / obj["total"] * 100
                yield f"{status} {pct:.0f}%"
            elif status:
                yield status


def _ollama_chat_json(system: str, user: str, model: str) -> dict:
    """Call Ollama /api/chat (non-streaming) and parse the JSON content.

    Non-streaming avoids ambiguities in line-by-line stream parsing across
    httpx versions: Ollama returns a single object whose message.content holds
    the model's (JSON-formatted) answer.
    """
    payload = {
        "model": model,
        "stream": False,
        "format": "json",
        "keep_alive": "30m",
        "options": {"temperature": 0.3, "num_predict": 1500, "num_ctx": 8192},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    r = httpx.post(
        f"{_OLLAMA_HOST}/api/chat", json=payload,
        timeout=httpx.Timeout(_OLLAMA_TIMEOUT, connect=10.0),
    )
    r.raise_for_status()
    data = r.json()
    if data.get("error"):
        raise RuntimeError(str(data["error"]))
    content = (data.get("message") or {}).get("content", "")
    if not content.strip():
        raise RuntimeError("Модель вернула пустой ответ")
    return _loads_lenient(content)


def _loads_lenient(raw: str) -> dict:
    """Parse JSON that may be wrapped in code fences or surrounded by text."""
    text = raw.strip()
    if text.startswith("```"):
        # ```json ... ``` → keep the inner part
        text = text.strip("`")
        if text[:4].lower() == "json":
            text = text[4:]
        text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Extract the first balanced {...} block.
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            return json.loads(text[start:end + 1])
        raise


_SYS_DESC = (
    "Ты пишешь описание набора данных для каталога открытых данных. По контексту "
    "(имена полей, частые значения) определи предметную область и опиши набор "
    "живым человеческим языком — как карточку датасета на портале, а не как "
    "технический отчёт. Верни СТРОГО один JSON-объект: "
    '{"short": "...", "full": "..."}. short — 1–2 предложения; full — связный '
    "абзац 4–7 предложений о сути данных и их назначении. Не выдумывай фактов. "
    "Только на русском языке."
)
_SYS_KW = (
    "Ты подбираешь ключевые слова для набора данных в каталоге открытых данных. "
    "По контексту определи предметную область и предложи до NN ключевых слов и "
    "фраз, отражающих СУТЬ набора и то, как его будут искать. Включай термины "
    "предметной области (а не имена технических полей): понятия, объекты, услуги, "
    "синонимы. Нижний регистр, на русском, без дубликатов. Верни СТРОГО один "
    'JSON-объект: {"keywords": ["...", "..."]}'
)


def _ollama_description(ds: Dataset, n_keywords: int, model: str) -> Description:
    ctx = _context(ds)
    # 1) Description (required — if this fails we fall back entirely).
    obj = _ollama_chat_json(_SYS_DESC, "Контекст набора данных (JSON):\n" + ctx, model)
    short = str(obj.get("short", "")).strip()
    full = str(obj.get("full", "")).strip()
    if not (short or full):
        raise RuntimeError("LLM вернул пустое описание")

    # 2) Keywords (best-effort — if this fails, keep the LLM description and use
    #    heuristic keywords rather than discarding everything).
    kws: list[str] = []
    try:
        kw_obj = _ollama_chat_json(
            _SYS_KW.replace("NN", str(n_keywords)), "Контекст набора данных (JSON):\n" + ctx, model
        )
        raw_kw = kw_obj.get("keywords") if isinstance(kw_obj, dict) else kw_obj
        seen: set[str] = set()
        if isinstance(raw_kw, list):
            for k in raw_kw:
                t = str(k).strip().lower()
                if t and t not in seen and len(t) >= 2:
                    seen.add(t)
                    kws.append(t)
    except Exception as exc:  # keep description, degrade keywords only
        _log.warning("LLM keywords failed (%s); using heuristic keywords.", exc)

    return Description(
        short=short or full,
        full=full or short,
        keywords=kws[: max(1, n_keywords)] or _heuristic_keywords(ds, n_keywords),
        backend="ollama",
        model=model,
    )


# --------------------------------------------------------------------------
# Public entry point
# --------------------------------------------------------------------------

import logging

_log = logging.getLogger("describer")

# Captures the reason the last LLM attempt failed (for diagnostics in the UI).
last_llm_error: str | None = None


def get_last_llm_error() -> str | None:
    """Return the reason the last LLM attempt fell back to heuristic (or None)."""
    return last_llm_error


def llm_selftest(model: str | None = None) -> dict:
    """Try a tiny LLM generation and report the outcome for diagnostics."""
    if not ollama_available():
        return {"ok": False, "stage": "connect", "error": "Ollama не отвечает на /api/tags"}
    chosen = pick_model(model)
    if not chosen:
        return {"ok": False, "stage": "model", "error": "Нет установленных моделей"}
    try:
        obj = _ollama_chat_json('Верни СТРОГО {"ok": true} и ничего больше.', "ping", chosen)
        return {"ok": True, "model": chosen, "reply": obj}
    except Exception as exc:
        return {"ok": False, "stage": "generate", "model": chosen,
                "error": f"{type(exc).__name__}: {exc}"}


def describe(
    ds: Dataset,
    n_keywords: int = 20,
    use_llm: bool = True,
    model: str | None = None,
) -> Description:
    """Generate short/full descriptions and keywords, LLM-first with fallback.

    ``model`` may name a specific installed Ollama model; if omitted, an
    installed model is auto-selected (see ``pick_model``). On any LLM failure
    the reason is recorded in ``last_llm_error`` and logged, then the heuristic
    fallback is used.
    """
    global last_llm_error
    last_llm_error = None
    if use_llm:
        if not ollama_available():
            last_llm_error = "Ollama недоступна (сервер не отвечает на /api/tags)."
        else:
            chosen = pick_model(model)
            if not chosen:
                last_llm_error = "Нет установленных моделей в Ollama."
            else:
                try:
                    return _ollama_description(ds, n_keywords, chosen)
                except Exception as exc:  # record + log, then fall back
                    last_llm_error = f"{type(exc).__name__}: {exc}"
                    _log.warning("LLM generation failed (%s); using heuristic.", last_llm_error)
    return _heuristic_description(ds)
