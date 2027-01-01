import { GideonCore } from "./core.js";

const messagesEl = document.getElementById("messages");
const inputEl = document.getElementById("input");
const formEl = document.getElementById("composer");
const sendEl = document.getElementById("send");
const micEl = document.getElementById("mic");
const statePill = document.getElementById("state-pill");
const coreStateEl = document.getElementById("core-state");
const coreLineEl = document.getElementById("core-line");
const clockEl = document.getElementById("clock");
const lowPowerEl = document.getElementById("low-power");
const speakEl = document.getElementById("speak-replies");
const memoryList = document.getElementById("memory-list");
const toolList = document.getElementById("tool-list");
const evoList = document.getElementById("evo-list");
const waveEl = document.getElementById("wave");
const voiceHint = document.getElementById("voice-hint");
const canvas = document.getElementById("core");
const fallback = document.getElementById("core-fallback");

const sessionId = localStorage.getItem("abdul_session") || "web";
localStorage.setItem("abdul_session", sessionId);

const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const preview = new URLSearchParams(location.search).get("preview");

let busy = false;
let uiState = "idle";
let assistantBubble = null;
let recognition = null;
let listening = false;
let audioCtx = null;
let analyser = null;
let micStream = null;
let ampTimer = 0;
let speakAmpTimer = 0;

const savedLow = localStorage.getItem("abdul_low_power");
if (savedLow === "1") {
  lowPowerEl.checked = true;
}
if (localStorage.getItem("abdul_speak") === "0") speakEl.checked = false;

const core = new GideonCore(canvas, {
  lowPower: lowPowerEl.checked,
  reducedMotion,
});
if (core.failed) {
  canvas.hidden = true;
  fallback.hidden = false;
} else {
  core.start();
}

function setState(state, line) {
  uiState = state;
  document.body.dataset.state = state;
  statePill.dataset.state = state;
  statePill.textContent = state.toUpperCase();
  const labels = {
    idle: "STANDBY",
    listening: "LISTENING",
    thinking: "THINKING",
    speaking: "SPEAKING",
  };
  coreStateEl.textContent = labels[state] || state.toUpperCase();
  if (line) coreLineEl.textContent = line;
  if (!core.failed) core.applyState(state);
  fallback.dataset.state = state;
}

function addBubble(text, who) {
  const div = document.createElement("div");
  div.className = `bubble ${who}`;
  div.textContent = text;
  messagesEl.appendChild(div);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return div;
}

