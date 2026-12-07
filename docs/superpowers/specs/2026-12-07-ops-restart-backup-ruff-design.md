# 可維運短週期：restart、備份、ruff 設計

- **日期：** 2026-12-07
- **來源：** 架構審查 §6 第二批 DP-1、DP-3、DP-6（窄切）；團隊決議順序：本批 →（薄驗證）→ LangGraph 階段 3
- **狀態：** 設計已核准，待實作計畫
- **不做：** mypy、Docker build CI、pip-audit／Dependabot、映像 digest 釘版、interrupt（階段 3）

## 1. 目標

降低主機重啟後服務不回來、無備份演練、CI 無靜態檢查的風險，範圍刻意小、可獨立 PR。

## 2. 作法

採**三件套最小落地**：compose `restart`、Postgres 備份／還原腳本＋文件、CI 加 ruff。不做完整 DP-6。

## 3. Compose（DP-1）

修改 `compose.yaml`：

- `db`：`restart: unless-stopped`
- `app`：`restart: unless-stopped`
- `migrate`：**不加** restart（一次性完成即退出）

修改 `compose.pilot.yaml`：

- `pilot`：`restart: unless-stopped`

## 4. 備份與還原（DP-3）

### 腳本

- `scripts/backup-postgres.sh`：從 Compose／`PG*`／`.env` 取得連線；產出帶時間戳的壓縮備份（建議 `backups/dialectic-YYYYMMDD-HHMMSS.sql.gz`）；預設目錄 `backups/`。
- `scripts/restore-postgres.sh`：還原指定檔；需明確目標；文件要求先停 `app`、還原、再啟動；腳本對破壞性操作要有確認或強制旗標（例如 `--yes`）。

實作優先：`docker compose exec -T db pg_dump -U dialectic dialectic`（與現有服務名／用戶一致），避免假設本機有 `psql`。

### 文件

`docs/DEVELOPMENT.md` 補：

- 如何備份／還原與一次演練清單
- 備份與 `PLATFORM_SETTINGS_KEY` 分開保管；無 key 的備份無法還原加密 API 金鑰
- （薄驗證）如何跑 `TEST_PLATFORM_POSTGRES=1`；註明 CI unittest job 已帶此環境變數

### Git

- `.gitignore` 加入 `backups/`（若尚未忽略）

## 5. Ruff 與 CI（DP-6 窄）

- 以 uv dev 依賴加入 `ruff`（釘相容範圍），更新 `uv.lock`
- `[tool.ruff]` 最小設定（目標目錄 `src`、`tests`；line-length 等跟現況或 ruff 預設，避免大重構）
- CI（`.github/workflows/ci.yml`）：在 unittest 前或並列加 `uv run ruff check src tests`
- 若現行碼大量違規：優先用可過 CI 的規則集／只修明顯錯誤；**禁止**本批為了 format 大改邏輯

`ruff format --check` 可選；若一次不過則本批可只做 `ruff check`。

## 6. 驗收

- [ ] `compose.yaml`／`compose.pilot.yaml` 有上述 restart；migrate 無 restart
- [ ] 備份腳本可對 Compose db 產出檔案；restore 文件步驟完整
- [ ] `backups/` 被 gitignore
- [ ] CI 含 ruff 且綠；既有 unittest（含 opt-in Postgres）仍綠
- [ ] DEVELOPMENT 含備份／還原／Postgres 整合測試說明

## 7. 風險

| 風險 | 緩解 |
|---|---|
| ruff 債暴衝 | 窄規則；必要時只 check |
| restore 誤寫庫 | `--yes`／確認；先停 app |
| 備份進版控 | gitignore `backups/` |

## 8. 完成後順序

本批 merge 後：薄驗證 0–2（若需要）→ LangGraph 階段 3（lookup／confirm interrupt）。
