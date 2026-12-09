const get = (id) => document.getElementById(id);
const platformSession = new URLSearchParams(location.search).get("session");
const statusLabels = {
  exploring: "探索中",
  paused: "已暫停",
  awaiting_confirmation: "待確認",
  completed: "已確認",
};
let current;
let busy = false;
const stageLabels = {
  load: "正在讀取內容",
  reset: "正在準備這一輪",
  retrieve: "正在查找相關內容",
  extract: "正在整理需求",
  propose: "正在提出草稿",
  chat: "正在回覆",
  validate: "正在檢查草稿",
  review: "正在回顧",
  plan: "正在整理回覆",
  block: "正在確認阻礙",
  lookup: "正在處理搜尋",
  commit: "正在儲存",
  render: "正在整理畫面",
  confirm: "正在確認",
  fallback: "正在改用備援回覆",
};

function showStreamProgress(stage) {
  const label = stageLabels[stage];
  if (!label) return;
  const pending = document.querySelector(".pending-reply");
  if (pending && !pending.dataset.streaming) pending.textContent = `${label}…`;
  else if (!pending) get("status").textContent = `${label}…`;
}

function appendStreamToken(text) {
  if (!text) return;
  const pending = document.querySelector(".pending-reply");
  if (!pending) return;
  if (!pending.dataset.streaming) {
    pending.dataset.streaming = "1";
    pending.textContent = "";
  }
  pending.textContent += text;
}

async function readEventStream(response) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let view = null;
  const consume = (block) => {
    let event = "message";
    const dataLines = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
    }
    if (!dataLines.length) return;
    const payload = JSON.parse(dataLines.join("\n"));
    if (event === "progress") showStreamProgress(payload.stage);
    else if (event === "token" && typeof payload.text === "string") appendStreamToken(payload.text);
    else if (event === "error") throw new Error(payload.error ?? "目前無法連線。");
    else if (event === "done") view = payload;
  };
  while (true) {
    const { done, value } = await reader.read();
    buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop();
    for (const block of blocks) consume(block);
    if (done) break;
  }
  if (buffer.trim()) consume(buffer);
  if (!view) throw new Error("目前無法連線。");
  return view;
}

async function request(path, data) {
  if (platformSession) {
    const command = data;
    const action = !command ? "view" : command.action === "handoff" ? "handoff" : "explore";
    path = "/api/platform";
    data = { id: platformSession, action, command, revision: command?.revision };
  }
  const options = data === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  };
  const response = await fetch(path, options);
  const type = response.headers.get("content-type") || "";
  if (type.includes("text/event-stream")) return readEventStream(response);
  const result = await response.json();
  if (!response.ok && !("requires_code" in result)) {
    throw new Error(result.error ?? "目前無法連線。");
  }
  return result;
}

function showError(message) {
  get("error").textContent = message;
  get("error").hidden = !message;
}

function controls() {
  if (!current) return;
  const active = ["exploring", "awaiting_confirmation"].includes(current.status);
  get("pause").hidden = !active;
  get("resume").hidden = active;
  get("confirm").hidden = !current.recommendation;
  get("composer").hidden = !active;
  get("lookup-offer").hidden = !active || !current.lookup_offer;
  for (const id of ["handoff", "refresh-review", "accept-review", "return-review"]) get(id).disabled = busy;
  get("lookup").disabled = busy;
  get("skip-lookup").disabled = busy;
  for (const id of ["pause", "resume", "confirm", "send"]) get(id).disabled = busy;
}

const draftSections = {
  problem: "問題",
  objective: "目標",
  requirement: "需求、範圍與驗收",
  constraint: "限制與排除項目",
  context: "背景與資料",
  assumption: "假設",
  decision: "決策",
  open_question: "待釐清問題",
};
const ownerLabels = { pm: "需求方", rd: "開發團隊", external: "外部單位", unknown: "待定" };
const systemReplies = new Map([
  ["Discussion paused. The draft can still be exported.", "已暫停探索"],
  ["The next discussion step is uncertain. The draft can still be exported.", "暫時無法判斷下一步。你可以繼續探索。"],
  ["Your message was kept. The draft could not be updated this turn.", "已保留你的訊息，這一輪草稿未能更新。"],
  ["The experiment reached its interaction budget.", "本次探索已達到使用上限。"],
]);
const stanceLabels = {
  exploring: "探索中",
  proposed: "待確認",
  adopted: "已採納",
  rejected: "已排除",
};

