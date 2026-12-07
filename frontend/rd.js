const get = (id) => document.getElementById(id);
const token = location.hash.slice(1);
const platformSession = new URLSearchParams(location.search).get("session");

async function request(action, fields = {}) {
  const response = await fetch(platformSession ? "/api/platform" : "/api/rd", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(platformSession
      ? { id: platformSession, action: `rd_${action}`, ...fields }
      : { token, action, ...fields }),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error);
  return result;
}

function showError(message) {
  get("error").hidden = !message;
  get("error").textContent = message;
}

function render(review) {
  get("review").hidden = false;
  get("version").textContent = `版本 ${review.revision}`;
  const submitted = get("submitted");
  submitted.replaceChildren();
  const groups = [
    ["已採納的需求與決策", review.items.filter((item) => item.stance === "adopted")],
    ["待 RD 驗證", review.items.filter((item) =>
      item.verification === "unverified" && item.owner === "rd")],
    ["待釐清的事項", review.items.filter((item) =>
      item.stance === "proposed" || item.stance === "exploring" ||
      (item.category === "open_question" && item.owner !== "rd"))],
    ["目標與其他背景", review.items.filter((item) =>
      item.stance === "not_applicable" && item.category !== "open_question" &&
      !(item.verification === "unverified" && item.owner === "rd"))],
  ];
  for (const [label, items] of groups) {
    if (!items.length) continue;
    const title = document.createElement("h2");
    title.textContent = label;
    if (label === "待釐清的事項") title.className = "draft-open";
    const list = document.createElement("ul");
    for (const item of items) {
      const row = document.createElement("li");
      row.textContent = item.content;
      list.append(row);
    }
    submitted.append(title, list);
  }
  get("review-form").hidden = Boolean(review.reply);
  get("sent").hidden = !review.reply;
  get("sent").textContent = review.reply ? `已送出回覆\n${review.reply}` : "";
}

async function write(action) {
  const notes = get("notes");
  const reply = get("reply");
  if (!notes.reportValidity()) return;
  showError("");
  const rewrite = get("rewrite");
  const submit = get("submit");
  rewrite.disabled = submit.disabled = true;
  rewrite.textContent = action === "rewrite" ? "正在整理…" : "用 AI 整理";
  try {
    const before = reply.value;
    const review = await request(action, { notes: notes.value, reply: reply.value });
    if (action === "submit") render(review);
    else if (reply.value === before) reply.value = review.draft_reply;
  } catch (error) {
    showError(error.message);
  } finally {
    rewrite.disabled = submit.disabled = false;
    rewrite.textContent = "用 AI 整理";
  }
}

get("rewrite").addEventListener("click", () => write("rewrite"));
get("review-form").addEventListener("submit", (event) => {
  event.preventDefault();
  if (!get("submit").disabled) write("submit");
});
request("view").then(render).catch((error) => showError(error.message));
