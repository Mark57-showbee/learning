"use strict";

/* ---------- DOM ---------- */
const setupScreen = document.getElementById("setupScreen");
const chatContainer = document.getElementById("chatContainer");
const nameInput = document.getElementById("nameInput");
const personaGrid = document.getElementById("personaGrid");
const startBtn = document.getElementById("startBtn");

const messagesEl = document.getElementById("messages");
const inputEl = document.getElementById("input");
const sendBtn = document.getElementById("sendBtn");
const clearBtn = document.getElementById("clearBtn");
const changeBtn = document.getElementById("changeBtn");
const statusEl = document.getElementById("status");
const gfNameEl = document.getElementById("gfName");
const avatarEl = document.getElementById("avatar");

const PERSONA_EMOJI = { "温柔": "🌷", "犀利": "🗡️", "暴躁": "🔥", "害羞": "😳" };

let persona = "温柔";
let name = "小美";
let history = []; // 对话历史，后端无状态，前端每次把完整历史传过去
let isStreaming = false;

marked.setOptions({ gfm: true, breaks: true });

/* ---------- 状态与提示 ---------- */
function setStatus(text, state) {
  statusEl.innerHTML = `<span class="dot"></span>${text}`;
  statusEl.className = "status " + state;
}

/* ---------- 工具 ---------- */
function scrollToBottom() {
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function autoResize() {
  inputEl.style.height = "auto";
  inputEl.style.height = Math.min(inputEl.scrollHeight, 160) + "px";
}

/* ---------- 渲染 ---------- */
function renderMarkdown(el, md) {
  const html = DOMPurify.sanitize(marked.parse(md));
  el.innerHTML = html;
  el.querySelectorAll("pre code").forEach((block) => hljs.highlightElement(block));
}

function createBubble(role) {
  const wrap = document.createElement("div");
  wrap.className = "message " + role;

  const bubble = document.createElement("div");
  bubble.className = "bubble";

  const text = document.createElement("div");
  text.className = "bubble-text";

  bubble.appendChild(text);
  wrap.appendChild(bubble);
  messagesEl.appendChild(wrap);
  scrollToBottom();
  return { wrap, bubble, text };
}

function addUserMessage(content) {
  history.push({ role: "user", content });
  const { text } = createBubble("user");
  text.textContent = content;
}

function addWelcome() {
  const { text } = createBubble("assistant");
  renderMarkdown(
    text,
    `嗨，我是 ${name}～ 以后就是你的 ${persona} 女友啦，请多指教 💕\n\n今天过得怎么样？`
  );
}

/* ---------- 发送 ---------- */
async function send() {
  const content = inputEl.value.trim();
  if (!content || isStreaming) return;

  addUserMessage(content);
  inputEl.value = "";
  autoResize();

  const { bubble, text } = createBubble("assistant");
  bubble.classList.add("streaming");
  setBusy(true);

  let full = "";

  try {
    const resp = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ messages: history, persona, name }),
    });

    if (!resp.ok) {
      throw new Error("后端返回 " + resp.status);
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      let idx;
      while ((idx = buffer.indexOf("\n")) !== -1) {
        const line = buffer.slice(0, idx).trim();
        buffer = buffer.slice(idx + 1);
        if (!line.startsWith("data:")) continue;

        const data = line.slice(5).trim();
        if (data === "[DONE]") {
          break;
        }
        try {
          const json = JSON.parse(data);
          if (json.error) {
            full = "⚠️ " + json.error;
            break;
          }
          const delta = json.choices && json.choices[0] &&
            json.choices[0].delta && json.choices[0].delta.content;
          if (delta) {
            full += delta;
            text.textContent = full; // 流式逐字显示原始文本
            scrollToBottom();
          }
        } catch (e) {
          /* 忽略无法解析的行 */
        }
      }
    }

    bubble.classList.remove("streaming");

    if (full) {
      history.push({ role: "assistant", content: full });
      renderMarkdown(text, full); // 完成后渲染 Markdown
    } else {
      text.textContent = "（未收到回复）";
    }
  } catch (err) {
    bubble.classList.remove("streaming");
    text.textContent = "⚠️ 请求失败：" + err.message;
    setStatus("离线", "offline");
  } finally {
    setBusy(false);
    scrollToBottom();
    inputEl.focus();
  }
}

function setBusy(busy) {
  isStreaming = busy;
  sendBtn.disabled = busy;
}

/* ---------- 清空对话 ---------- */
function clearChat() {
  history = [];
  messagesEl.innerHTML = "";
  addWelcome();
  inputEl.focus();
}

/* ---------- 选择女友 ---------- */
personaGrid.querySelectorAll(".persona-card").forEach((card) => {
  card.addEventListener("click", () => {
    personaGrid.querySelectorAll(".persona-card").forEach((c) => c.classList.remove("active"));
    card.classList.add("active");
    persona = card.dataset.persona;
  });
});

function startChat() {
  name = nameInput.value.trim() || "小美";
  persona = personaGrid.querySelector(".persona-card.active").dataset.persona;

  setupScreen.classList.add("hidden");
  chatContainer.classList.remove("hidden");

  gfNameEl.textContent = name;
  avatarEl.textContent = PERSONA_EMOJI[persona] || "💖";

  clearChat();
  initHealth();
}

function goToSetup() {
  setupScreen.classList.remove("hidden");
  chatContainer.classList.add("hidden");
}

/* ---------- 健康检查（使用 axios） ---------- */
function initHealth() {
  axios
    .get("/api/health")
    .then((r) => {
      if (r.data && r.data.status === "ok") {
        setStatus("在线 · " + (r.data.model || ""), "online");
      } else {
        setStatus("在线", "online");
      }
    })
    .catch(() => setStatus("离线", "offline"));
}

/* ---------- 事件绑定 ---------- */
startBtn.addEventListener("click", startChat);
changeBtn.addEventListener("click", goToSetup);
sendBtn.addEventListener("click", send);
clearBtn.addEventListener("click", clearChat);

inputEl.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    send();
  }
});

inputEl.addEventListener("input", autoResize);
