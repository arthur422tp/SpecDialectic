# LangGraph 階段 4（FastAPI＋streaming）設計

- **日期：** 2026-12-09
- **來源：** 《SpecDialectic 架構審查與 LangGraph 改造計畫》§5.4 階段 4；階段 3 interrupt 已合併
- **狀態：** 設計已核准，待實作計畫
- **前置：** 階段 0–3（checkpointer、interrupt、ops）在 `main`
- **後續：** messages 表拆分、文件瘦身、OpenAPI 產品化（非本批）

## 1. 目標與範圍

用 **FastAPI（ASGI）** 取代 stdlib `ThreadingHTTPServer`，讓 turn 可經 **SSE** 串流階段進度與 `plan_and_reply` 的自然語言 token；客戶端斷線或 `turn_deadline` 逾時則取消 run。業務表仍權威；既有 interrupt／CAS／衍生 `lookup_offer` 語意不變。

### 納入

| 項目 | 內容 |
|---|---|
| 框架 | FastAPI + uvicorn；Pilot 與 Platform **同一批**換掉 |
| API 契約 | 可串流 action 走**同一路徑**回 `text/event-stream`；其餘維持 JSON |
| Graph 串流 | `stream_mode=["updates", "custom"]`；custom 推階段進度 |
| Token 串流 | **僅** `plan_and_reply` 自然語言回覆；其餘 JSON 步驟不串 token |
| 取消 | 客戶端斷線即取消；並與既有 `turn_deadline` 對齊 |
| 前端 | `app.js`（及 platform 對應）解析 SSE；`done` 後沿用既有 `render(view)` |
| 依賴／部署 | `pyproject`／lock 加 fastapi、uvicorn；compose／Dockerfile CMD 改 uvicorn |
| 文件 | ARCHITECTURE／ROADMAP／DEVELOPMENT 允許 streaming＋FastAPI |
| 測試 | ASGI TestClient：JSON、SSE 事件序、斷線取消；既有 unittest 回歸 |

### 刻意不做

- WebSocket
- 另開 `/api/action/stream` 長期雙端點（本批以同路徑 SSE 為準）
- 改變 interrupt／confirm 降級／CAS 語意
- messages 表拆分、文件大瘦身
- 完整 OpenAPI 產品化、mypy 強制

### 作法

採**薄 FastAPI 適配（作法 A）**：保留 `PilotSession`／platform `perform` 等業務核心；FastAPI 負責路由、靜態檔、SSE 包裝與取消。逐步移除 stdlib handler。

## 2. 設計原則

1. **一 turn 仍是一次 run**；streaming 只改變**傳輸**，不把 session 變成單一長時間 run。
2. **業務表權威**；checkpoint／interrupt 行為與階段 3 一致。
3. **客戶端 URL 穩定**：仍打既有 action／session 路徑；可串流時改為 SSE。
4. **Token 範圍窄**：只串 `plan_and_reply` 自然語言；與 ARCHITECTURE「結構化 JSON 不適合當文字串流」一致。
5. **空轉必停**：斷線或逾時必須取消上游，避免斷線後仍燒 LLM。

## 3. 架構

```text
Browser ──POST /api/action──► FastAPI (uvicorn)
                │
                ├─ 非串流 action ──► application/json view
                └─ 可串流 action ──► text/event-stream
                       progress | token | done | error
                              │
                              ▼
                     PilotSession.apply / platform explore
                              │
                     graph.astream / stream
                     updates + custom (+ plan tokens)
```

### 入口

- Pilot：FastAPI app 掛靜態 frontend、cookie session、`/api/session`、`/api/action`、`/api/rd`。
- Platform：FastAPI app 掛既有 platform API／靜態／login；`explore` 等可串流操作同契約。
- 安全：Origin 檢查、CSP、`Cache-Control: no-store`、`X-Content-Type-Options` 等對齊現況。
- Health：platform `healthz` 保留（獨立埠或併入同一 app，計畫鎖定一種）。

### 可串流 action

- Pilot：`message`、`lookup`、`skip_lookup`、會 resume 的 `confirm`。
- Platform：對應的 explore commands（至少含上述等價操作）。
- 其餘（如 `pause`、session-control `resume`、純 view）維持 JSON。

### SSE 事件（最小集合）

| event | data | 說明 |
|---|---|---|
| `progress` | `{"stage": "<name>"}` | 階段進度（來自 updates／custom） |
| `token` | `{"text": "<delta>"}` | 僅 plan 自然語言增量 |
| `done` | 與現有 JSON **view 同形** | 結束串流 |
| `error` | `{"error": "<message>"}` | 可顯示錯誤後結束 |

客戶端不得把 `progress`／`token` 當成已 commit 的業務結果；唯 `done` 的 view 可進 `render`。

