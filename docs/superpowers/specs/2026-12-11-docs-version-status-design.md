# 文件版本／狀態標示統一（DOC-8）設計

- **日期：** 2026-12-11
- **來源：** 《SpecDialectic 架構審查》DOC-8；DOC-3（PR #10）已合併
- **狀態：** 設計已核准，待實作計畫
- **前置：** `main` 含 docs slim-down 與 README 截圖刷新
- **後續：** OpenAPI 產品化、DOC-9、`question_events`／items 正規化（非本批）

## 1. 目標與範圍

統一設計文件表頭的欄位名與文件狀態詞，讓讀者分清「該文件版號／design package／文件角色」，不重寫正文、不 bump 版號數字。

### 納入

| 項目 | 內容 |
|---|---|
| 對外 | `docs/README.md`、`SPEC.md`、`ARCHITECTURE.md`、`DOMAIN_MODEL.md` |
| 內部 | `docs/internal/DESIGN_DECISIONS.md`、`ROADMAP.md`、`IMPLEMENTATION_PLAN.md`、`EVALUATION.md`、`QUESTION_PLANNER.md` |
| 表頭 | 共用欄位模板＋`Doc status` 小詞表 |
| 索引 | `docs/README` 頂部套件行與閱讀表用語對齊 |
| 紀錄 | 本設計稿 |

### 刻意不做

- bump `Document version`／`Design package` 數字
- 重寫正文、大砍 SPEC／ARCHITECTURE
- 改決策表內的 `accepted`／`experimental`／`deferred`（內容狀態 ≠ 文件表頭）
- OpenAPI、CONTRIBUTING／SECURITY（DOC-9）
- 為 `TRY.md`／`DEVELOPMENT.md` 補完整版本表頭
- `question_events`／items 正規化

### 作法

採**共用表頭模板**（不大改版號、不刪 per-doc version）。

## 2. 表頭模板

每份納入的設計文件表頭改用下列欄位（適用才保留）：

| 欄位 | 意義 |
|---|---|
| `Document version` | 該文件自身版號（沿用現有數字） |
| `Design package` | 套件基線（沿用 `v1.1.0`） |
| `Doc status` | 文件角色；只用 §3 詞表 |
| `Last updated` | 表頭／契約敘述最後對齊日；本批改表頭時設為 `2026-12-11` |
| `Authority` | 權威來源連結（有才寫） |
| `Scope` | 階段邊界（需要時保留，例如 P0a only） |

取代／對齊現有混用欄位：

- `Version` → `Document version`
- `Design release` → `Design package`（括號說明可縮短，不改數字）
- 散文式 `Status:` → `Doc status` 詞表值（可另加半句說明，但狀態值本身必須是詞表）
- `Date` → `Last updated`

## 3. Doc status 詞表

| 值 | 用於 |
|---|---|
| `active-contract` | SPEC、ARCHITECTURE、DOMAIN_MODEL |
| `planning-record` | DESIGN_DECISIONS、IMPLEMENTATION_PLAN |
| `deferred` | ROADMAP |
| `protocol` | EVALUATION、QUESTION_PLANNER |

## 4. 逐檔對齊

| 檔案 | Doc status | 備註 |
|---|---|---|
| `docs/SPEC.md` | `active-contract` | 保留 Project type／Current implementation scope／Previous version 若仍有用；欄位名對齊模板 |
| `docs/ARCHITECTURE.md` | `active-contract` | |
| `docs/DOMAIN_MODEL.md` | `active-contract` | |
| `docs/internal/DESIGN_DECISIONS.md` | `planning-record` | |
| `docs/internal/IMPLEMENTATION_PLAN.md` | `planning-record` | |
| `docs/internal/ROADMAP.md` | `deferred` | |
| `docs/internal/EVALUATION.md` | `protocol` | |
| `docs/internal/QUESTION_PLANNER.md` | `protocol` | |
| `docs/README.md` | — | 頂部改為 design package + Last updated 用語；閱讀表 `Version` 欄改名 `Document version`；Responsibility 不變 |

正文中的 companion 版號交叉引用本批**不強制**重寫；僅表頭與 `docs/README` 索引用語。

## 5. 驗證

- 納入檔表頭使用 §2 欄位名；不再混用 `Version`／`Date`／散文 `Status` 作為主標籤
- `Doc status` 只出現 §3 詞表值
- 各檔 `Document version` 與 `Design package` 數字與改前相同
- 不改程式；`uv run python -m unittest discover -s tests` 仍綠（預期無行為變）

## 6. 完成檢查

- [ ] 九個目標檔（含 docs/README）表頭／索引已對齊
- [ ] Doc status 詞表無自由發揮
- [ ] 未 bump 版號、未改 OpenAPI／TRY／DEVELOPMENT 表頭補齊、未動 question_events