function renderDraft(snapshot) {
  const panel = get("draft-panel");
  const items = get("draft-items");
  const hasDraft = snapshot.draft_items.length > 0;
  panel.hidden = !hasDraft;
  get("workspace").classList.toggle("has-draft", hasDraft);
  items.replaceChildren();
  if (!hasDraft) return;

  get("revision").textContent = `版本 ${snapshot.revision}`;
  for (const [category, label] of Object.entries(draftSections)) {
    const group = snapshot.draft_items.filter((item) => item.category === category);
    if (!group.length) continue;
    const section = document.createElement("section");
    if (category === "open_question") section.className = "draft-open";
    const title = document.createElement("h3");
    title.textContent = label;
    const list = document.createElement("ul");
    for (const item of group) {
      const row = document.createElement("li");
      const content = document.createElement("p");
      content.className = "draft-content";
      content.textContent = item.content;
      row.append(content);
      const verification = item.verification === "reported_verified" ? "據回報已驗證"
        : item.verification === "unverified" || category === "open_question" ? "待驗證" : "";
      const owner = verification && item.verification_owner
        ? `負責驗證：${ownerLabels[item.verification_owner.toLowerCase()] ?? item.verification_owner}` : "";
      const details = [stanceLabels[item.stance], verification, owner,
        item.decision_reason && `理由：${item.decision_reason}`].filter(Boolean);
      if (details.length) {
        const meta = document.createElement("p");
        meta.className = "muted draft-meta";
        meta.textContent = details.join(" · ");
        row.append(meta);
      }
      list.append(row);
    }
    section.append(title, list);
    items.append(section);
  }
}

function renderHandoff(handoff) {
  get("handoff").hidden = Boolean(handoff);
  get("handoff-detail").hidden = !handoff;
  if (!handoff) return;
  get("handoff-revision").textContent = `送審草稿 · 版本 ${handoff.revision}`;
  get("rd-invite").href = handoff.invite;
  get("rd-reply").hidden = !handoff.reply;
  get("rd-reply").textContent = handoff.reply ?? "";
  get("rd-decisions").hidden = !handoff.reply || Boolean(handoff.decision);
  get("rd-decision").hidden = !handoff.decision;
  get("rd-decision").textContent = handoff.decision === "accepted" ? "已採納 RD 回覆" : "已退回 RD 回覆";
}

function presentAssistant(text) {
  const saved = /\n\nSaved draft \(revision (\d+)\):\n[\s\S]*$/.exec(text);
  const reply = saved ? text.slice(0, saved.index) : text;
  const confirmation = "\n\nPlease confirm this draft, or continue the discussion.";
  const body = reply.endsWith(confirmation) ? reply.slice(0, -confirmation.length) : reply;
  return {
    reply: systemReplies.get(body) ?? body.replace(/^Discussion is blocked\. /, "目前需要先處理一項阻礙。 "),
    record: saved ? `已更新需求草稿 · 版本 ${saved[1]}` : null,
    system: systemReplies.has(body),
  };
}

function chatBubble(role, text) {
  const article = document.createElement("article");
  article.className = role;
  const author = document.createElement("strong");
  author.textContent = role === "user" ? "你" : "需求助手";
  const body = document.createElement("p");
  body.textContent = text;
  article.append(author, body);
  return article;
}

function chatRecord(text) {
  const record = document.createElement("p");
  record.className = "chat-record";
  record.textContent = text;
  return record;
}

function showLatest(element) {
  const messages = get("messages");
  // Keep the start of a long reply visible, even when it exceeds the chat viewport.
  const distance = element.getBoundingClientRect().top - messages.getBoundingClientRect().top;
  messages.scrollTop += Math.min(distance, messages.scrollHeight - messages.clientHeight - messages.scrollTop);
  messages.scrollIntoView({ block: "nearest", behavior: "instant" });
}

async function revealReply(body, text, messages) {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    body.textContent = text;
    return;
  }

  const characters = [...new Intl.Segmenter().segment(text)].map(({ segment }) => segment);
  const duration = Math.min(1200, Math.max(280, characters.length * 12));
  const started = performance.now();
  body.setAttribute("aria-busy", "true");
  for (let shown = 0; shown < characters.length;) {
    const followEnd = messages.scrollHeight - messages.scrollTop - messages.clientHeight < 32;
    const elapsed = performance.now() - started;
    shown = Math.min(characters.length, 1 + Math.floor(elapsed / duration * characters.length));
    body.textContent = characters.slice(0, shown).join("");
    if (followEnd) messages.scrollTop = messages.scrollHeight;
    if (shown < characters.length) await new Promise((resolve) => setTimeout(resolve, 24));
  }
  body.removeAttribute("aria-busy");
}

