# 2026-12-06 AI 模擬需求方試驗資料

每種策略各有股票提醒與會議室預約的最終 session、逐輪 JSONL 和供應商呼叫
JSONL。試驗規則見 [protocol.md](protocol.md)。[blind-packets.json](blind-packets.json)
是交給 RD 盲評的對話，[blind-mapping.json](blind-mapping.json) 記錄封包與策略的對照。
從 repo 根目錄執行以下命令，可重算成本和呼叫數，再產生盲評封包。

```sh
cd docs/internal/evidence/ai-proxy-pilot-2026-12-06
python3 - <<'PY'
import json
from decimal import Decimal
from pathlib import Path

for arm in ("a", "b", "br"):
    calls = [
        json.loads(line)
        for path in sorted(Path(".").glob(f"{arm}-*.provider.jsonl"))
        for line in path.read_text().splitlines()
    ]
    cost = sum(Decimal(call["retained_usd"]) for call in calls)
    print(f"{arm}: {len(calls)} calls, USD {cost:.6f}")
PY
python3 blind.py
```

`turn.py` 是當時的單輪腳本。若要重跑，請從乾淨的暫存目錄執行腳本，
用原始 commit `735e925` 的 `src/` 作為 `PYTHONPATH`，並配置試驗使用的模型部署。
重播需求方可以依序使用各場次 `snapshot.messages` 中的使用者訊息。新的供應商輸出
與重新召集的 RD 評級可能不同。原始 RD 盲評摘要見 [試驗紀錄](../../../AI_PROXY_PILOT_2026-12-06.md)。