function renderList(el, items, empty, mapper) {
  el.innerHTML = "";
  if (!items.length) {
    const li = document.createElement("li");
    li.className = "empty";
    li.textContent = empty;
    el.appendChild(li);
    return;
  }
  for (const item of items) {
    const li = document.createElement("li");
    li.innerHTML = mapper(item);
    el.appendChild(li);
  }
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

async function refreshHealth() {
  try {
    const r = await fetch("/health");
    const data = await r.json();
    document.getElementById("st-link").textContent = "online";
    document.getElementById("st-provider").textContent = data.provider || "—";
    document.getElementById("st-model").textContent = data.model || "—";
    const llm = data.llm || {};
    const ollamaOk = data.provider === "ollama" ? Boolean(llm.ok) : llm.ok !== false;
    document.getElementById("st-ollama").textContent =
      data.provider === "ollama" ? (llm.ok ? (llm.model_present === false ? "model missing" : "healthy") : "unreachable") : "n/a";
    document.getElementById("st-health").textContent = data.status || "—";
    document.getElementById("st-health").className = data.status === "ok" ? "ok" : "warn";
    document.getElementById("st-ollama").className = ollamaOk ? "ok" : "warn";
  } catch {
    document.getElementById("st-link").textContent = "offline";
    document.getElementById("st-health").textContent = "offline";
    document.getElementById("st-health").className = "warn";
  }
}

async function refreshMemory() {
  try {
    const r = await fetch("/memory");
    const data = await r.json();
    const facts = data.facts || [];
    renderList(memoryList, facts.slice(0, 12), "No facts stored yet.", (fact) => {
      const key = fact.key ? `<strong>${escapeHtml(fact.key)}</strong> ` : "";
      return `${key}${escapeHtml(fact.value)}`;
    });
  } catch {
    renderList(memoryList, [], "Memory unavailable.", () => "");
  }
}

async function refreshEvolution() {
  try {
    const r = await fetch("/evolution?limit=8");
    const data = await r.json();
    const logs = data.logs || [];
    renderList(evoList, logs, "No self-improvement cycles yet.", (entry) => {
      const status = escapeHtml(entry.status || "cycle");
      const summary = escapeHtml(entry.summary || entry.proposal?.summary || entry.log || "logged");
      return `<strong>${status}</strong> ${summary}`;
    });
  } catch {
    renderList(evoList, [], "Evolution log unavailable.", () => "");
  }
}

function pushTool(entry) {
  if (toolList.querySelector(".empty")) toolList.innerHTML = "";
  const li = document.createElement("li");
  const phase = entry.phase === "start" ? "CALL" : "DONE";
  li.innerHTML = `<strong>${phase} ${escapeHtml(entry.tool)}</strong> ${escapeHtml(JSON.stringify(entry.arguments || {}))}`;
  toolList.prepend(li);
  while (toolList.children.length > 16) toolList.removeChild(toolList.lastChild);
}

async function loadHistory() {
  try {
    const r = await fetch(`/sessions/${sessionId}`);
    const data = await r.json();
    const history = data.messages || [];
    if (!history.length) {
      addBubble("I am Abdul, an interactive artificial consciousness. Ask a question, store a memory, or request a tool.", "abdul");
      return;
    }
    messagesEl.innerHTML = "";
    for (const msg of history) {
      addBubble(msg.content, msg.role === "user" ? "user" : "abdul");
    }
  } catch {
    addBubble("I am Abdul, an interactive artificial consciousness. Ask a question, store a memory, or request a tool.", "abdul");
  }
}

function parseSseChunk(buffer, onEvent) {
  const parts = buffer.split("\n\n");
  const rest = parts.pop();
  for (const block of parts) {
    let event = "message";
    const dataLines = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
    }
    if (!dataLines.length) continue;
    try {
      onEvent(event, JSON.parse(dataLines.join("\n")));
    } catch {
      /* ignore malformed frames */
    }
  }
  return rest;
}

function startSpeakEnvelope() {
  stopSpeakEnvelope();
  speakAmpTimer = window.setInterval(() => {
    const t = performance.now() / 140;
    const amp = 0.18 + Math.abs(Math.sin(t)) * 0.28 + Math.random() * 0.08;
    if (!core.failed) {
      core.setAmplitude(amp);
      core.ping(0.1);
    }
    drawWave(amp);
  }, 80);
}

function stopSpeakEnvelope() {
  if (speakAmpTimer) window.clearInterval(speakAmpTimer);
  speakAmpTimer = 0;
  if (!core.failed) core.setAmplitude(0);
  drawWave(0);
}

function speakReply(text) {
  if (!speakEl.checked || !window.speechSynthesis || !text) {
    setState("idle", "Ready.");
    return;
  }
  window.speechSynthesis.cancel();
  const utter = new SpeechSynthesisUtterance(text);
  utter.rate = 1.02;
  utter.pitch = 1.05;
  const voices = window.speechSynthesis.getVoices();
  const preferred = voices.find((v) => /en(-|_)?(GB|US)/i.test(v.lang) && /female|woman|samantha|zira|susan/i.test(v.name))
    || voices.find((v) => /^en/i.test(v.lang));
  if (preferred) utter.voice = preferred;
  utter.onstart = () => {
    setState("speaking", "Speaking.");
    startSpeakEnvelope();
  };
  utter.onend = () => {
    stopSpeakEnvelope();
    setState("idle", "Ready.");
  };
  utter.onerror = () => {
    stopSpeakEnvelope();
    setState("idle", "Ready.");
  };
  window.speechSynthesis.speak(utter);
}

