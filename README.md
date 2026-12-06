# SpecDialectic

**把一句模糊的需求，聊成工程團隊接得下去的草稿。**

**Turn a rough idea into a draft your engineering team can work from.**

[繁體中文](#zh-hant) · [English](#english) · [開發與部署 / Development & deployment](docs/DEVELOPMENT.md)

![SpecDialectic 的探索對話與需求草稿並排顯示 / Discovery conversation and requirements draft shown side by side](docs/images/discovery.png)

<a id="zh-hant"></a>

## 繁體中文

「我想做一個股票到價提醒。」這句話可以開啟討論，但要開始做，還得決定第一版支援哪些市場、要不要重複提醒，以及誰去查行情授權。

SpecDialectic 是給產品、營運與工程團隊使用的 **AI 需求探索工具**。需求方用平常的方式描述想法，助手追問會影響範圍的問題，對話旁的草稿會隨討論更新。你可以看到已採納的決策，以及還需要誰來驗證的問題。

| 你在做什麼 | SpecDialectic 怎麼幫忙 |
| --- | --- |
| 釐清需求 | 一邊聊，一邊查看結構化草稿。每筆需求可追溯到對話中的依據，也可匯出 Markdown。 |
| 交給工程團隊 | 送出當下的草稿版本。工程團隊可以加上技術備註、編輯回覆再送出，由需求方採納或退回。 |
| 留住專案脈絡 | 平台模式用 PostgreSQL 保存場次與交接，並提供工作區、專案與場次三種範圍的 Wiki，可下載為 OKF 知識包。 |

### 先開一場對話

需要 **Python 3.11+**、**uv**，以及支援 JSON 模式的 Chat Completions 端點。

```sh
cp .env.template .env
```

在 `.env` 設定 `DISCOVERY_MODEL_ENDPOINT` 和 `DISCOVERY_MODEL_NAME`。端點需要金鑰時，設定 `DISCOVERY_MODEL_API_KEY` 並使用 HTTPS。接著在 repo 根目錄啟動瀏覽器 pilot。

```sh
PYTHONPATH=src uv run --locked --env-file .env python -m discovery.web
```

開啟 [http://127.0.0.1:8765](http://127.0.0.1:8765) 後，試著輸入「我想讓同事更容易預約會議室」。單機 pilot 的場次存在記憶體，若要保留草稿，可以先下載 Markdown。需要帳號、團隊交接和可重啟的儲存，請使用 [Docker Compose 平台模式](docs/DEVELOPMENT.md#multi-project-platform-via-docker-compose)。

<a id="handoff"></a>

### 交接給工程團隊

工程端會看到送審時的版本，可以先寫技術備註，再用 AI 整理成可編輯的回覆。例如，可以先做單次到價提醒原型，行情延遲與授權則留待驗證。

![工程端的送審草稿、技術備註及可編輯回覆 / Handoff snapshot, engineering notes and editable reply](docs/images/rd-handoff.png)

*兩張截圖均來自實際介面，使用合成對話與示範模型回覆。*

目前是可自行部署的 pilot。瀏覽器預設使用 **B**，每輪直接提出草稿更新與回覆。設定 `DISCOVERY_WEB_STRATEGY=br` 可啟用 **B+R**，加入獨立審查與草稿確認建議。這個預設來自兩個合成案例的比較，真人評估仍待進行。[試驗與原始紀錄](docs/AI_PROXY_PILOT_2026-12-06.md)

---

<a id="english"></a>

## English

“I want an alert when a stock reaches my target price.” That gets the conversation started. Engineering still needs to know which market to support first, when an alert should repeat, and who will check the market data license.

SpecDialectic is an **AI-assisted requirements discovery tool** for product, operations, and engineering teams. Describe what you want in plain language. The assistant asks questions that can change the scope, and a structured draft updates alongside the conversation. You can see which decisions have been adopted and who still needs to verify an open question.

| What you're doing | How SpecDialectic helps |
| --- | --- |
| Clarify a request | Discuss the idea alongside a structured draft. Trace requirements back to conversation evidence and export the draft as Markdown. |
| Hand work to engineering | Submit the current draft revision. Engineering can add technical notes, edit a reply, and send it back for the requester to accept or return. |
| Keep project knowledge | Platform mode uses PostgreSQL to save sessions and handoffs. Workspace, project, and session Wikis can be downloaded as OKF bundles. |

### Start a conversation

You’ll need **Python 3.11+**, **uv**, and a Chat Completions endpoint that supports JSON mode.

```sh
cp .env.template .env
```

Set `DISCOVERY_MODEL_ENDPOINT` and `DISCOVERY_MODEL_NAME` in `.env`. If your endpoint requires a key, set `DISCOVERY_MODEL_API_KEY` and use HTTPS. Then launch the browser pilot from the repository root.

```sh
PYTHONPATH=src uv run --locked --env-file .env python -m discovery.web
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765) and try “I want to make it easier for coworkers to book a meeting room.” The single-machine pilot keeps sessions in memory. Download the Markdown draft to keep a copy. For accounts, team handoffs, and persistent storage, use [platform mode with Docker Compose](docs/DEVELOPMENT.md#multi-project-platform-via-docker-compose).

### Hand the draft to engineering

Engineering sees the revision that was submitted. They can write technical notes and use AI to turn those notes into an editable reply. In the [example above](#handoff), engineering can prototype a one-time price alert while checking data latency and licensing. Both screenshots show the running interface with a synthetic conversation and scripted model replies. The current interface is in Traditional Chinese.

SpecDialectic is a self-hosted pilot. The browser defaults to **B**, which proposes a draft update and a reply in one step. Set `DISCOVERY_WEB_STRATEGY=br` to try **B+R**, which adds an independent reviewer and draft confirmation recommendations. The provisional default comes from two synthetic cases. Evaluation with real users is still pending. [Pilot report and raw records](docs/AI_PROXY_PILOT_2026-12-06.md)

## 延伸閱讀 · Learn more

- [開發、CLI、測試與部署 · Development, CLI, testing, and deployment](docs/DEVELOPMENT.md)
- [產品設計與架構 · Product design and architecture](docs/README.md)
- [回報問題或分享試用心得 · Report an issue or share feedback](https://github.com/arthur422tp/SpecDialectic/issues)
