# SpecDialectic

[繁體中文](#zh-hant) · [English](#english)

<a id="zh-hant"></a>

## 繁體中文

提需求的人和寫程式的人之間常常有落差。需求方可能還沒想清楚、一上來就給做法、沒考慮到資料或技術限制，或是範圍改了自己沒發現。工程就得反覆追問、重估、重做。

聊天適合一起發想，專案工具適合管已經寫好的需求。這份 side project 想試中間這一段：從一個模糊的想法裡，問出會影響範圍的問題，讓需求方自己做選擇，也讓工程知道下一步做什麼。這件事有沒有比直接聊天更好，還在試驗，見下方「目前的份量」。

SpecDialectic 把這段對話留在畫面上。你用平常的方式描述想做的事，草稿在旁邊更新，分開三件事：**已經決定的、還沒回答的、該由誰去查**。要開工時，把當下這一版交給工程。他們回技術限制或建議的下一步，你再決定採不採納。草稿可以下載成 Markdown。

<a id="example"></a>

### 舉個例子：股票到價提醒

有人說：「我想做一個股票到價提醒。」

助手先問第一版做哪些市場，以及價格來回穿過設定價時要不要每次都響。聊完，草稿記著：自選台股、iPhone 推播、每個設定價只提醒一次。行情延遲和授權則留給工程去查。

![探索對話與同步更新的需求草稿](docs/images/discovery.png)

送審之後，工程可以回「先做單次提醒的原型」，並寫下還要查證的條件。

![工程端的送審草稿、技術備註與可編輯回覆](docs/images/rd-handoff.png)

*畫面來自實際介面，對話是示範。*

### 在自己的電腦上跑

在 repo 根目錄任選一種。這三種都不必先建 `.env`。需要 Python 3.11+ 與 [uv](https://docs.astral.sh/uv/)，或 Docker Compose。

| 方式 | 指令 |
| --- | --- |
| 本機瀏覽器 | `uv run --locked python -m discovery.web` |
| Docker 瀏覽器 | `docker compose -f compose.pilot.yaml up --build` |
| 終端機 | `uv run --locked specdialectic` |

瀏覽器打開 [http://127.0.0.1:8765](http://127.0.0.1:8765)。第一次對話填上支援 JSON 模式的 Chat Completions 完整網址、模型名稱，以及選填的 API 金鑰。有金鑰時網址要用 HTTPS。可選快速探索（邊聊邊改草稿）或獨立審查（多一步檢查還沒回答的問題）。

金鑰、重新啟動、多人帳號與工作區的注意事項在 [試用說明](docs/TRY.md)。開發、測試與部署在 [開發與部署](docs/DEVELOPMENT.md)。

### 目前的份量

公開評估只有 2 個案例，需求方是 AI 扮演的。結構化探索加獨立審查有沒有比普通聊天更好，還沒有證據。可以拿一個你真的在考慮的題目試看看。過程與限制見 [試驗報告](docs/AI_PROXY_PILOT_2026-12-06.md)。

[設計文件](docs/README.md) · [回報問題或試用心得](https://github.com/arthur422tp/SpecDialectic/issues)

---

<a id="english"></a>

## English

People who ask for software and people who build it often start from different pictures. The requester may not yet know what they want, may jump straight to a solution, may miss a data or technical limit, or may change the scope without noticing. Engineering then asks again, reestimates, and reworks.

Chat is good for thinking out loud. Project tools are good once a requirement already exists. This side project tries the stretch between them: take a fuzzy idea, ask the questions that can change the scope, help the requester make their own choice, and leave engineering with a next step. Whether that beats an ordinary conversation is still an experiment. See “Where it stands” below.

SpecDialectic keeps that conversation on screen. You describe the work in ordinary language, and a draft updates beside it: **what is decided, what is still open, and who should check it**. When it is time to build, that revision goes to engineering. They reply with a constraint or a next step, and you accept or return it. The draft downloads as Markdown.

### Example: a stock price alert

Someone says they want an alert when a stock hits a price. The assistant asks which markets belong in the first version, and whether a price that crosses the target again should alert every time. The draft records Taiwan stocks, an iPhone push, and one alert per target price. Data latency and licensing stay with engineering to verify.

![Discovery chat with a live requirement draft](docs/images/discovery.png)

After handoff, engineering can reply with a one-time alert prototype and name what still needs checking.

![RD review of the submitted draft, technical notes, and reply](docs/images/rd-handoff.png)

*The pictures are the real interface. The dialogue is a demonstration.*

### Run it

From the repository root, pick one. None of these needs an `.env` file. You need Python 3.11+ and [uv](https://docs.astral.sh/uv/), or Docker Compose.

| Run with | Command |
| --- | --- |
| Local browser | `uv run --locked python -m discovery.web` |
| Docker browser | `docker compose -f compose.pilot.yaml up --build` |
| Terminal | `uv run --locked specdialectic` |

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). On the first conversation, enter a Chat Completions URL that supports JSON mode, a model name, and an API key if the service requires one. A key requires HTTPS. Choose quick discovery to update the draft as you talk, or independent review for an extra check of open questions.

Notes on keys, restarts, accounts, and workspaces are in [Try it locally](docs/TRY.md). Development, tests, and deployment are in [Development and deployment](docs/DEVELOPMENT.md).

### Where it stands

The public evaluation has 2 cases, and an AI agent played the requester. There is no evidence yet that structured discovery plus an independent review beats an ordinary conversation. Try it on a problem you are actually considering. The [pilot report](docs/AI_PROXY_PILOT_2026-12-06.md) records the limits.

[Design notes](docs/README.md) · [Issues and feedback](https://github.com/arthur422tp/SpecDialectic/issues)
