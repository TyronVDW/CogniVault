/* CogniVault — Frontend Client */

const $ = (id) => document.getElementById(id);

// ── State ──────────────────────────────────────────────────────────
const state = {
  currentProjectId: localStorage.getItem("cv_project_id"),
  currentThreadId: localStorage.getItem("cv_thread_id"),
  projects: [],
  threads: [],
  files: [],
  isStreaming: false,
  sessionCost: 0,
};

// Provider display names
const PROVIDER_DISPLAY = {
  openai: "ChatGPT",
  anthropic: "Claude",
  xai: "Grok",
};

function persist() {
  if (state.currentProjectId) localStorage.setItem("cv_project_id", state.currentProjectId);
  else localStorage.removeItem("cv_project_id");
  if (state.currentThreadId) localStorage.setItem("cv_thread_id", state.currentThreadId);
  else localStorage.removeItem("cv_thread_id");
}

// ── API helpers ────────────────────────────────────────────────────
async function api(path, opts = {}) {
  const res = await fetch(`/api${path}`, opts);
  if (!res.ok) throw new Error(`API error ${res.status}`);
  return res.json();
}

// ── Projects ───────────────────────────────────────────────────────
async function loadProjects() {
  state.projects = await api("/projects");
  renderProjectList();
  if (state.currentProjectId) {
    await loadThreads(state.currentProjectId);
  } else if (state.projects.length > 0) {
    await selectProject(state.projects[0].id);
  }
}

function renderProjectList() {
  const el = $("project-list");
  el.innerHTML = state.projects.map(p => `
    <div class="px-3.5 py-2.5 rounded-lg cursor-pointer text-[18px] truncate transition-colors
                ${p.id === state.currentProjectId
                  ? 'bg-accent-subtle text-accent font-medium'
                  : 'text-cv-text-secondary hover:bg-cv-hover hover:text-cv-text'}"
         data-project-id="${p.id}">
      ${esc(p.name)} <span class="text-sm text-cv-muted ml-1.5">${p.thread_count}</span>
    </div>
  `).join("");
  el.querySelectorAll("[data-project-id]").forEach(div => {
    div.onclick = () => selectProject(div.dataset.projectId);
  });
}

async function selectProject(id) {
  state.currentProjectId = id;
  state.currentThreadId = null;
  persist();
  renderProjectList();
  await loadThreads(id);
  clearChat();
}

async function createProject() {
  const name = prompt("Project name:");
  if (!name) return;
  const p = await api("/projects", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
  state.projects.unshift(p);
  await selectProject(p.id);
}

// ── Threads ────────────────────────────────────────────────────────
async function loadThreads(projectId) {
  state.threads = await api(`/projects/${projectId}/threads`);
  renderThreadList();
  if (state.currentThreadId) {
    const exists = state.threads.some(t => t.id === state.currentThreadId);
    if (exists) await selectThread(state.currentThreadId);
    else { state.currentThreadId = null; persist(); }
  }
}

function renderThreadList() {
  const el = $("thread-list");
  if (!state.threads.length) {
    el.innerHTML = '<div class="text-sm text-cv-muted py-4 text-center">No chats yet</div>';
    return;
  }
  el.innerHTML = state.threads.map(t => `
    <div class="px-3.5 py-3 rounded-lg cursor-pointer transition-colors
                ${t.id === state.currentThreadId
                  ? 'bg-cv-active text-cv-text'
                  : 'text-cv-text-secondary hover:bg-cv-hover hover:text-cv-text'}"
         data-thread-id="${t.id}">
      <div class="text-[18px] truncate leading-snug">${esc(t.title || "Untitled")}</div>
      <div class="text-sm text-cv-muted mt-0.5">${t.message_count} messages</div>
    </div>
  `).join("");
  el.querySelectorAll("[data-thread-id]").forEach(div => {
    div.onclick = () => selectThread(div.dataset.threadId);
  });
}

async function selectThread(id) {
  state.currentThreadId = id;
  persist();
  renderThreadList();
  if (window.innerWidth < 768) toggleSidebar(true);
  const detail = await api(`/threads/${id}`);
  $("memory-mode").value = detail.memory_mode;
  renderThreadHistory(detail);
}

async function createThread() {
  if (!state.currentProjectId) {
    alert("Select or create a project first.");
    return;
  }
  const t = await api(`/projects/${state.currentProjectId}/threads`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title: "", memory_mode: $("memory-mode").value }),
  });
  state.threads.unshift(t);
  state.currentThreadId = t.id;
  persist();
  renderThreadList();
  clearChat();
}

