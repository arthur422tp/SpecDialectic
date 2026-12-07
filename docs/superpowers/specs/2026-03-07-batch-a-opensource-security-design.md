# Batch A：開源與安全前必做（P0）設計

- **日期：** 2026-03-07
- **來源：** 架構審查《SpecDialectic 架構審查與 LangGraph 改造計畫》§6 第一批
- **狀態：** 設計已核准，待實作計畫
- **後續批次：** 不在本文件範圍（LangGraph、messages 拆表、CI 強化等）

## 1. 目標與範圍

依審查報告第一批 P0，讓 SpecDialectic 具備開源與基本上線前的合規／安全底線。

### 納入

| ID | 項目 |
|---|---|
| DOC-1 | 新增 MIT `LICENSE` |
| DP-7 | `pyproject.toml` 更名為 `specdialectic`，補 build-system 與 entry points |
| DOC-2 | README 中英成熟度聲明 |
| DB-1 | `platform_model_settings` 的 API 金鑰以 Fernet 加密儲存 |
| AU-1 / AU-2 | scrypt N=2¹⁷；PHC 字串格式；登入成功時升級舊 hash |
| AU-4（最小） | 改密碼、停用帳號、登出全部裝置 |

### 刻意不做

- 忘記密碼、MFA、OIDC
- AU-3（帳號層限流改 IP）
- LangGraph、checkpointer、interrupt
- messages 表拆分、其餘 P1／P2
- CONTRIBUTING／SECURITY／CHANGELOG（DOC-9）

完成後對本批變更 **commit 並 push 到遠端**。

## 2. 作法選擇

採 **最小合規**：只落地 P0 所需行為，CLI 為帳號管理主路徑；登出全部與改密碼提供已登入 API。不引入 argon2、完整帳號 UI、OIDC。

## 3. 金鑰加密（DB-1）

### 環境變數

- `PLATFORM_SETTINGS_KEY`：Fernet key（url-safe base64，32 bytes raw key）。
- `.env.template` 與 `docs/DEVELOPMENT.md` 說明產生方式，例如：