async function render(snapshot, newReply = false) {
  current = snapshot;
  get("entry").hidden = true;
  get("workspace").hidden = false;
  get("status").textContent = statusLabels[snapshot.status];
  renderDraft(snapshot);
  renderHandoff(snapshot.handoff);
  const messages = get("messages");
  messages.replaceChildren();
  if (!snapshot.messages.length) {
    const hint = document.createElement("p");
    hint.className = "muted empty";
    hint.textContent = "說說你想做的事，以及為什麼現在需要它。";
    messages.append(hint);
  }
  for (const [index, message] of snapshot.messages.entries()) {
    if (message.role === "user") {
      messages.append(chatBubble("user", message.text));
      continue;
    }
    const { reply, record, system } = presentAssistant(message.text);
    const isLatest = newReply && index === snapshot.messages.length - 1;
    const bubble = system ? chatRecord(reply) : chatBubble("assistant", isLatest ? "" : reply);
    messages.append(bubble);
    if (isLatest) {
      bubble.classList.add("new-reply");
      showLatest(bubble);
      if (!system) await revealReply(bubble.lastElementChild, reply, messages);
    }
    if (message.public_sources?.length) {
      const sources = document.createElement("div");
      sources.className = "chat-record public-sources";
      sources.append("公開搜尋來源");
      const list = document.createElement("ul");
      for (const source of message.public_sources) {
        const url = new URL(source.url);
        if (url.protocol !== "https:") continue;
        const item = document.createElement("li");
        const link = document.createElement("a");
        link.href = url.href;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = source.title;
        item.append(link);
        list.append(item);
      }
      sources.append(list);
      if (list.childElementCount) messages.append(sources);
    }
    if (record) messages.append(chatRecord(record));
  }
  if (!newReply) messages.scrollTop = messages.scrollHeight;
  controls();
}

async function act(action, extra = {}) {
  if (busy) return false;
  busy = true;
  controls();
  showError("");
  const messages = get("messages");
  if (action === "message") {
    messages.querySelector(".empty")?.remove();
    const pending = chatBubble("user", extra.text);
    const progress = chatRecord("需求助手正在整理你的訊息…");
    progress.classList.add("pending-reply");
    messages.append(pending, progress);
    showLatest(progress);
  } else if (action === "lookup") {
    const progress = chatRecord("正在查詢公開文件…");
    progress.classList.add("pending-reply");
    messages.append(progress);
    showLatest(progress);
  }
  try {
    await render(await request("/api/action", { action, ...extra }), ["message", "lookup"].includes(action));
    return true;
  } catch (error) {
    await render(current);
    showError(error.message);
    return false;
  } finally {
    busy = false;
    controls();
  }
}

get("entry-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.currentTarget.querySelector("button");
  button.disabled = true;
  showError("");
  try {
    const { endpoint, model, api_key } = Object.fromEntries(new FormData(event.currentTarget));
    await render(await request("/api/session", {
      code: get("code").value, mode: get("mode").value,
      model_settings: get("model-settings").disabled ? undefined : { endpoint, model, api_key },
    }));
    event.currentTarget.querySelector('[name="api_key"]').value = "";
    get("code").value = "";
    get("message").focus();
  } catch (error) {
    showError(error.message);
  } finally {
    button.disabled = false;
  }
});
get("composer").addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = get("message");
  const text = input.value.trim();
  if (!text || busy) return;
  const original = input.value;
  input.value = "";
  const sent = await act("message", { text });
  if (!sent && !input.value) input.value = original;
});
get("handoff").addEventListener("click", () => act("handoff", { revision: current.revision }));
get("accept-review").addEventListener("click", () => act("review_decision", { decision: "accepted" }));
get("return-review").addEventListener("click", () => act("review_decision", { decision: "returned" }));
get("refresh-review").addEventListener("click", async () => {
  if (busy) return;
  busy = true;
  controls();
  try {
    await render(await request("/api/session"));
    showError(current.handoff.reply ? "" : "RD 尚未送出回覆。");
  } catch (error) {
    showError(error.message);
  } finally {
    busy = false;
    controls();
  }
});
get("lookup").addEventListener("click", () => act("lookup", { lookup_offer: current.lookup_offer }));
get("skip-lookup").addEventListener("click", () => act("skip_lookup", { lookup_offer: current.lookup_offer }));
get("pause").addEventListener("click", () => act("pause"));
get("resume").addEventListener("click", () => act("resume"));
get("confirm").addEventListener("click", () => act("confirm", { recommendation: current.recommendation }));
get("export").addEventListener("click", () => {
  const url = URL.createObjectURL(new Blob([current.draft], { type: "text/markdown;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "discovery-draft.md";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

request("/api/session").then(async (snapshot) => {
  if ("requires_code" in snapshot) {
    get("entry").hidden = false;
    get("code-label").hidden = !snapshot.requires_code;
    get("model-settings").hidden = !snapshot.needs_model;
    get("model-settings").disabled = !snapshot.needs_model;
  } else {
    await render(snapshot);
  }
}).catch((error) => showError(error.message));