function drawWave(amp) {
  const bars = 18;
  let html = "";
  for (let i = 0; i < bars; i += 1) {
    const h = 8 + Math.round((Math.sin(i * 0.7 + performance.now() / 180) * 0.5 + 0.5) * amp * 28);
    html += `<span style="height:${h}px"></span>`;
  }
  waveEl.innerHTML = html;
}

async function ensureMicAnalyser() {
  if (analyser || !navigator.mediaDevices?.getUserMedia) return;
  try {
    micStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    audioCtx = new (window.AudioContext || window.webkitAudioContext)();
    const source = audioCtx.createMediaStreamSource(micStream);
    analyser = audioCtx.createAnalyser();
    analyser.fftSize = 256;
    source.connect(analyser);
  } catch {
    analyser = null;
  }
}

function currentMicAmplitude() {
  if (!analyser) return 0.15 + Math.random() * 0.1;
  const data = new Uint8Array(analyser.frequencyBinCount);
  analyser.getByteTimeDomainData(data);
  let sum = 0;
  for (const value of data) {
    const v = (value - 128) / 128;
    sum += v * v;
  }
  return Math.min(1, Math.sqrt(sum / data.length) * 4);
}

function startListenMeter() {
  stopListenMeter();
  ampTimer = window.setInterval(() => {
    const amp = currentMicAmplitude();
    if (!core.failed) core.setAmplitude(amp);
    drawWave(amp);
  }, 70);
}

function stopListenMeter() {
  if (ampTimer) window.clearInterval(ampTimer);
  ampTimer = 0;
}

async function sendMessage(text) {
  const message = (text || "").trim();
  if (!message || busy) return;
  busy = true;
  sendEl.disabled = true;
  addBubble(message, "user");
  assistantBubble = addBubble("", "abdul");
  setState("thinking", "Processing.");
  if (!core.failed) core.ping(0.5);

  try {
    const response = await fetch("/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, session_id: sessionId }),
    });
    if (!response.ok || !response.body) {
      throw new Error(`HTTP ${response.status}`);
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let reply = "";
    let finished = false;
    let streamError = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      buffer = parseSseChunk(buffer, (event, data) => {
        if (event === "status" && data.state) {
          setState(data.state, data.detail || (data.state === "thinking" ? "Processing." : "Responding."));
        } else if (event === "pulse") {
          if (!core.failed) core.ping(0.22);
        } else if (event === "token") {
          reply += data.text || "";
          assistantBubble.textContent = reply;
          messagesEl.scrollTop = messagesEl.scrollHeight;
          if (!core.failed) core.ping(0.28);
        } else if (event === "tool") {
          pushTool(data);
        } else if (event === "done") {
          finished = true;
          reply = data.reply || reply;
          assistantBubble.textContent = reply;
        } else if (event === "error") {
          streamError = data.message || "stream error";
        }
      });
    }
    if (streamError) throw new Error(streamError);
    if (!finished && !reply) {
      const fallbackChat = await fetch("/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message, session_id: sessionId }),
      });
      const data = await fallbackChat.json();
      reply = data.reply || JSON.stringify(data);
      assistantBubble.textContent = reply;
      for (const step of data.tools || []) pushTool({ phase: "result", ...step });
    }
    refreshMemory();
    speakReply(reply);
    if (!speakEl.checked || !window.speechSynthesis) setState("idle", "Ready.");
  } catch (err) {
    assistantBubble.textContent = `Could not reach Abdul: ${err}`;
    setState("idle", "Link error.");
  } finally {
    busy = false;
    sendEl.disabled = false;
    inputEl.focus();
  }
}

