# README 截圖與入口刷新（DOC-3）設計

- **日期：** 2026-12-10
- **來源：** 《SpecDialectic 架構審查》DOC-3；DOC-6／DOC-7（PR #9）已合併；規格紙 UI 當時刻意未更新截圖
- **狀態：** 設計已核准，隨本批實作
- **前置：** `main` 含 messages 表拆分與 docs slim-down
- **後續：** DOC-8 版本統一、OpenAPI 產品化（非本批）

## 1. 目標與範圍

根 README 的示範圖改成現行「規格紙」介面；中英入口仍講同一故事，不重寫產品定位。

### 納入

| 項目 | 內容 |
|---|---|
| 截圖 | 重拍 `docs/images/discovery.png`、`rd-handoff.png`（紙色、襯線、無綠頭白卡） |
| README | 中英皆嵌入兩圖；說明與畫面一致；不改試用指令表 |
| 紀錄 | 本設計稿 |

### 刻意不做

- DOC-8 版本／狀態標示統一
- 大幅刪減 `SPEC`／`ARCHITECTURE`
- OpenAPI、CONTRIBUTING／SECURITY
- 改前端樣式或文案

## 2. 截圖內容

沿用 README 既有股票到價提醒示範（對話可為示範文案，畫面須為真實介面）：

1. **探索：** 左訪談／右草稿（版本 2）、待釐清紅左邊線、下載 Markdown、交給 RD
2. **RD 審閱：** 送審草稿、技術備註、給需求方回覆、送出 RD 回覆

## 3. README

- 中文與英文區塊各自放兩張圖（英文不再只指到中文錨點）
- 維持成熟度／試驗份量誠實表述
- 啟動指令、TRY／DEVELOPMENT／試驗報告連結不變

## 4. 驗證

- 兩 PNG 為紙面 UI，非舊綠頭卡片
- 根 README 中英皆能看到圖
- 不改程式；`uv run python -m unittest discover -s tests` 仍綠（預期無行為變）

## 5. 完成檢查

- [x] 兩張截圖已更新
- [x] 根 README 中英嵌入截圖
- [x] 未改前端／OpenAPI／SPEC 大砍