// ── Chat rendering ─────────────────────────────────────────────────
function getMessageContainer() {
  let container = $("messages").querySelector(".msg-container");
  if (!container) {
    container = document.createElement("div");
    container.className = "msg-container max-w-4xl mx-auto px-5 sm:px-8 py-10 space-y-7";
    $("messages").appendChild(container);
  }
  return container;
}

function clearChat() {
  $("messages").innerHTML = "";
  $("provider-cards").innerHTML = "";
  $("evidence-panel").innerHTML = "";
}

function renderThreadHistory(detail) {
  clearChat();
  const welcome = $("welcome");
  if (welcome) welcome.remove();
  for (const msg of detail.messages) {
    if (msg.role === "user") {
      appendUserBubble(msg.content);
    } else if (msg.role === "assistant") {
      if (msg.refined_run) {
        try {
          const refined = JSON.parse(msg.refined_run.refined_json);
          const bubble = createAssistantBubble(msg.id);
          for (const block of refined.content_blocks || []) {
            renderContentBlock(block, bubble);
          }
          if (refined.citations?.length) renderCitations(refined.citations, bubble);
        } catch {
          const bubble = createAssistantBubble(msg.id);
          appendMarkdown(msg.content, bubble);
        }
      } else {
        const bubble = createAssistantBubble(msg.id);
        appendMarkdown(msg.content, bubble);
      }
    }
  }
  scrollToBottom();
}

// ── Copy button ────────────────────────────────────────────────────
function makeCopyBtn(getText) {
  const btn = document.createElement("button");
  btn.className = "absolute top-2 right-2 z-10 bg-tertiary border border-cv-border rounded-md px-2 py-1 text-[14px] text-cv-muted flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity hover:bg-cv-active hover:text-cv-text-secondary cursor-pointer";
  btn.title = "Copy";
  btn.innerHTML = `<svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z"/></svg><span>Copy</span>`;
  btn.onclick = async (e) => {
    e.stopPropagation();
    try {
      await navigator.clipboard.writeText(getText());
      btn.classList.add("!text-emerald-400", "!border-emerald-400/30");
      btn.querySelector("span").textContent = "Copied!";
      setTimeout(() => {
        btn.classList.remove("!text-emerald-400", "!border-emerald-400/30");
        btn.querySelector("span").textContent = "Copy";
      }, 1500);
    } catch {}
  };
  return btn;
}

function appendUserBubble(text) {
  const container = getMessageContainer();
  const div = document.createElement("div");
  div.className = "flex justify-end msg-enter";
  const wrapper = document.createElement("div");
  wrapper.className = "relative group max-w-[85%] sm:max-w-3xl";
  wrapper.innerHTML = `<div class="bg-accent-subtle border border-accent-border rounded-2xl rounded-br-sm px-6 py-4 text-base text-cv-text whitespace-pre-wrap break-words leading-relaxed">${esc(text)}</div>`;
  wrapper.appendChild(makeCopyBtn(() => text));
  div.appendChild(wrapper);
  container.appendChild(div);
  scrollToBottom();
}

function createAssistantBubble(messageId) {
  const container = getMessageContainer();
  const div = document.createElement("div");
  div.className = "flex justify-start msg-enter";
  const wrapper = document.createElement("div");
  wrapper.className = "relative group w-full";
  const bubble = document.createElement("div");
  bubble.className = "bg-secondary border border-cv-border rounded-2xl rounded-bl-sm px-6 py-5 text-base text-cv-text leading-[1.7] space-y-4";
  wrapper.appendChild(bubble);
  wrapper.appendChild(makeCopyBtn(() => bubble.innerText));

  // "View All Responses" button
  const viewBtn = document.createElement("button");
  viewBtn.className = "mt-2 text-sm text-cv-muted hover:text-accent transition-colors cursor-pointer flex items-center gap-1.5";
  viewBtn.innerHTML = `<svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"/><path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z"/></svg><span>View All Responses</span>`;
  if (messageId) {
    viewBtn.dataset.messageId = messageId;
  } else {
    viewBtn.style.display = "none";
  }
  viewBtn.onclick = () => openResponsesModal(viewBtn.dataset.messageId);
  wrapper.appendChild(viewBtn);
  wrapper._viewBtn = viewBtn;

  div.appendChild(wrapper);
  container.appendChild(div);
  scrollToBottom();
  return bubble;
}

