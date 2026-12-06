const get = (id) => document.getElementById(id);
let selectedWiki;

async function api(action, data = {}) {
  const response = await fetch("/api/platform", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action, ...data }),
  });
  if (response.ok && action === "wiki_download") return response.blob();
  const result = await response.json();
  if (!response.ok) throw new Error(result.error);
  return result;
}

function element(tag, text) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  return node;
}

function error(message) {
  get("error").textContent = message;
  get("error").hidden = !message;
}

function button(label, run) {
  const item = element("button", label);
  item.type = "button";
  item.addEventListener("click", async () => {
    item.disabled = true;
    error("");
    try { await run(); } catch (failure) { error(failure.message); }
    finally { item.disabled = false; }
  });
  return item;
}

function labelled(form, name, label, input) {
  const wrapper = element("label", label);
  input.name = name;
  input.required = true;
  wrapper.append(input);
  form.append(wrapper);
}

function formBox(title, run) {
  const details = element("details");
  const form = element("form");
  form.className = "review-form";
  details.append(element("summary", title), form);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submit = form.querySelector("button");
    submit.disabled = true;
    error("");
    try { await run(Object.fromEntries(new FormData(form))); }
    catch (failure) { error(failure.message); }
    finally { submit.disabled = false; }
  });
  return { details, form };
}

async function openWiki(scope, id, label) {
  const wiki = await api("wiki_view", { scope, id });
  selectedWiki = { scope, id, label, revision: wiki.revision };
  get("wiki-title").textContent = label;
  get("wiki-read").textContent = wiki.body || "還沒有記錄。";
  get("wiki-body").value = wiki.body || "";
  const history = get("wiki-days");
  history.replaceChildren();
  for (const day of wiki.days ?? []) {
    const detail = element("details");
    const body = element("div", day.body);
    body.className = "review-text";
    detail.append(element("summary", day.date), body);
    history.append(detail);
  }
  get("wiki-form").hidden = !wiki.can_edit;
  get("wiki-panel").hidden = false;
  get("wiki-panel").scrollIntoView({ block: "nearest" });
}

function render(home) {
  get("login").hidden = true;
  get("dashboard").hidden = false;
  get("account").textContent = home.email;
  const list = get("workspaces");
  list.replaceChildren();
  for (const workspace of home.workspaces) {
    const group = element("section");
    group.className = "discussion project-card";
    group.append(element("h2", workspace.name), button("企業 Wiki", () => openWiki("workspace", workspace.id, workspace.name + " · 企業 Wiki")));
    for (const project of home.projects.filter((item) => item.workspace_id === workspace.id)) {
      const card = element("section");
      card.className = "project-section";
      card.append(element("h3", project.name), button("專案 Wiki", () => openWiki("project", project.id, project.name + " · 專案 Wiki")));
      const sessions = home.sessions.filter((entry) => entry.project_id === project.id);
      for (const session of sessions) {
        const row = element("div");
        row.className = "session-row";
        const title = session.title + (session.role === "rd" ? " · RD" : " · 需求方");
        if (session.role === "rd" && !session.submitted) {
          row.append(element("span", title + "（尚未送審）"));
        } else {
          const link = element("a", title);
          link.href = (session.role === "rd" ? "/rd?session=" : "/explore?session=") + session.id;
          row.append(link, button("Session Wiki", () => openWiki("session", session.id, session.title + " · Session Wiki")));
        }
        card.append(row);
      }
      const peers = home.peers.filter((peer) => peer.project_id === project.id);
      if (peers.length) {
        const { details, form } = formBox("新增對話", async (data) => {
          const result = await api("create_session", { ...data, project_id: project.id });
          location.href = "/explore?session=" + result.id;
        });
        labelled(form, "title", "對話名稱", element("input"));
        const options = element("select");
        for (const peer of peers) { const option = element("option", peer.email); option.value = peer.email; options.append(option); }
        labelled(form, "rd_email", "指定 RD", options);
        const modes = element("select");
        modes.add(new Option("快速探索｜邊聊邊更新草稿", "quick"));
        modes.add(new Option("獨立審查｜多一步檢查待確認事項", "review"));
        labelled(form, "mode", "探索方式", modes);
        form.append(element("button", "開始對話"));
        card.append(details);
      }
      group.append(card);
    }
    const { details, form } = formBox("新增專案", async (data) =>
      render(await api("create_project", { ...data, workspace_id: workspace.id })));
    labelled(form, "name", "專案名稱", element("input"));
    const email = element("input");
    email.type = "email";
    labelled(form, "rd_email", "工作區成員信箱", email);
    form.append(element("button", "建立專案"));
    group.append(details);
    list.append(group);
  }
}

get("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  error("");
  try {
    await api("login", Object.fromEntries(new FormData(event.currentTarget)));
    event.target.reset();
    render(await api("home"));
  } catch (failure) { error(failure.message); }
});
get("logout").addEventListener("click", async () => {
  try { await api("logout"); location.reload(); } catch (failure) { error(failure.message); }
});
get("wiki-close").addEventListener("click", () => { get("wiki-panel").hidden = true; });
get("wiki-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const current = selectedWiki;
  try {
    await api("wiki_save", { ...current, body: get("wiki-body").value });
    if (selectedWiki === current) await openWiki(current.scope, current.id, current.label);
  } catch (failure) { error(failure.message); }
});
get("wiki-download").addEventListener("click", async () => {
  try {
    const file = await api("wiki_download", selectedWiki);
    const url = URL.createObjectURL(file);
    const link = element("a");
    link.href = url;
    link.download = "wiki-okf.zip";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (failure) { error(failure.message); }
});
api("home").then(render).catch(() => { get("login").hidden = false; });


async function showModelSetup() {
  const response = await fetch("/api/setup");
  if (!response.ok) return;
  const status = await response.json();
  get("setup").hidden = !status.setup_available;
}

get("setup-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const submit = form.querySelector("button");
  submit.disabled = true;
  error("");
  try {
    const response = await fetch("/api/setup", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(Object.fromEntries(new FormData(form))),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);
    form.reset();
    get("setup").hidden = true;
  } catch (failure) {
    error(failure.message);
  } finally {
    submit.disabled = false;
  }
});
showModelSetup().catch(() => {});
