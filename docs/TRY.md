# 在自己的電腦上試 · Try it locally

[繁體中文](#zh-hant) · [English](#english)

最短的啟動方式在 [專案首頁](../README.md)。這裡是同一組指令，加上金鑰、重新啟動與舊路徑的注意事項。帳號與部署見 [開發與部署](DEVELOPMENT.md)。

<a id="zh-hant"></a>

## 繁體中文

在 repo 根目錄任選一種方式。這三種都不必先建 `.env`。

| 方式 | 指令 |
| --- | --- |
| 本機瀏覽器，需 Python 3.11+ 與 uv | `uv run --locked python -m discovery.web` |
| Docker 瀏覽器，需 Docker Compose | `docker compose -f compose.pilot.yaml up --build` |
| 終端機，需 Python 3.11+ 與 uv | `uv run --locked specdialectic` |

`uv sync --locked` 會安裝 `specdialectic` 套件，因此 `uv run --locked python -m discovery.web` 不需要再設 `PYTHONPATH=src`。舊的 `PYTHONPATH=src uv run --locked python main.py` 仍可使用。

瀏覽器開啟 [http://127.0.0.1:8765](http://127.0.0.1:8765)。第一次開始對話時，填入支援 JSON 模式的 **Chat Completions 完整網址、模型名稱與選填的 API 金鑰**。終端機版會互動詢問同樣的資訊。使用金鑰時，模型端點須使用 HTTPS。

每次開新對話，可選 **快速探索**，讓助手邊聊邊更新草稿，或選 **獨立審查**，多一步檢查待確認事項，並在適合時請你確認草稿。單機試用版重新啟動後需重新設定模型。需要帳號、多方交接和持久儲存時，請使用 [多人平台](DEVELOPMENT.md#multi-project-platform-via-docker-compose)。

---

<a id="english"></a>

## English

The short start is on the [project README](../README.md). This page repeats those commands and adds the notes on keys, restarts, and the older path. Accounts and deployment are in [development and deployment](DEVELOPMENT.md).

Run one of these from the repository root. None of them needs an `.env` file first.

| Run with | Command |
| --- | --- |
| Local browser, with Python 3.11+ and uv | `uv run --locked python -m discovery.web` |
| Docker browser, with Docker Compose | `docker compose -f compose.pilot.yaml up --build` |
| Interactive terminal, with Python 3.11+ and uv | `uv run --locked specdialectic` |

`uv sync --locked` installs the `specdialectic` package, so `uv run --locked python -m discovery.web` works without `PYTHONPATH=src`. The older `PYTHONPATH=src uv run --locked python main.py` form still works.

Open [http://127.0.0.1:8765](http://127.0.0.1:8765) for the browser version. Enter a **full Chat Completions URL**, **model name**, and **API key if required**. The endpoint needs JSON mode and must use HTTPS if you supply a key. The interactive terminal asks for the same details. The current browser interface is in Traditional Chinese.

For each new conversation, choose **Quick discovery** to update the draft as you talk, or **Independent review** for an extra check of open issues and a draft confirmation prompt when appropriate. The single-machine pilot asks for model settings again after a restart. For accounts, shared handoffs, and persistent storage, use the [team platform](DEVELOPMENT.md#multi-project-platform-via-docker-compose).