// ── Content block rendering ────────────────────────────────────────
function renderContentBlock(block, bubble) {
  if (block.type === "markdown") appendMarkdown(block.content, bubble);
  else if (block.type === "code") appendCode(block.content, block.language, bubble);
  else if (block.type === "json") appendCode(block.content, "json", bubble);
  else if (block.type === "table") appendMarkdown(block.content, bubble);
  else if (block.type === "callout") appendCallout(block.content, block.title, bubble);
  else if (block.type === "image_group") appendImageGroup(block.images, block.title, bubble);
}

function appendImageGroup(images, title, container) {
  if (!images || !images.length) return;
  const wrapper = document.createElement("div");
  wrapper.className = "my-4";
  if (title) {
    wrapper.innerHTML = `<div class="text-sm font-semibold text-cv-text mb-3 uppercase tracking-wider">${esc(title)}</div>`;
  }
  const cols = images.length === 1 ? "grid-cols-1" : "grid-cols-1 sm:grid-cols-2";
  const grid = document.createElement("div");
  grid.className = `grid ${cols} gap-4`;
  for (const img of images) {
    const displayName = PROVIDER_DISPLAY[img.provider] || img.provider;
    const card = document.createElement("div");
    card.className = "relative group rounded-xl overflow-hidden border border-cv-border bg-primary";
    const imgEl = document.createElement("img");
    imgEl.src = img.url;
    imgEl.alt = img.alt || displayName;
    imgEl.loading = "lazy";
    imgEl.className = "w-full h-auto cursor-pointer hover:opacity-90 transition-opacity";
    imgEl.onclick = () => window.open(img.url, "_blank");
    imgEl.onerror = () => {
      imgEl.replaceWith(Object.assign(document.createElement("div"), {
        className: "flex items-center justify-center h-48 text-cv-muted text-sm",
        textContent: "Image failed to load",
      }));
    };
    card.appendChild(imgEl);
    const badge = document.createElement("div");
    badge.className = "absolute bottom-0 left-0 right-0 bg-gradient-to-t from-black/80 to-transparent px-3 py-2.5 flex items-center justify-between";
    badge.innerHTML = `<span class="text-xs text-white/90 font-medium">${esc(displayName)}</span><span class="text-xs text-white/60">${esc(img.model || "")}</span>`;
    card.appendChild(badge);
    grid.appendChild(card);
  }
  wrapper.appendChild(grid);
  container.appendChild(wrapper);
}

function appendMarkdown(md, container) {
  const div = document.createElement("div");
  div.className = "prose";
  div.innerHTML = marked.parse(md || "");
  container.appendChild(div);
  div.querySelectorAll("pre code").forEach(el => hljs.highlightElement(el));
}

function appendCode(code, lang, container) {
  const wrapper = document.createElement("div");
  wrapper.className = "rounded-xl overflow-hidden border border-cv-border bg-[#0d0d0d] my-3";
  if (lang) {
    wrapper.innerHTML = `<div class="flex items-center px-3.5 py-2 bg-tertiary border-b border-cv-border text-xs text-cv-muted font-mono">${esc(lang)}</div>`;
  }
  const pre = document.createElement("pre");
  pre.className = "p-4 overflow-x-auto m-0 bg-transparent";
  const codeEl = document.createElement("code");
  codeEl.className = `language-${lang || "plaintext"} font-mono text-sm leading-relaxed`;
  codeEl.textContent = code;
  pre.appendChild(codeEl);
  wrapper.appendChild(pre);
  container.appendChild(wrapper);
  hljs.highlightElement(codeEl);
}

function appendCallout(content, title, container) {
  const div = document.createElement("div");
  const isError = title && title.toLowerCase().includes("error");
  div.className = `border-l-[3px] rounded-r-lg p-4 ${isError ? 'border-red-400 bg-red-400/[0.06]' : 'border-accent bg-accent-subtle'}`;
  div.innerHTML = `${title ? `<div class="font-semibold text-cv-text text-[18px] mb-1.5">${esc(title)}</div>` : ""}
    <div class="text-[18px] text-cv-text-secondary leading-relaxed">${esc(content)}</div>`;
  container.appendChild(div);
}

