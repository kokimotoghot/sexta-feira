// Tela de configuracoes do painel: carrega o schema do servidor, renderiza e salva no .env.
const tabsEl = document.getElementById("tabs");
const panelsEl = document.getElementById("panels");
const statusEl = document.getElementById("status");
const tokenPanel = document.getElementById("tokenPanel");
const tokenInput = document.getElementById("token");
const btnSave = document.getElementById("btnSave");
const btnTestVoice = document.getElementById("btnTestVoice");
const btnTestNotify = document.getElementById("btnTestNotify");

const state = {
  payload: null,
  activeId: null,
  fields: {},
  token: localStorage.getItem("sexta_api_token") || "",
};
tokenInput.value = state.token;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
}

function apiHeaders(extra) {
  const headers = Object.assign({}, extra || {});
  if (state.token) headers["X-API-Key"] = state.token;
  return headers;
}

function setStatus(text, kind) {
  statusEl.textContent = text || "";
  statusEl.className = "status" + (kind ? " " + kind : "");
}

async function readJson(response) {
  let data = {};
  try { data = await response.json(); } catch (_e) { data = {}; }
  if (response.status === 401) {
    tokenPanel.open = true;
    throw new Error("Token ausente ou inválido. Abra 'Token da API' e informe o token gerado com 'sexta token'.");
  }
  if (!response.ok || data.ok === false) {
    throw new Error(data.error || data.detail || ("erro " + response.status));
  }
  return data;
}

async function load() {
  setStatus("Carregando configurações...");
  try {
    const r = await fetch("/api/v1/settings", { headers: apiHeaders() });
    state.payload = await readJson(r);
    render();
    setStatus("");
  } catch (e) {
    setStatus(e.message, "err");
  }
}

function makeField(field) {
  const wrap = el("div", "field");
  const entry = { field, el: null, clearBtn: null, clear: false };

  if (field.type === "bool") {
    const label = el("label", "switch");
    const input = document.createElement("input");
    input.type = "checkbox";
    input.checked = Boolean(field.value);
    input.id = "f_" + field.key;
    label.appendChild(input);
    label.appendChild(el("span", "switch-label", field.label));
    wrap.appendChild(label);
    entry.el = input;
  } else {
    const label = el("label", "field-label", field.label);
    label.htmlFor = "f_" + field.key;
    wrap.appendChild(label);

    if (field.type === "choice") {
      const select = document.createElement("select");
      select.id = "f_" + field.key;
      const options = field.options || [];
      for (const opt of options) {
        const o = document.createElement("option");
        o.value = opt.value;
        o.textContent = opt.label;
        select.appendChild(o);
      }
      const values = options.map((o) => String(o.value));
      if (!values.includes(String(field.value))) {
        const o = document.createElement("option");
        o.value = String(field.value);
        o.textContent = field.value + " (atual)";
        select.appendChild(o);
      }
      select.value = String(field.value);
      wrap.appendChild(select);
      entry.el = select;
    } else if (field.type === "int") {
      const input = document.createElement("input");
      input.type = "number";
      input.id = "f_" + field.key;
      input.min = field.key === "SEXTA_PORT" ? "1" : "0";
      input.max = field.key === "SEXTA_PORT" ? "65535" : "999999";
      input.value = field.value;
      wrap.appendChild(input);
      entry.el = input;
    } else if (field.type === "secret") {
      const row = el("div", "secret-row");
      const input = document.createElement("input");
      input.type = "password";
      input.id = "f_" + field.key;
      input.autocomplete = "new-password";
      input.placeholder = field.configured
        ? "Configurado — deixe em branco para manter"
        : "Não configurado";
      const clearBtn = el("button", "mini", "Limpar");
      clearBtn.type = "button";
      if (!field.configured) clearBtn.style.display = "none";
      clearBtn.addEventListener("click", () => {
        entry.clear = !entry.clear;
        input.disabled = entry.clear;
        clearBtn.textContent = entry.clear ? "Cancelar" : "Limpar";
        clearBtn.classList.toggle("danger", entry.clear);
        if (!entry.clear) input.focus();
      });
      input.addEventListener("input", () => {
        if (entry.clear) {
          entry.clear = false;
          input.disabled = false;
          clearBtn.textContent = "Limpar";
          clearBtn.classList.remove("danger");
        }
      });
      row.appendChild(input);
      row.appendChild(clearBtn);
      wrap.appendChild(row);
      entry.el = input;
      entry.clearBtn = clearBtn;
    } else {
      const input = document.createElement("input");
      input.type = "text";
      input.id = "f_" + field.key;
      input.value = field.value || "";
      wrap.appendChild(input);
      entry.el = input;
    }
  }

  if (field.help || field.restart) {
    let help = field.help || "";
    if (field.restart) help = (help ? help + " " : "") + "(requer reiniciar o desktop/servidor)";
    wrap.appendChild(el("p", "hint", help));
  }
  state.fields[field.key] = entry;
  return wrap;
}

