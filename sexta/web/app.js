// Interface da Sexta-Feira: escuta em pt-BR pelo navegador, manda ao servidor e fala a resposta.
const orb = document.getElementById("orb");
const stateEl = document.getElementById("state");
const log = document.getElementById("log");
const form = document.getElementById("form");
const input = document.getElementById("text");
const micBtn = document.getElementById("mic");

const session = localStorage.getItem("sexta_session") || crypto.randomUUID();
localStorage.setItem("sexta_session", session);

const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;
let listening = false;
let busy = false;

function addMsg(role, text) {
  const el = document.createElement("div");
  el.className = "msg " + role;
  el.textContent = text;
  log.appendChild(el);
  log.scrollTop = log.scrollHeight;
}

function setOrb(mode, label) {
  orb.className = mode || "";
  stateEl.textContent = label || "";
}

async function speak(text) {
  try {
    setOrb("speaking", "Falando...");
    const r = await fetch("/tts?text=" + encodeURIComponent(text));
    if (!r.ok) throw new Error("tts " + r.status);
    const blob = await r.blob();
    const audio = new Audio(URL.createObjectURL(blob));
    audio.onended = () => setOrb("", "Clique na orbe ou aperte o microfone para falar");
    await audio.play();
  } catch (e) {
    console.warn("voz falhou:", e);
    setOrb("", "");
  }
}

async function send(text) {
  if (!text.trim() || busy) return;
  busy = true;
  addMsg("user", text);
  setOrb("thinking", "Pensando...");
  try {
    const r = await fetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, session }),
    });
    const data = await r.json();
    if (!r.ok) throw new Error(data.error || "erro " + r.status);
    addMsg("bot", data.reply);
    await speak(data.reply);
  } catch (e) {
    addMsg("err", "Deu erro: " + e.message);
    setOrb("", "");
  } finally {
    busy = false;
  }
}

form.addEventListener("submit", (ev) => {
  ev.preventDefault();
  const text = input.value;
  input.value = "";
  send(text);
});

// ---- microfone ----
if (SR) {
  recognition = new SR();
  recognition.lang = "pt-BR";
  recognition.interimResults = false;
  recognition.continuous = false;

  recognition.onresult = (ev) => {
    const text = ev.results[0][0].transcript;
    send(text);
  };
  recognition.onend = () => {
    listening = false;
    micBtn.classList.remove("on");
    if (orb.classList.contains("listening")) setOrb("", "");
  };
  recognition.onerror = (ev) => {
    if (ev.error !== "aborted") addMsg("err", "Microfone: " + ev.error);
  };

  const toggleMic = () => {
    if (listening) { recognition.abort(); return; }
    if (busy) return;
    listening = true;
    micBtn.classList.add("on");
    setOrb("listening", "Ouvindo...");
    recognition.start();
  };
  micBtn.addEventListener("click", toggleMic);
  orb.addEventListener("click", toggleMic);
} else {
  micBtn.disabled = true;
  micBtn.title = "Este navegador nao suporta microfone (use o Chrome ou Edge)";
  orb.addEventListener("click", () => input.focus());
  setOrb("", "Navegador sem microfone - use Chrome/Edge, ou escreva");
}

// ---- PWA ----
if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  });
}