// ── Citation rendering ─────────────────────────────────────────────
function renderCitations(citations, container) {
  if (!citations.length) return;
  const div = document.createElement("div");
  div.className = "mt-4 pt-4 border-t border-cv-border";
  div.innerHTML = `<div class="text-xs font-semibold text-cv-muted uppercase tracking-wider mb-3">Sources & Citations</div>` +
    citations.map(c => `
      <div class="mb-3 text-[18px]">
        <div class="flex items-start gap-2.5">
          <span class="confidence-${c.confidence} text-xs shrink-0 mt-0.5">[${c.confidence}]</span>
          <span class="text-cv-text-secondary leading-relaxed">${esc(c.claim)}</span>
        </div>
        <div class="text-cv-muted ml-6 mt-1.5">${c.supports.map(s => `<code class="text-accent text-sm bg-accent-subtle px-2 py-0.5 rounded">${esc(s)}</code>`).join("  ")}</div>
      </div>
    `).join("");
  container.appendChild(div);
}

// ── SSE Chat Submission ────────────────────────────────────────────
async function sendMessage() {
  const input = $("message-input");
  const message = input.value.trim();
  if (!message || state.isStreaming) return;
  if (!state.currentProjectId) {
    alert("Create or select a project first.");
    return;
  }

  state.isStreaming = true;
  $("send-btn").disabled = true;
  input.value = "";

  const welcome = $("messages").querySelector("#welcome");
  if (welcome) welcome.remove();

  appendUserBubble(message);

  const form = new FormData();
  form.append("message", message);
  if (state.currentProjectId) form.append("project_id", state.currentProjectId);
  if (state.currentThreadId) form.append("thread_id", state.currentThreadId);
  state.files.forEach(f => form.append("files", f));
  state.files = [];
  $("file-preview").classList.add("hidden");
  $("file-preview").innerHTML = "";

  const bubble = createAssistantBubble();
  const providerCards = $("provider-cards");
  providerCards.innerHTML = "";
  $("evidence-panel").innerHTML = "";

  try {
    const response = await fetch("/api/chat", { method: "POST", body: form });
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let currentBlockEl = null;
    let currentBlockType = null;
    let blockText = "";
    let thinkingEl = null;
    let thinkingLineCount = 0;

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const events = parseSSE(buffer);
      buffer = events.remainder;

      for (const evt of events.parsed) {
        switch (evt.event) {
          case "status":
            $("status-indicator").textContent = evt.data.message || "";
            $("status-indicator").classList.remove("hidden");
            break;

          case "consulting": {
            if (!thinkingEl) {
              thinkingEl = document.createElement("div");
              thinkingEl.className = "flex justify-start msg-enter";
              thinkingEl.innerHTML = `<div class="bg-secondary/80 border border-cv-border/50 rounded-2xl rounded-bl-sm px-6 py-5 max-w-xl space-y-3"></div>`;
              getMessageContainer().appendChild(thinkingEl);
            }
            const container = thinkingEl.firstElementChild;
            const line = document.createElement("div");
            line.className = "thinking-line flex items-center gap-3 text-base text-cv-text-secondary";
            line.setAttribute("data-provider", evt.data.provider);
            line.style.animationDelay = `${thinkingLineCount * 0.35}s`;
            line.innerHTML = `
              <span class="thinking-emoji text-2xl">${evt.data.emoji}</span>
              <span>${esc(evt.data.text)}</span>
              <span class="thinking-dots text-accent ml-1"><span>.</span><span>.</span><span>.</span></span>
            `;
            container.appendChild(line);
            thinkingLineCount++;
            scrollToBottom();
            break;
          }

          case "refining": {
            if (thinkingEl) {
              const container = thinkingEl.firstElementChild;
              const hr = document.createElement("div");
              hr.className = "border-t border-cv-border/40 my-1";
              container.appendChild(hr);
              const line = document.createElement("div");
              line.className = "thinking-line flex items-center gap-3 text-base";
              line.style.animationDelay = `${thinkingLineCount * 0.35}s`;
              line.innerHTML = `
                <span class="thinking-emoji text-2xl">${evt.data.emoji}</span>
                <span class="thinking-shimmer font-bold italic text-xl">${esc(evt.data.text)}</span>
              `;
              container.appendChild(line);
              thinkingLineCount++;
              scrollToBottom();
            }
            $("status-indicator").textContent = "Refining...";
            break;
          }

          case "evidence": {
            $("evidence-panel").innerHTML = `<div class="text-sm text-cv-text-secondary">${evt.data.chunks_found} chunks found (${evt.data.scope})</div>`;
            $("provider-panel").classList.remove("hidden");
            break;
          }

          case "provider_done": {
            if (thinkingEl) {
              const line = thinkingEl.querySelector(`[data-provider="${evt.data.provider}"]`);
              if (line) {
                line.classList.add("thinking-done");
                const dots = line.querySelector(".thinking-dots");
                if (dots) dots.remove();
                const badge = document.createElement("span");
                badge.className = evt.data.status === "success"
                  ? "text-emerald-400 text-sm font-semibold ml-1" : "text-red-400 text-sm ml-1";
                badge.textContent = evt.data.status === "success" ? "\u2713" : "\u2717";
                line.appendChild(badge);
                line.style.opacity = "0.5";
              }
            }
            const card = document.createElement("div");
            card.className = "bg-primary border border-cv-border rounded-xl p-4 msg-enter";
            const costStr = evt.data.estimated_cost_usd != null ? `$${evt.data.estimated_cost_usd.toFixed(6)}` : "\u2014";
            card.innerHTML = `
              <div class="flex items-center justify-between mb-1.5">
                <span class="text-[18px] font-medium text-cv-text">${esc(evt.data.provider)}</span>
                <span class="${evt.data.status === 'success' ? 'text-emerald-400' : 'text-red-400'} text-sm font-semibold">${evt.data.status === 'success' ? '\u2713' : '\u2717'}</span>
              </div>
              <div class="text-sm text-cv-muted">${esc(evt.data.model)}</div>
              <div class="text-sm text-cv-muted mt-1.5">${evt.data.latency_ms}ms  |  ${evt.data.token_count} tokens</div>
              ${evt.data.status === "success" ? `
                <div class="text-sm text-cv-muted mt-1">In: ${evt.data.input_tokens}  |  Out: ${evt.data.output_tokens}</div>
                <div class="text-sm font-mono text-emerald-400 mt-1.5">${costStr}</div>
              ` : ""}
              ${evt.data.preview ? `<div class="text-sm text-cv-muted mt-2.5 line-clamp-3 leading-relaxed">${esc(evt.data.preview)}</div>` : ""}
              ${evt.data.error ? `<div class="text-sm text-red-400/80 mt-2.5 leading-relaxed">${esc(evt.data.error)}</div>` : ""}
            `;
            providerCards.appendChild(card);
            break;
          }

          case "content_block_start": {
            if (thinkingEl) {
              thinkingEl.firstElementChild.classList.add("thinking-fade-out");
              const el = thinkingEl;
              setTimeout(() => el.remove(), 400);
              thinkingEl = null;
            }
            currentBlockType = evt.data.type;
            blockText = "";
            if (currentBlockType === "image_group") {
              // Render images immediately — no token streaming needed
              appendImageGroup(evt.data.images || [], evt.data.title, bubble);
              currentBlockEl = null;
              scrollToBottom();
            } else if (currentBlockType === "code" || currentBlockType === "json") {
              const wrapper = document.createElement("div");
              wrapper.className = "rounded-xl overflow-hidden border border-cv-border bg-[#0d0d0d] my-3";
              const lang = evt.data.language || "plaintext";
              if (lang && lang !== "plaintext") {
                wrapper.innerHTML = `<div class="flex items-center px-3.5 py-2 bg-tertiary border-b border-cv-border text-xs text-cv-muted font-mono">${esc(lang)}</div>`;
              }
              const pre = document.createElement("pre");
              pre.className = "p-4 overflow-x-auto m-0 bg-transparent";
              const code = document.createElement("code");
              code.className = `language-${lang} font-mono text-sm leading-relaxed`;
              pre.appendChild(code);
              wrapper.appendChild(pre);
              bubble.appendChild(wrapper);
              currentBlockEl = code;
            } else if (currentBlockType === "callout") {
              const div = document.createElement("div");
              div.className = "border-l-[3px] border-accent bg-accent-subtle rounded-r-lg p-5";
              if (evt.data.title) {
                div.innerHTML = `<div class="font-semibold text-cv-text text-[18px] mb-1.5">${esc(evt.data.title)}</div>`;
              }
              const content = document.createElement("div");
              content.className = "text-[18px] text-cv-text-secondary leading-relaxed";
              div.appendChild(content);
              bubble.appendChild(div);
              currentBlockEl = content;
            } else {
              const div = document.createElement("div");
              div.className = "prose";
              bubble.appendChild(div);
              currentBlockEl = div;
            }
            break;
          }

          case "token": {
            blockText += evt.data.text;
            if (currentBlockEl) {
              if (currentBlockType === "code" || currentBlockType === "json") {
                currentBlockEl.textContent = blockText;
              } else if (currentBlockType === "callout") {
                currentBlockEl.textContent = blockText;
              } else {
                currentBlockEl.innerHTML = marked.parse(blockText);
              }
            }
            scrollToBottom();
            break;
          }

          case "content_block_end": {
            if (currentBlockEl && (currentBlockType === "code" || currentBlockType === "json")) {
              hljs.highlightElement(currentBlockEl);
            }
            if (currentBlockEl && currentBlockType === "markdown") {
              currentBlockEl.querySelectorAll("pre code").forEach(el => hljs.highlightElement(el));
            }
            currentBlockEl = null;
            currentBlockType = null;
            blockText = "";
            break;
          }

          case "refined": {
            const data = evt.data;
            if (data.citations?.length) renderCitations(data.citations, bubble);

            if (data.citations?.length) {
              const chunks = [...new Set(data.citations.flatMap(c => c.supports))];
              $("evidence-panel").innerHTML += chunks.map(c =>
                `<div class="bg-primary border border-cv-border rounded-lg p-2.5 text-[16px] text-cv-text-secondary"><code class="text-accent text-xs">${esc(c)}</code></div>`
              ).join("");
            }
            break;
          }

          case "done": {
            state.currentThreadId = evt.data.thread_id;
            persist();
            $("status-indicator").textContent = "Ready";
            if (evt.data.message_cost_usd != null) {
              state.sessionCost += evt.data.message_cost_usd;
              const costEl = $("session-cost");
              costEl.textContent = `$${state.sessionCost.toFixed(6)}`;
              costEl.classList.remove("hidden");
              $("message-cost-bar").classList.remove("hidden");
              $("message-cost-value").textContent = `$${evt.data.message_cost_usd.toFixed(6)}`;
            }
            // Show "View All Responses" button now that we have message_id
            if (evt.data.message_id) {
              const wrapper = bubble.parentElement;
              if (wrapper?._viewBtn) {
                wrapper._viewBtn.dataset.messageId = evt.data.message_id;
                wrapper._viewBtn.style.display = "";
              }
            }
            if (state.currentProjectId) loadThreads(state.currentProjectId);
            break;
          }

          case "error": {
            appendCallout(evt.data.message || "Unknown error", "Error", bubble);
            break;
          }
        }
      }
    }
  } catch (err) {
    appendCallout(err.message, "Connection Error", bubble);
  }

  state.isStreaming = false;
  $("send-btn").disabled = false;
  scrollToBottom();
}

