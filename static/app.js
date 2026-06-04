"use strict";

const $ = (id) => document.getElementById(id);
let lastId = null;

// --- LLM badge + model lists ---
function refreshModels() {
  fetch("/api/health").then(r => r.json()).then(d => {
    const b = $("llm-badge");
    b.textContent = d.llm === "ollama" ? "нейросеть: Ollama" : "нейросеть: эвристика";
    b.className = "badge " + (d.llm === "ollama" ? "ok" : "warn");
  }).catch(() => {});

  fetch("/api/models").then(r => r.json()).then(d => {
    const sel = $("model-select");
    sel.innerHTML = '<option value="">авто</option>';
    (d.installed || []).forEach(m => {
      const o = document.createElement("option");
      o.value = m; o.textContent = m;
      if (m === d.selected) o.selected = true;
      sel.appendChild(o);
    });
    // If a model was auto-selected, reflect it as the "авто" hint.
    if (d.selected) {
      sel.options[0].textContent = `авто (${d.selected})`;
    }
    // Show the install block prominently when nothing is installed.
    if (!d.installed || !d.installed.length) {
      $("install-block").open = true;
    }
  }).catch(() => {});

  fetch("/api/models/suggested").then(r => r.json()).then(d => {
    const sel = $("pull-select");
    sel.innerHTML = "";
    (d.models || []).forEach(m => {
      const o = document.createElement("option");
      o.value = m.name; o.textContent = `${m.name} — ${m.note}`;
      sel.appendChild(o);
    });
  }).catch(() => {});
}
refreshModels();

// --- file pick ---
const fileInput = $("file");
$("pick").addEventListener("click", () => fileInput.click());
fileInput.addEventListener("change", () => {
  if (fileInput.files.length) {
    $("fname").textContent = fileInput.files[0].name;
    $("run").disabled = false;
  }
});

// drag & drop
const drop = $("drop");
["dragover", "dragenter"].forEach(ev =>
  drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add("over"); }));
["dragleave", "drop"].forEach(ev =>
  drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.remove("over"); }));
drop.addEventListener("drop", e => {
  if (e.dataTransfer.files.length) {
    fileInput.files = e.dataTransfer.files;
    $("fname").textContent = fileInput.files[0].name;
    $("run").disabled = false;
  }
});

// --- run ---
$("run").addEventListener("click", async () => {
  if (!fileInput.files.length) return;
  const fd = new FormData();
  fd.append("file", fileInput.files[0]);
  fd.append("n_keywords", $("n-keywords").value);
  fd.append("use_llm", $("use-llm").checked ? "true" : "false");
  fd.append("model", $("model-select").value);
  setStatus("Анализ и генерация описания…", "busy");
  $("run").disabled = true;
  try {
    const r = await fetch("/api/describe", { method: "POST", body: fd });
    if (!r.ok) {
      const err = await r.json().catch(() => ({}));
      throw new Error(err.detail || `Ошибка ${r.status}`);
    }
    const data = await r.json();
    render(data);
    if (data.backend === "ollama") {
      setStatus("Готово. Использована нейросеть: " + (data.model || ""), "ok");
    } else if (data.llm_error) {
      setStatus("Готово (эвристика). Нейросеть не использована: " + data.llm_error, "warn");
    } else {
      setStatus("Готово.", "ok");
    }
  } catch (e) {
    setStatus("Ошибка: " + e.message, "err");
  } finally {
    $("run").disabled = false;
  }
});

function setStatus(text, kind) {
  const s = $("status");
  s.textContent = text;
  s.className = "status " + (kind || "");
}