function setupVoice() {
  if (!SpeechRecognition) {
    micEl.disabled = true;
    voiceHint.textContent = "Speech recognition is not available in this browser. Type to talk with Abdul.";
    return;
  }
  recognition = new SpeechRecognition();
  recognition.lang = "en-US";
  recognition.interimResults = true;
  recognition.continuous = false;
  recognition.onresult = (event) => {
    let transcript = "";
    for (const result of event.results) transcript += result[0].transcript;
    inputEl.value = transcript;
    if (event.results[event.results.length - 1].isFinal) {
      const text = transcript.trim();
      inputEl.value = "";
      sendMessage(text);
    }
  };
  recognition.onerror = () => {
    stopListening();
    voiceHint.textContent = "Microphone input failed. You can keep typing.";
  };
  recognition.onend = () => stopListening();
}

async function startListening() {
  if (!recognition || busy || listening) return;
  listening = true;
  micEl.classList.add("hot");
  micEl.setAttribute("aria-pressed", "true");
  setState("listening", "Listening.");
  await ensureMicAnalyser();
  startListenMeter();
  try {
    recognition.start();
  } catch {
    stopListening();
  }
}

function stopListening() {
  listening = false;
  micEl.classList.remove("hot");
  micEl.setAttribute("aria-pressed", "false");
  stopListenMeter();
  if (!core.failed) core.setAmplitude(0);
  drawWave(0);
  if (uiState === "listening") setState("idle", "Ready.");
  try {
    recognition?.stop();
  } catch {
    /* already stopped */
  }
}

formEl.addEventListener("submit", (event) => {
  event.preventDefault();
  const text = inputEl.value;
  inputEl.value = "";
  sendMessage(text);
});

inputEl.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    formEl.requestSubmit();
  }
});

micEl.addEventListener("mousedown", (event) => {
  event.preventDefault();
  startListening();
});
micEl.addEventListener("mouseup", () => stopListening());
micEl.addEventListener("mouseleave", () => {
  if (listening) stopListening();
});
micEl.addEventListener("touchstart", (event) => {
  event.preventDefault();
  startListening();
}, { passive: false });
micEl.addEventListener("touchend", () => stopListening());

window.addEventListener("keydown", (event) => {
  if (event.code === "Space" && event.ctrlKey) {
    event.preventDefault();
    startListening();
  }
  if (event.key === "/" && document.activeElement !== inputEl) {
    event.preventDefault();
    inputEl.focus();
  }
});
window.addEventListener("keyup", (event) => {
  if (event.code === "Space" && listening) stopListening();
});

if (lowPowerEl.checked) document.body.classList.add("low-power");
lowPowerEl.addEventListener("change", () => {
  localStorage.setItem("abdul_low_power", lowPowerEl.checked ? "1" : "0");
  location.reload();
});
speakEl.addEventListener("change", () => {
  localStorage.setItem("abdul_speak", speakEl.checked ? "1" : "0");
  if (!speakEl.checked) window.speechSynthesis?.cancel();
});

window.addEventListener("resize", () => {
  if (!core.failed) core.resize();
});

function tickClock() {
  clockEl.textContent = new Date().toLocaleTimeString();
}

setState("idle");
setupVoice();
loadHistory();
refreshHealth();
refreshMemory();
refreshEvolution();
tickClock();
setInterval(tickClock, 1000);
setInterval(refreshHealth, 8000);
setInterval(refreshMemory, 12000);
setInterval(refreshEvolution, 20000);
drawWave(0.05);

if (preview && ["idle", "listening", "thinking", "speaking"].includes(preview)) {
  setState(preview, preview === "idle" ? "Ready." : `${preview[0].toUpperCase()}${preview.slice(1)}.`);
  if (preview === "speaking") startSpeakEnvelope();
  if (preview === "listening") startListenMeter();
  if (preview === "thinking" && !core.failed) {
    window.setInterval(() => core.ping(0.18), 500);
  }
}