// ── SSE parser ─────────────────────────────────────────────────────
function parseSSE(buffer) {
  const parsed = [];
  const lines = buffer.split("\n");
  let remainder = "";
  let currentEvent = null;
  let currentData = null;

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (line.startsWith("event: ")) {
      currentEvent = line.slice(7).trim();
    } else if (line.startsWith("data: ")) {
      currentData = line.slice(6);
    } else if (line === "" && currentData !== null) {
      if (currentData === "[DONE]") {
        currentEvent = null;
        currentData = null;
        continue;
      }
      let data;
      try { data = JSON.parse(currentData); } catch { data = currentData; }
      parsed.push({ event: currentEvent || "message", data });
      currentEvent = null;
      currentData = null;
    } else if (i === lines.length - 1 && line !== "") {
      const consumed = lines.slice(0, i).join("\n") + "\n";
      remainder = buffer.slice(consumed.length);
      return { parsed, remainder };
    }
  }

  if (currentEvent !== null || currentData !== null) {
    const lastEventStart = buffer.lastIndexOf("event: ");
    const lastDataStart = buffer.lastIndexOf("data: ");
    const cutoff = Math.min(
      lastEventStart >= 0 ? lastEventStart : buffer.length,
      lastDataStart >= 0 ? lastDataStart : buffer.length
    );
    if (cutoff < buffer.length && cutoff > 0) {
      remainder = buffer.slice(cutoff);
    }
  }

  return { parsed, remainder };
}

