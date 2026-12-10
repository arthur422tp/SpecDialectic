# 文件瘦身（DOC-6／DOC-7）設計

- **日期：** 2026-12-10
- **來源：** 《SpecDialectic 架構審查》DOC-6、DOC-7；優先序 #12；messages 表拆分（PR #8）已合併
- **狀態：** 設計已核准，待實作計畫
- **前置：** 開源／安全／LangGraph 0–4／ops／DB-2／DB-3 在 `main`
- **後續：** DOC-3 README 大改、DOC-8 版本統一、OpenAPI 產品化（非本批）

## 1. 目標與範圍

降低對外文件入口噪音：把內部決策、里程碑、評估與研究導向文件移到 `docs/internal/`；從對外表面移除「原始位元組無法取得／重建」說明（DOC-7），改存內部 provenance。

### 納入

| 項目 | 內容 |
|---|---|
| 範圍 | **僅 DOC-6 + DOC-7** |
| 對外保留 | `README`、`TRY`、`DEVELOPMENT`、`SPEC`、`ARCHITECTURE`、`DOMAIN_MODEL`、`AI_PROXY_PILOT_2026-12-06`、`images/`、`superpowers/` |
| 移入 internal | `DESIGN_DECISIONS`、`IMPLEMENTATION_PLAN`、`ROADMAP`、`EVALUATION`、`QUESTION_PLANNER`、`PRODUCT_SCENARIOS`、`PILOT_CASES`、`evidence/` |
| DOC-7 | 對外刪除重建說明；寫入 `docs/internal/provenance.md` |
| 入口 | 重寫 `docs/README.md`；新增 `docs/internal/README.md` |
| 連結 | 更新根 README 與對外活文件中的路徑；internal 內互指修正 |

### 刻意不做

- DOC-3 根 README 大改版
- DOC-8 版本／狀態標示統一
- 大幅刪減／改寫 `SPEC`／`ARCHITECTURE` 正文
- OpenAPI 產品化、CONTRIBUTING／SECURITY 等 DOC-9
- 強制改寫所有 `docs/superpowers/` 歷史計畫中的舊路徑（僅最小必要修補）

### 作法

採 **搬遷＋索引重寫（方案 1）**：`git mv` 進 `docs/internal/`，重寫對外索引與 provenance，不重寫規格契約本文。

## 2. 設計原則

1. **對外可讀優先**：新讀者從 `docs/README.md` 能在一屏內知道試用／部署／現行契約在哪。
2. **歷史不丟**：內部文件與 provenance 保留，不刪除研究內容。
3. **路徑誠實**：活連結指向現行位置；歷史 superpowers 快照不強制全文重寫。
4. **行為不變**：本批純文件；不改程式、migration、API。

## 3. 目錄邊界

### 3.1 留在 `docs/`

- `README.md`（重寫）
- `TRY.md`、`DEVELOPMENT.md`
- `SPEC.md`、`ARCHITECTURE.md`、`DOMAIN_MODEL.md`
- `AI_PROXY_PILOT_2026-12-06.md`
- `images/`、`superpowers/`

### 3.2 移至 `docs/internal/`（`git mv`）

- `DESIGN_DECISIONS.md`
- `IMPLEMENTATION_PLAN.md`
- `ROADMAP.md`
- `EVALUATION.md`
- `QUESTION_PLANNER.md`
- `PRODUCT_SCENARIOS.md`
- `PILOT_CASES.md`
- `evidence/`

### 3.3 新建

- `docs/internal/README.md` — 說明此目錄為內部規劃／決策／評估，非正式產品入門
- `docs/internal/provenance.md` — 原 `docs/README.md`「Source and revision note」全文（或等價中英說明）

## 4. 入口與連結

### 4.1 `docs/README.md`

- 刪除 Source and revision note（DOC-7）
- Reading order 僅列 §3.1 對外檔
- 明確連結至 [`internal/`](./internal/)
- 去掉「滿版內部編號文件同等入口」的觀感

### 4.2 根 `README.md`

- 維持 `TRY`／`DEVELOPMENT`／試驗報告／`docs/README` 設計文件入口
- 若有指向將搬移檔案的連結 → 改為 `docs/internal/...`

### 4.3 其他活文件

- 更新 `SPEC`、`ARCHITECTURE`、`DOMAIN_MODEL`、`DEVELOPMENT`、`TRY` 內指向已搬檔的相對連結
- `docs/internal/` 內檔案互指改為同目錄或正確相對路徑

### 4.4 `docs/superpowers/`

- 歷史 spec／plan 預設保留舊路徑字串（當代快照）
- 若某連結會被讀者當成「現行檔案位置」且明顯誤導，才做最小路徑修補或加註「已遷至 internal」

## 5. 驗證

| 檢查 | 期望 |
|---|---|
| DOC-7 | 對外 `docs/README.md`／根 README 無「原始位元組無法取得」／重建免責暗示 |
| DOC-6 | 內部檔在 `docs/internal/`；對外 README 可導航 |
| 連結 | 根 README、`docs/README`、對外活文件連結可解析 |
| 回歸 | `uv run python -m unittest discover -s tests` 仍綠（文件-only 預期無行為變） |

## 6. 核准摘要

| 決策 | 選擇 |
|---|---|
| 範圍 | DOC-6 + DOC-7 only |
| 對外集合 | 選項 B（契約檔留根目錄） |
| DOC-7 | 搬到 `internal/provenance.md` |
| 作法 | 搬遷＋索引重寫，不砍 SPEC／ARCHITECTURE 正文 |

## 7. 實作完成檢查

- [ ] 目標檔已 `git mv` 至 `docs/internal/`
- [ ] `docs/internal/README.md`、`provenance.md` 存在
- [ ] 對外 `docs/README.md` 已重寫且無重建說明
- [ ] 根 README 與對外活文件連結已更新
- [ ] 驗證 §5 通過
- [ ] 未做 DOC-3／DOC-8／規格大刪減
