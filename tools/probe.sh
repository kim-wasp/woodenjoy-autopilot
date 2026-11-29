#!/bin/bash
# 점검용 (필요할 때 바꿔 써요)
# 11/29: 쿠팡 파트너스 리포트 API 가 되는지 (Claude 안 씀, 무료). 금액·건수만 찍어요
cd engine && python3 - <<'PY'
import json, coupang
from datetime import date, timedelta
e = date.today() - timedelta(days=1); s = e - timedelta(days=29)
for k in ("clicks", "orders", "commission"):
    d = coupang.report(k, s.strftime("%Y%m%d"), e.strftime("%Y%m%d"))
    if d is None:
        print(k, "→ 못 받음"); continue
    rows = d if isinstance(d, list) else d.get("data") or d
    print(k, "→ 행", len(rows) if hasattr(rows, "__len__") else "?", "| 예시 키:", list(rows[0].keys()) if isinstance(rows, list) and rows else rows if not isinstance(rows, list) else "[]")
    if isinstance(rows, list):
        print("   최근:", json.dumps(rows[-5:], ensure_ascii=False)[:600])
PY