// ── Search ─────────────────────────────────────────────────────────
let searchTimeout = null;
function setupSearch() {
  $("search-input").addEventListener("input", (e) => {
    clearTimeout(searchTimeout);
    const q = e.target.value.trim();
    if (!q) { $("search-results").classList.add("hidden"); return; }
    searchTimeout = setTimeout(async () => {
      const data = await api(`/search?q=${encodeURIComponent(q)}`);
      const el = $("search-results");
      if (!data.hits.length) {
        el.innerHTML = '<div class="text-sm text-cv-muted p-3">No results</div>';
      } else {
        el.innerHTML = data.hits.map(h => `
          <div class="p-3 rounded-lg hover:bg-cv-hover cursor-pointer transition-colors" data-thread-id="${h.thread_id}">
            <div class="text-cv-text text-[18px] truncate">${esc(h.thread_title)}</div>
            <div class="text-sm text-cv-muted mt-1 line-clamp-2">${h.snippet}</div>
          </div>
        `).join("");
        el.querySelectorAll("[data-thread-id]").forEach(div => {
          div.onclick = () => {
            selectThread(div.dataset.threadId);
            $("search-input").value = "";
            el.classList.add("hidden");
          };
        });
      }
      el.classList.remove("hidden");
    }, 300);
  });
}