### 取消

- ASGI 請求 disconnect → cancel 進行中的 graph／上游 HTTP。
- `turn_deadline`（`DISCOVERY_TURN_TIMEOUT_SECONDS`）仍包住 turn；逾時等同取消並回 `error`（或等價 JSON／SSE error）。
- 取消後不得留下「半套對外已發布但 session 未一致」的 view；以業務表／session 權威為準。

## 4. Graph 與模型串流

- 優先 `stream_mode=["updates", "custom"]`。
- Node 內以 `get_stream_writer`（或專案選定的 LangGraph 1.2 等價 API）推送 `progress`。
- `plan_and_reply`：對 LLM 走可串流 completion；只把**自然語言回覆**增量映成 `token` 事件；JSON action 本體仍在 node 內組完再進狀態。
- Interrupt：若 run 在 gate 暫停，SSE 應以 `done`（帶衍生 `lookup_offer`／`recommendation` 的 view）或明確 `progress`+`done` 結束，前端行為與階段 3 一致（顯示批准／確認控件）。

## 5. 前端

- 可串流 action：`fetch` + body stream 解析 SSE（或同等）；依序處理 `progress`／`token`／`done`／`error`。
- `done` → 既有 `render(view)`。
- 非串流 action：保留現有 JSON `request()`。
- UI：可用輕量狀態列顯示 `progress.stage`；token 可附著在回覆區草稿，但 `done` 必須覆蓋為權威 view。

## 6. 依賴與部署

- `pyproject.toml`／`uv.lock`：加入相容範圍的 `fastapi`、`uvicorn`（釘 `<` 大版本上限，與專案慣例一致）。
- Compose／Dockerfile：app／pilot 啟動改 `uvicorn ...`；對外埠與 `PLATFORM_ORIGIN`／pilot origin 不變。
- 移除（或不再使用）stdlib `ThreadingHTTPServer` 啟動路徑；測試改 ASGI client。

## 7. 測試計畫

### 單元／ASGI

- 非串流 action 仍回 JSON view。
- 可串流 action：事件序至少含 `progress`（若有階段）與 `done`；有 plan 回覆時可含 `token`。
- Disconnect／cancel：斷開後取消被觸發（mock graph／上游）。
- `done` 的 view 形狀與舊 JSON view 欄位相容（`status`、`lookup_offer`、`recommendation` 等）。

### 回歸

- `tests.test_interrupt_gates`、public lookup、web／platform HTTP 測試改走 ASGI。
- CAS／pool、checkpoint、opt-in Postgres 仍綠。
- ruff 綠。

## 8. 文件

| 位置 | 變更 |
|---|---|
| `docs/ARCHITECTURE.md` | 允許 streaming＋FastAPI；拿掉「本批不做 streaming／換 server」；區分進度／token 與 committed view |
| `docs/ROADMAP.md` | 階段 4 標為本批落地 |
| `docs/DEVELOPMENT.md` | uvicorn 啟動、SSE 契約、取消／逾時 |
| `docs/DESIGN_DECISIONS.md` | 視需要新增／更新 DD：SSE 傳輸 ≠ 業務 commit |

## 9. 驗收清單

- [ ] Pilot 與 Platform 皆由 FastAPI／uvicorn 服務
- [ ] 可串流 action 同路徑 SSE；非串流仍 JSON
- [ ] 僅 plan 自然語言出 `token`；`done` view 可 render
- [ ] 斷線與 `turn_deadline` 會取消 run
- [ ] 前端可顯示進度／token 並在 `done` 後與現況一致
- [ ] interrupt／lookup／confirm 行為回歸綠
- [ ] 文件已允許 streaming；未做 WebSocket／messages 拆分
- [ ] unittest＋ruff 綠；ASGI 測涵蓋 SSE／取消

## 10. 風險

| 風險 | 緩解 |
|---|---|
| Handler 大搬移回歸 | 薄適配；先包 SSE 再刪 stdlib；ASGI 測鎖契約 |
| Token 與 commit 混淆 | 文件＋前端：唯 `done` 進 render |
| 斷線未取消燒錢 | 強制 cancel；測 disconnect |
| Interrupt 與 SSE 結束條件不清 | 明確 `done` 帶 view（含 offer／recommendation） |
| sync graph 堵 event loop | 計畫指定 thread offload／async 邊界 |

## 11. 實作順序（給計畫用）

1. 依賴＋文件解鎖；uvicorn 骨架掛上既有 JSON 行為（Pilot）
2. Platform 同骨架；compose／Dockerfile
3. Graph／session 串流適配（updates／custom → progress）
4. SSE 包裝＋前端解析；`done`／`error`
5. `plan_and_reply` token 串流
6. 斷線／逾時取消
7. 刪除 stdlib server 路徑；全量回歸
