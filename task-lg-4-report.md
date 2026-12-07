# Task lg-4：checkpoint 下的 model_attempts 會跨輪累積

## 狀態

已修復。`langgraph` 1.2.25 有 `Overwrite`，因此用它清空通道，沒有把空的 `right` 改成取代。

## 原因

`model_attempts` 的 reducer 在 `right` 為空時仍保留 `left`。`reset_turn` 回傳 `[]` 清不掉 `InMemorySaver` 裡上一輪的嘗試，同一 `thread_id` 會一直累加，最後撞上 `max_attempts=4`。

`model_step` 還直接 `append` 通道上的 list，節點沒有把嘗試當成 state update 回傳。checkpoint 看到的是原地修改，而不是 reducer 合併出來的新值。

## 修法

1. `reset_turn` 對 `model_attempts` 回傳 `Overwrite([])`，繞過 reducer，每輪從空清單開始。
2. `merge_model_attempts` 維持原語意：非空的 `right` 依 `id` 併入 `left`（已存在的 id 略過）；空的 `right` 仍保留 `left`。清空只走 `Overwrite`。
3. `model_step` 只把本輪新嘗試放進 `attempt_updates = {"model_attempts": [...]}`，不再改通道上的 list。`propose` / `chat` / `extract` / `review` / `repair` / `plan` 成功與失敗路徑都把這份更新放進節點回傳值，由 reducer 依 id 合併。

## 測試

- `tests.test_graph_checkpoint.GraphCheckpointTests.test_inmemory_saver_bounds_attempts_across_turns`：同一 `thread_id` 連續 4 輪成功呼叫，每輪 `model_attempts` 都是 `extract, review, plan`（長度 3，且 `<= 4`），不會逐輪變長。
- `test_merge_model_attempts_empty_right_keeps_left`：空的 `right` 仍保留 `left`。
- `uv run python -m unittest tests.test_model_discovery tests.test_graph_checkpoint tests.test_graph tests.test_recording_repair tests.test_baseline tests.test_public_lookup`：47 項通過。

## 備註

`InMemorySaver` 還原 `discovery.state` 的 dataclass 時會警告未註冊的 msgpack 型別。這次沒有改 allowlist；嚴格 msgpack 留給後續 checkpoint 任務。