// ── File attachments ───────────────────────────────────────────────
function setupFileInput() {
  $("file-input").addEventListener("change", (e) => {
    const newFiles = Array.from(e.target.files);
    state.files.push(...newFiles);
    renderFilePreview();
    e.target.value = "";
  });
}

function renderFilePreview() {
  const el = $("file-preview");
  if (!state.files.length) { el.classList.add("hidden"); return; }
  el.classList.remove("hidden");
  el.innerHTML = state.files.map((f, i) => `
    <span class="inline-flex items-center gap-1.5 bg-accent-subtle border border-accent-border rounded-lg px-2.5 py-1 text-[16px] text-cv-text-secondary">
      ${esc(f.name)}
      <button class="text-cv-muted hover:text-red-400 transition-colors text-sm leading-none" data-file-idx="${i}">&times;</button>
    </span>
  `).join("");
  el.querySelectorAll("[data-file-idx]").forEach(btn => {
    btn.onclick = () => {
      state.files.splice(parseInt(btn.dataset.fileIdx), 1);
      renderFilePreview();
    };
  });
}

// ── Memory mode ────────────────────────────────────────────────────
function setupMemoryMode() {
  $("memory-mode").addEventListener("change", async (e) => {
    if (!state.currentThreadId) return;
    await fetch(`/api/threads/${state.currentThreadId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ memory_mode: e.target.value }),
    });
  });
}

// ── Utilities ──────────────────────────────────────────────────────
function esc(s) {
  if (!s) return "";
  const div = document.createElement("div");
  div.textContent = s;
  return div.innerHTML;
}

function scrollToBottom() {
  const el = $("messages");
  el.scrollTop = el.scrollHeight;
}

// ── Sidebar toggle ─────────────────────────────────────────────────
function toggleSidebar(forceClose = false) {
  const sidebar = $("sidebar");
  const overlay = $("sidebar-overlay");
  const isOpen = !sidebar.classList.contains("-translate-x-full");
  if (forceClose || isOpen) {
    sidebar.classList.add("-translate-x-full");
    overlay.classList.add("hidden");
  } else {
    sidebar.classList.remove("-translate-x-full");
    overlay.classList.remove("hidden");
  }
}

// ── Event bindings ─────────────────────────────────────────────────
$("send-btn").addEventListener("click", sendMessage);
$("message-input").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendMessage(); }
});
$("new-chat-btn").addEventListener("click", createThread);
$("new-project-btn").addEventListener("click", createProject);
$("sidebar-toggle").addEventListener("click", () => toggleSidebar());
$("sidebar-overlay").addEventListener("click", () => toggleSidebar(true));
$("toggle-providers").addEventListener("click", () => {
  $("provider-panel").classList.toggle("hidden");
});

setupSearch();
setupFileInput();
setupMemoryMode();

// ── Billing Panel ──────────────────────────────────────────────────
async function openBilling() {
  $("billing-panel").classList.remove("hidden");
  try {
    const [summary, daily] = await Promise.all([
      api("/billing/summary"),
      api("/billing/daily"),
    ]);
    $("billing-total-cost").textContent = `$${summary.total_cost_usd.toFixed(6)}`;
    $("billing-total-tokens").textContent =
      `${summary.total_tokens.toLocaleString()} tokens (In: ${summary.total_input_tokens.toLocaleString()} / Out: ${summary.total_output_tokens.toLocaleString()})`;
    const provEl = $("billing-providers");
    const providers = summary.per_provider || {};
    if (Object.keys(providers).length === 0) {
      provEl.innerHTML = '<div class="text-sm text-cv-muted">No usage yet</div>';
    } else {
      provEl.innerHTML = Object.entries(providers).map(([name, p]) => `
        <div class="bg-primary border border-cv-border rounded-xl p-4">
          <div class="flex items-center justify-between mb-1.5">
            <span class="text-[18px] font-medium text-cv-text">${esc(name)}</span>
            <span class="text-[18px] font-mono text-emerald-400">$${p.total_cost_usd.toFixed(6)}</span>
          </div>
          <div class="text-sm text-cv-muted">
            ${p.total_calls} calls  |  ${p.total_tokens.toLocaleString()} tokens
            (In: ${p.total_input_tokens.toLocaleString()} / Out: ${p.total_output_tokens.toLocaleString()})
          </div>
        </div>
      `).join("");
    }
    const dailyEl = $("billing-daily");
    const days = daily.days || [];
    if (!days.length) {
      dailyEl.innerHTML = '<div class="text-sm text-cv-muted">No daily data</div>';
    } else {
      dailyEl.innerHTML = days.map(d => `
        <div class="flex items-center justify-between text-sm py-3 border-b border-cv-border/50">
          <span class="text-cv-text-secondary font-mono">${d.date}</span>
          <span class="text-cv-muted">${d.total_calls} calls  |  ${d.total_tokens.toLocaleString()} tok</span>
          <span class="font-mono text-emerald-400">$${d.total_cost_usd.toFixed(6)}</span>
        </div>
      `).join("");
    }
  } catch (err) {
    $("billing-summary").innerHTML = `<div class="text-red-400 text-sm">Failed to load billing data: ${esc(err.message)}</div>`;
  }
}

$("toggle-billing").addEventListener("click", openBilling);
$("close-billing").addEventListener("click", () => {
  $("billing-panel").classList.add("hidden");
});
$("billing-panel").addEventListener("click", (e) => {
  if (e.target === $("billing-panel")) $("billing-panel").classList.add("hidden");
});

// ── All Responses Modal ─────────────────────────────────────────
async function openResponsesModal(messageId) {
  if (!messageId) return;
  const modal = $("responses-modal");
  const content = $("responses-content");
  modal.classList.remove("hidden");
  content.innerHTML = '<div class="text-sm text-cv-muted text-center py-8">Loading responses...</div>';

  try {
    const runs = await api(`/messages/${messageId}/provider-runs`);
    if (!runs.length) {
      content.innerHTML = '<div class="text-sm text-cv-muted text-center py-8">No provider responses found for this message.</div>';
      return;
    }
    content.innerHTML = runs.map(run => {
      const displayName = PROVIDER_DISPLAY[run.provider_name] || run.provider_name;
      const isError = run.status !== "success";
      return `
        <div class="bg-primary border border-cv-border rounded-xl overflow-hidden">
          <div class="flex items-center justify-between px-5 py-3 border-b border-cv-border bg-tertiary">
            <div class="flex items-center gap-3">
              <span class="text-base font-semibold text-cv-text">${esc(displayName)}</span>
              <span class="text-sm text-cv-muted font-mono">${esc(run.model)}</span>
            </div>
            <div class="flex items-center gap-3 text-sm text-cv-muted">
              <span>${Math.round(run.latency_ms)}ms</span>
              <span>${run.total_tokens} tokens</span>
              ${run.estimated_cost_usd != null ? `<span class="font-mono text-emerald-400">$${run.estimated_cost_usd.toFixed(6)}</span>` : ""}
              <span class="${isError ? 'text-red-400' : 'text-emerald-400'} font-semibold">${isError ? '\u2717' : '\u2713'}</span>
            </div>
          </div>
          <div class="px-5 py-4 max-h-[400px] overflow-y-auto">
            ${isError
              ? `<div class="text-red-400/80 text-sm">Provider returned an error.</div>`
              : `<div class="prose text-[18px] text-cv-text-secondary leading-relaxed">${marked.parse(run.raw_text || "")}</div>`
            }
          </div>
        </div>
      `;
    }).join("");
    // Highlight code blocks inside modal
    content.querySelectorAll("pre code").forEach(el => hljs.highlightElement(el));
  } catch (err) {
    content.innerHTML = `<div class="text-red-400 text-sm text-center py-8">Failed to load responses: ${esc(err.message)}</div>`;
  }
}

$("close-responses").addEventListener("click", () => {
  $("responses-modal").classList.add("hidden");
});
$("responses-modal").addEventListener("click", (e) => {
  if (e.target === $("responses-modal")) $("responses-modal").classList.add("hidden");
});

// ── Initialize ─────────────────────────────────────────────────────
loadProjects();