function activateTab(id) {
  state.activeId = id;
  for (const tab of tabsEl.children) tab.classList.toggle("active", tab.dataset.id === id);
  for (const panel of panelsEl.children) panel.classList.toggle("active", panel.dataset.id === id);
}

function render() {
  const groups = state.payload.groups || [];
  state.fields = {};
  tabsEl.innerHTML = "";
  panelsEl.innerHTML = "";
  const validIds = groups.map((g) => g.id);
  if (!validIds.includes(state.activeId)) state.activeId = validIds[0];

  for (const group of groups) {
    const tab = el("button", "tab" + (group.id === state.activeId ? " active" : ""), group.title);
    tab.type = "button";
    tab.dataset.id = group.id;
    tab.setAttribute("role", "tab");
    tab.addEventListener("click", () => activateTab(group.id));
    tabsEl.appendChild(tab);

    const panel = el("section", "card panel" + (group.id === state.activeId ? " active" : ""));
    panel.dataset.id = group.id;
    panel.setAttribute("role", "tabpanel");
    for (const field of group.fields) panel.appendChild(makeField(field));
    panelsEl.appendChild(panel);
  }
}

function collect() {
  const values = {};
  const clear = [];
  for (const [key, entry] of Object.entries(state.fields)) {
    const f = entry.field;
    if (f.type === "bool") {
      values[key] = Boolean(entry.el.checked);
    } else if (f.type === "choice") {
      values[key] = entry.el.value;
    } else if (f.type === "int") {
      const num = Number(entry.el.value);
      if (!Number.isFinite(num) || !Number.isInteger(num)) {
        throw new Error(f.label + ": informe um número inteiro.");
      }
      if (key === "SEXTA_PORT" && (num < 1 || num > 65535)) {
        throw new Error("Porta do painel web: use um número entre 1 e 65535.");
      }
      values[key] = num;
    } else if (f.type === "secret") {
      if (entry.clear) clear.push(key);
      else if (entry.el.value.trim()) values[key] = entry.el.value.trim();
    } else {
      values[key] = entry.el.value.trim();
    }
  }
  return { values, clear };
}

async function save() {
  let payload;
  try {
    payload = collect();
  } catch (e) {
    setStatus(e.message, "err");
    return;
  }
  btnSave.disabled = true;
  setStatus("Salvando...");
  try {
    const r = await fetch("/api/v1/settings", {
      method: "PUT",
      headers: apiHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify(payload),
    });
    const data = await readJson(r);
    state.payload = data.settings;
    render();
    const warn = data.restart_required && data.restart_required.length > 0;
    setStatus(data.message || "Configurações salvas.", warn ? "warn" : "ok");
  } catch (e) {
    setStatus(e.message, "err");
  } finally {
    btnSave.disabled = false;
  }
}

async function testVoice() {
  btnTestVoice.disabled = true;
  setStatus("Falando uma frase de teste no computador...");
  try {
    const out = state.fields["SEXTA_OUTPUT_DEVICE"];
    const device = out ? out.el.value : undefined;
    const r = await fetch("/api/v1/settings/test-voice", {
      method: "POST",
      headers: apiHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ device }),
    });
    const data = await readJson(r);
    setStatus(data.message || "Voz reproduzida no computador.", "ok");
  } catch (e) {
    setStatus(e.message, "err");
  } finally {
    btnTestVoice.disabled = false;
  }
}

async function testNotify() {
  btnTestNotify.disabled = true;
  setStatus("Enviando notificação de teste...");
  try {
    const r = await fetch("/api/v1/notify", {
      method: "POST",
      headers: apiHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({
        title: "Teste da Sexta-Feira",
        message: "Configurações da Sexta-Feira funcionando, senhor.",
      }),
    });
    const data = await readJson(r);
    setStatus(data.result || "Notificação enviada.", "ok");
  } catch (e) {
    setStatus(e.message, "err");
  } finally {
    btnTestNotify.disabled = false;
  }
}

function saveToken() {
  state.token = tokenInput.value.trim();
  if (state.token) localStorage.setItem("sexta_api_token", state.token);
  else localStorage.removeItem("sexta_api_token");
  load();
}

btnSave.addEventListener("click", save);
btnTestVoice.addEventListener("click", testVoice);
btnTestNotify.addEventListener("click", testNotify);
document.getElementById("tokenSave").addEventListener("click", saveToken);
tokenInput.addEventListener("keydown", (ev) => {
  if (ev.key === "Enter") { ev.preventDefault(); saveToken(); }
});

load();