function render(d) {
  lastId = d.id;
  $("result").classList.remove("hidden");

  const meta = [
    ["Формат", d.data_format],
    ["Строк", d.rows.toLocaleString("ru-RU")],
    ["Столбцов", d.cols],
    ["Дубликаты", `${d.duplicates} (${(d.duplicate_pct * 100).toFixed(2)}%)`],
    ["Источник", d.backend === "ollama" ? `нейросеть · ${d.model || ""}` : "эвристика"],
  ];
  $("meta").innerHTML = "";
  for (const [k, v] of meta) {
    const div = document.createElement("div");
    div.className = "meta-cell";
    div.innerHTML = `<div class="k"></div><div class="v"></div>`;
    div.querySelector(".k").textContent = k;
    div.querySelector(".v").textContent = v;
    $("meta").appendChild(div);
  }

  $("s-short").textContent = d.summary_short || "—";
  $("s-full").textContent = d.summary_full || "—";

  $("keywords").innerHTML = "";
  (d.keywords || []).forEach(k => {
    const c = document.createElement("span");
    c.className = "chip";
    c.textContent = k;
    $("keywords").appendChild(c);
  });

  const cols = $("cols");
  cols.innerHTML = "";
  const table = document.createElement("table");
  table.innerHTML = "<thead><tr><th>Поле</th><th>Тип</th><th>Пропуски</th><th>Уникальных</th></tr></thead>";
  const tb = document.createElement("tbody");
  (d.columns || []).forEach(c => {
    const tr = document.createElement("tr");
    [c.name, c.role, (c.missing_pct * 100).toFixed(1) + "%", c.unique].forEach(val => {
      const td = document.createElement("td");
      td.textContent = val;
      tr.appendChild(td);
    });
    tb.appendChild(tr);
  });
  table.appendChild(tb);
  cols.appendChild(table);
}

// --- exports ---
function downloadPassport(fmt) {
  if (!lastId) return;
  const fd = new FormData();
  fd.append("fmt", fmt);
  fd.append("inn", $("req-inn").value);
  fd.append("short_name", $("req-short").value);
  fd.append("creator", $("req-creator").value);
  fd.append("publishername", $("req-name").value);
  fd.append("publisherphone", $("req-phone").value);
  fd.append("publishermbox", $("req-mbox").value);
  fetch(`/api/${lastId}/passport`, { method: "POST", body: fd })
    .then(r => r.blob())
    .then(blob => saveBlob(blob, fmt === "csv" ? "meta.csv" : "meta.json"));
}

function saveBlob(blob, name) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = name;
  document.body.appendChild(a); a.click(); a.remove();
  URL.revokeObjectURL(url);
}

$("dl-passport-csv").addEventListener("click", () => downloadPassport("csv"));
$("dl-passport-json").addEventListener("click", () => downloadPassport("json"));
$("dl-structure-csv").addEventListener("click", () => { if (lastId) location.href = `/api/${lastId}/structure?fmt=csv`; });
$("dl-structure-json").addEventListener("click", () => { if (lastId) location.href = `/api/${lastId}/structure?fmt=json`; });
$("dl-schemaorg").addEventListener("click", () => { if (lastId) location.href = `/api/${lastId}/schemaorg`; });
$("dl-readme").addEventListener("click", () => { if (lastId) location.href = `/api/${lastId}/readme`; });

// --- install model (streaming pull) ---
$("pull-btn").addEventListener("click", async () => {
  const model = $("pull-select").value;
  if (!model) return;
  const log = $("pull-log");
  log.textContent = `Установка ${model}…\n`;
  $("pull-btn").disabled = true;
  try {
    const fd = new FormData();
    fd.append("model", model);
    const r = await fetch("/api/models/pull", { method: "POST", body: fd });
    if (!r.ok) {
      const err = await r.json().catch(() => ({}));
      throw new Error(err.detail || `Ошибка ${r.status}`);
    }
    const reader = r.body.getReader();
    const dec = new TextDecoder();
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      log.textContent += dec.decode(value, { stream: true });
      log.scrollTop = log.scrollHeight;
    }
    refreshModels();
  } catch (e) {
    log.textContent += "\nОшибка: " + e.message;
  } finally {
    $("pull-btn").disabled = false;
  }
});
