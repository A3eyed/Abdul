const messagesEl = document.getElementById("messages");
const inputEl = document.getElementById("input");
const formEl = document.getElementById("composer");
const statusEl = document.getElementById("status");
const sessionId = localStorage.getItem("abdul_session") || "web";
localStorage.setItem("abdul_session", sessionId);

function addBubble(text, who) {
  const div = document.createElement("div");
  div.className = `bubble ${who}`;
  div.textContent = text;
  messagesEl.appendChild(div);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

async function checkHealth() {
  try {
    const r = await fetch("/health");
    const data = await r.json();
    statusEl.textContent = `${data.provider} · ${data.model} · ${data.status}`;
    statusEl.className = data.status === "ok" ? "ok" : "err";
  } catch {
    statusEl.textContent = "offline";
    statusEl.className = "err";
  }
}

async function loadHistory() {
  try {
    const r = await fetch(`/sessions/${sessionId}`);
    const data = await r.json();
    const history = data.messages || [];
    if (history.length) {
      messagesEl.innerHTML = "";
    }
    for (const msg of history) {
      addBubble(msg.content, msg.role === "user" ? "user" : "abdul");
    }
  } catch {
    /* first visit */
  }
}

formEl.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = inputEl.value.trim();
  if (!text) return;
  inputEl.value = "";
  addBubble(text, "user");
  const button = formEl.querySelector("button");
  button.disabled = true;
  try {
    const r = await fetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text, session_id: sessionId }),
    });
    const data = await r.json();
    addBubble(data.reply || JSON.stringify(data), "abdul");
  } catch (err) {
    addBubble(`Could not reach Abdul: ${err}`, "abdul");
  } finally {
    button.disabled = false;
    inputEl.focus();
  }
});

inputEl.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    formEl.requestSubmit();
  }
});

addBubble("Abdul is ready. Ask a question, store a memory, or request a tool.", "abdul");
loadHistory();
checkHealth();
setInterval(checkHealth, 15000);
