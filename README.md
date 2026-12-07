# SpecDialectic

[繁體中文](#zh-hant) · [English](#english) · [開發與部署 / Development & deployment](docs/DEVELOPMENT.md)

<a id="zh-hant"></a>

## 繁體中文

### 平台的目的

SpecDialectic 幫產品、營運和工程團隊在開工前釐清需求。需求方用對話說明要解決的問題，AI 助手追問會影響範圍的事項，並同步整理草稿。團隊可以看出**已決定什麼、有哪些問題還沒回答，以及由誰驗證**。

需求方送審時，平台會保留當下的草稿版本。工程團隊可以根據這份版本回覆技術限制或建議的下一步，需求方再決定是否採納。草稿可下載為 Markdown。多人平台另提供帳號、工作區、專案 Wiki 與可持久保存的交接紀錄。

### 成熟度

此專案目前是 **pilot**。公開評估只有 2 個案例，且由 AI 代理扮演需求方；詳見 [試驗報告](docs/AI_PROXY_PILOT_2026-12-06.md)。結構化探索加獨立審查是否優於一般對話，**尚未被證據支持**。請以實驗工具視之，勿當作已驗證的生產需求平台。

### 快速開始

在 repo 根目錄任選一種啟動方式。這些單機試用方式都不需要先建 `.env`。

| 方式 | 指令 |
| --- | --- |
| 本機瀏覽器，需 Python 3.11+ 與 uv | `uv run --locked python -m discovery.web` |
| Docker 瀏覽器，需 Docker Compose | `docker compose -f compose.pilot.yaml up --build` |
| 終端機，需 Python 3.11+ 與 uv | `uv run --locked specdialectic` |

`uv sync --locked` 會安裝 `specdialectic` 套件，因此 `uv run --locked python -m discovery.web` 不需要再設 `PYTHONPATH=src`。舊的 `PYTHONPATH=src uv run --locked python main.py` 仍可使用。

瀏覽器開啟 [http://127.0.0.1:8765](http://127.0.0.1:8765)。第一次開始對話時，填入支援 JSON 模式的 **Chat Completions 完整網址、模型名稱與選填的 API 金鑰**。終端機版會互動詢問同樣的資訊。使用金鑰時，模型端點須使用 HTTPS。

每次開新對話，可選 **快速探索**，讓助手邊聊邊更新草稿，或選 **獨立審查**，多一步檢查待確認事項，並在適合時請你確認草稿。單機試用版重新啟動後需重新設定模型。需要帳號、多方交接和持久儲存時，請使用 [多人平台](docs/DEVELOPMENT.md#multi-project-platform-via-docker-compose)。

<a id="example"></a>

### 使用範例

需求方提出「我想做一個股票到價提醒」。助手追問第一版支援哪些市場、到價後是否重複提醒。確認需求後，草稿記下「自選台股、iPhone 推播、每個設定價只提醒一次」，並把行情延遲和授權列為工程團隊待驗證的問題。

![探索對話與同步更新的需求草稿 / Discovery conversation beside its draft](docs/images/discovery.png)

送審後，工程團隊可寫下「先做單次提醒原型」，再回覆需求方哪些技術條件還要查證。

![工程端的送審草稿、技術備註與可編輯回覆 / Submitted draft, technical notes, and editable reply](docs/images/rd-handoff.png)

*截圖來自實際介面，使用合成對話與示範模型回覆。*

---

<a id="english"></a>

## English

### What SpecDialectic is for

SpecDialectic helps product, operations, and engineering teams clarify requirements before implementation. The requester explains the problem in a conversation. An AI assistant asks questions that can change the scope and updates a structured draft alongside it. The team can see **what’s decided, what’s open, and who needs to verify it**.

When the requester hands off a draft, SpecDialectic keeps the submitted revision. Engineering can respond with technical constraints or a proposed next step, and the requester can accept or return the reply. Drafts export to Markdown. The team platform adds accounts, workspaces, project Wikis, and persistent handoff records.

### Maturity

This project is a **pilot**. The public evaluation covers only 2 cases, and an AI agent played the requester; see the [pilot report](docs/AI_PROXY_PILOT_2026-12-06.md). Whether structured discovery plus independent review beats an ordinary conversation is **not yet supported by evidence**. Treat this as an experimental tool, not a validated production requirements platform.

### Quick start

Choose a command from the repository root. The single-machine options need no `.env` file.

| Run with | Command |
| --- | --- |
| Local browser, with Python 3.11+ and uv | `uv run --locked python -m discovery.web` |
| Docker browser, with Docker Compose | `docker compose -f compose.pilot.yaml up --build` |
| Interactive terminal, with Python 3.11+ and uv | `uv run --locked specdialectic` |

`uv sync --locked` installs the `specdialectic` package, so `uv run --locked python -m discovery.web` works without `PYTHONPATH=src`. The older `PYTHONPATH=src uv run --locked python main.py` form still works.

Open [http://127.0.0.1:8765](http://127.0.0.1:8765) for the browser version. Enter a **full Chat Completions URL**, **model name**, and **API key if required**. The endpoint needs JSON mode and must use HTTPS if you supply a key. The interactive terminal asks for the same details. The current browser interface is in Traditional Chinese.

For each new conversation, choose **Quick discovery** to update the draft as you talk, or **Independent review** for an extra check of open issues and a draft confirmation prompt when appropriate. The single-machine pilot asks for model settings again after a restart. For accounts, shared handoffs, and persistent storage, use the [team platform](docs/DEVELOPMENT.md#multi-project-platform-via-docker-compose).

### Example

A requester wants a stock price alert. The assistant asks which market to support in the first release and whether the alert should repeat. The resulting draft records Taiwan stocks, iPhone push notifications, and one alert per target price. It assigns data latency and licensing to engineering for verification. In the [screenshots](#example), engineering can propose a one-time alert prototype and spell out what still needs checking.

## 延伸閱讀 · Learn more

- [開發、CLI、測試與部署 · Development, CLI, testing, and deployment](docs/DEVELOPMENT.md)
- [產品設計與架構 · Product design and architecture](docs/README.md)
- [試驗與原始紀錄 · Pilot report and raw records](docs/AI_PROXY_PILOT_2026-12-06.md)
- [回報問題或分享試用心得 · Report an issue or share feedback](https://github.com/arthur422tp/SpecDialectic/issues)