```sh
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### 儲存格式

寫入 `platform_model_settings.settings` jsonb：

```json
{
  "endpoint": "...",
  "model": "...",
  "api_key_enc": "<fernet token>"
}
```

不再將明文 `api_key` 寫入資料庫。

### 行為

| 情境 | 行為 |
|---|---|
| setup／寫入且 `api_key` 非空，但缺主金鑰 | 拒絕；回明確錯誤；不寫入明文 |
| setup／寫入且 `api_key` 為空 | 允許；settings 可不含 `api_key_enc`（本機無認證端點） |
| 讀取密文 | Fernet 解密後交給 `make_model` |
| 既有明文列 + 有主金鑰 | 懶遷移：讀取後改寫為 `api_key_enc` |
| 既有列含 `api_key` 或 `api_key_enc`，執行時無主金鑰 | 拒絕載入；日誌不印金鑰 |
| 既有列無金鑰欄位（僅 endpoint／model） | 允許載入 |
| 解密失敗 | 視為設定無效；需重設 key 或重新 setup |

### 依賴

- 新增 `cryptography`（釘版範圍，與現有 `<` 上限風格一致）。

## 4. 密碼雜湊（AU-1／AU-2）

### 新格式（PHC）

```
$scrypt$ln=17,r=8,p=1$<salt_b64>$<digest_b64>
```

- `ln=17` ⇒ N=2¹⁷
- `r=8`, `p=1` 維持與現況相同

### 相容與升級

- `verify_password` 同時接受：
  - 舊格式：`salt_hex:digest_hex`（N=16384）
  - 新 PHC 格式
- 登入成功且為舊格式 → 當場以新參數重雜湊寫回 `accounts.password_hash`
- CLI `add-user` 一律寫新格式

### 停用欄位

Migration `006_account_security.sql`：

```sql
ALTER TABLE accounts ADD COLUMN disabled_at timestamptz NULL;
```

登入時若 `disabled_at IS NOT NULL`，回傳與錯誤密碼相同的 `401`（「帳號或密碼不正確。」），不洩漏帳號狀態。

## 5. 帳號生命週期（AU-4）

| 能力 | 介面 | 行為 |
|---|---|---|
| 改密碼 | CLI `change-password <email>`；API `change_password`（需登入 + 舊密碼） | 驗證舊密碼 → 新 PHC hash → 刪除該帳號**全部** `login_sessions`（含目前裝置） |
| 停用帳號 | CLI `disable-user <email>` | 設 `disabled_at = now()`；刪除該帳號全部 session |
| 登出全部 | API `logout_all`（需登入） | `DELETE FROM login_sessions WHERE account_id = …`；清 cookie |
| 既有 `logout` | 不變 | 只刪目前 token |

密碼長度規則維持 12–256 字元。

### API 契約（平台 `action`）

- `change_password`：body 含 `current_password`、`new_password`；成功後需重新登入。
- `logout_all`：無額外欄位；成功回 `{ "ok": true }` 並清 cookie。

## 6. 打包與文件（DOC-1／DP-7／DOC-2）

### LICENSE

- 根目錄 MIT `LICENSE`。

### `pyproject.toml`

- `name = "specdialectic"`
- 補 `[build-system]`（hatchling）
- `[project.scripts]`：
  - `specdialectic` → `discovery.runner:main`
  - `specdialectic-platform-db` → `discovery.platform_db:main`
- 使 `uv sync`／安裝後不必依賴 `PYTHONPATH=src`（文件可並列過渡指令）

### README

- 繁中與英文各加成熟度聲明：此為 pilot；評估僅 2 個案例且由 AI 代理扮演需求方；結構化加獨立審查優於一般對話的核心假設**尚未被證據支持**；可連到 `docs/AI_PROXY_PILOT_2026-12-06.md`。

### 其他文件

- `docs/DEVELOPMENT.md`：金鑰加密、改密碼／停用／登出全部操作說明；更新「金鑰存 DB」敘述。
- Compose：若使用 `.env`，確保 `PLATFORM_SETTINGS_KEY` 傳入 app。
- 本批不加 ruff／型別檢查／Dependabot（屬 DP-6）。

## 7. 錯誤處理摘要

| 情境 | 回應 |
|---|---|
| 缺主金鑰卻要存 API key | 503（或同等）+ 明確訊息 |
| 解密失敗 | 設定無效 |
| 停用帳號登入 | 401，與錯誤密碼相同文案 |
| 改密碼：舊密碼錯 | 401 |
| 改密碼：新密碼長度不符 | 400／CLI `parser.error` |
| `logout_all` 未登入 | 401「請先登入。」 |

## 8. 測試計畫（TDD）

實作採 Red → Green；順序建議：

1. PHC hash round-trip；舊格式仍可驗證；登入成功後升級
2. Fernet 加解密；無 key 拒寫；懶遷移明文 → `api_key_enc`
3. `change_password` 使所有 session 失效
4. `disabled_at` 擋登入（訊息不區分）
5. `logout_all` 清除該帳號所有 session
6. package metadata／entry point 可解析

既有 `unittest`／可選 Postgres 測試須保持綠燈。

## 9. 驗收清單

- [ ] 根目錄有 MIT `LICENSE`
- [ ] `pyproject` name=`specdialectic`，含 build-system 與 scripts
- [ ] README 中英成熟度聲明
- [ ] 新寫入 settings **無**明文 `api_key`
- [ ] 無 `PLATFORM_SETTINGS_KEY` 時無法把金鑰寫進 DB
- [ ] 新密碼為 PHC scrypt（ln=17）；舊 hash 登入後升級
- [ ] 可改密碼；改完既有 session 失效
- [ ] 可停用帳號；停用後無法登入
- [ ] `logout_all` 清掉該帳號所有 session
- [ ] 相關測試通過；本批已 commit 並 push

## 10. 風險與假設

- OWASP scrypt 建議值採審查報告之 N=2¹⁷；實作前不另引入 argon2。
- checkpoint／LangGraph 不在本批；不改 `graph.py` 行為。
- 懶遷移假設部署者會設定同一個 `PLATFORM_SETTINGS_KEY`；換 key 需重新 setup 模型設定。
