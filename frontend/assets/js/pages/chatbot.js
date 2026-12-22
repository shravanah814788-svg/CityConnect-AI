window.CC.initAppShell("chatbot", "AI City Assistant");

let currentSessionId = new URLSearchParams(location.search).get("session")
  ? parseInt(new URLSearchParams(location.search).get("session"), 10)
  : null;
let userCoords = window.CCMap.getCachedGPS();

function appendBubble(sender, text, allowCopy = false) {
  const container = document.getElementById("chatMessages");
  const div = document.createElement("div");
  div.className = `bubble ${sender === "user" ? "bubble-user" : "bubble-ai"}`;
  div.textContent = text;
  if (allowCopy && sender === "assistant") {
    const actions = document.createElement("div");
    actions.style.cssText = "margin-top:8px; display:flex; gap:6px;";
    const copyBtn = document.createElement("button");
    copyBtn.className = "btn btn-sm";
    copyBtn.textContent = "📋 Copy";
    copyBtn.onclick = () => {
      navigator.clipboard?.writeText(text);
      window.CC.showToast("Copied", "AI response copied to clipboard.");
    };
    const speakBtn = document.createElement("button");
    speakBtn.className = "btn btn-sm";
    speakBtn.textContent = "🔊 Read Aloud";
    speakBtn.onclick = () => window.CCVoice.speak(text);
    actions.appendChild(copyBtn);
    actions.appendChild(speakBtn);
    div.appendChild(actions);
  }
  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
  return div;
}

async function loadSessions() {
  if (!window.CC.getToken()) {
    document.getElementById("chatSessionsList").innerHTML = `<div class="muted">Sign in to save conversation history. <a href="/login.html" style="color:var(--primary)">Sign In →</a></div>`;
    return;
  }
  const sessions = await window.CC.apiFetch("/api/chat/sessions");
  const el = document.getElementById("chatSessionsList");
  if (!sessions.length) {
    el.innerHTML = `<div class="muted">No saved conversations yet.</div>`;
    return;
  }
  el.innerHTML = sessions
    .map(
      (s) => `
      <button class="nav-link ${s.id === currentSessionId ? "active" : ""}" style="text-align:left; border:none; background:transparent; cursor:pointer; width:100%;" onclick="openSession(${s.id})">
        <span>💬</span>
        <span style="overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${window.CC.escapeHtml(s.title)}</span>
      </button>`
    )
    .join("");
}

window.openSession = async function (sessionId) {
  currentSessionId = sessionId;
  const data = await window.CC.apiFetch(`/api/chat/sessions/${sessionId}/messages`);
  const box = document.getElementById("chatMessages");
  box.innerHTML = "";
  data.messages.forEach((m) => appendBubble(m.sender, m.content, m.sender === "assistant"));
  await loadSessions();
};

async function sendPrompt(text) {
  if (!window.CC.getToken()) {
    window.CC.showToast("Sign In Required", "Please sign in to chat with CityConnect AI and persist history.");
    location.href = "/login.html";
    return;
  }
  appendBubble("user", text, false);
  const typing = appendBubble("assistant", "CityConnect AI is checking verified city data...", false);
  const btn = document.getElementById("chatSendBtn");
  btn.disabled = true;

  try {
    const res = await window.CC.apiFetch("/api/chat/send", {
      method: "POST",
      body: JSON.stringify({
        message: text,
        session_id: currentSessionId,
        language: localStorage.getItem("cc_lang") || "en",
        latitude: userCoords ? userCoords.lat : null,
        longitude: userCoords ? userCoords.lng : null,
      }),
    });
    currentSessionId = res.session_id;
    typing.remove();
    appendBubble("assistant", res.assistant_message.content, true);
    document.getElementById("chatAiStatus").textContent = res.ai_configured
      ? `Model: ${res.assistant_message.model_used} • Live buses: ${res.grounding_summary.live_buses}`
      : "GEMINI_API_KEY not set — verified database lookup mode";
    await loadSessions();
  } catch (err) {
    typing.textContent = `Error: ${err.message}`;
  } finally {
    btn.disabled = false;
  }
}

document.getElementById("chatForm").onsubmit = async (e) => {
  e.preventDefault();
  const input = document.getElementById("chatInput");
  const text = input.value.trim();
  if (!text) return;
  input.value = "";
  await sendPrompt(text);
};

document.getElementById("suggestedQuestions").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-q]");
  if (!btn) return;
  sendPrompt(btn.getAttribute("data-q"));
});

document.getElementById("newChatBtn").onclick = () => {
  currentSessionId = null;
  document.getElementById("chatMessages").innerHTML = `<div class="bubble bubble-ai">Started a new conversation. Ask any Smart City question!</div>`;
  loadSessions();
};

document.getElementById("clearChatBtn").onclick = async () => {
  if (!currentSessionId) {
    document.getElementById("chatMessages").innerHTML = `<div class="bubble bubble-ai">Conversation cleared.</div>`;
    return;
  }
  await window.CC.apiFetch(`/api/chat/sessions/${currentSessionId}`, { method: "DELETE" });
  currentSessionId = null;
  document.getElementById("chatMessages").innerHTML = `<div class="bubble bubble-ai">Conversation deleted from history.</div>`;
  await loadSessions();
};

document.getElementById("chatGpsBtn").onclick = async () => {
  try {
    userCoords = await window.CCMap.requestUserGPS();
    window.CC.showToast("GPS Attached", `Using ${userCoords.lat.toFixed(4)}, ${userCoords.lng.toFixed(4)} for nearby answers.`);
  } catch (err) {
    window.CC.showToast("GPS Error", err.message);
  }
};

document.getElementById("chatVoiceInBtn").onclick = () => {
  window.CCVoice.listenOnce({
    onResult: (t) => {
      document.getElementById("chatInput").value = t;
    },
    onError: (err) => window.CC.showToast("Voice Input", err),
  });
};

(async () => {
  await loadSessions();
  if (currentSessionId && window.CC.getToken()) {
    await window.openSession(currentSessionId);
  }
})();
