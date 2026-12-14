#!/bin/bash
# 12/14 엉뚱한 쿠팡 상품 4개 다시 찾기 (relevant 검사 통과하는 것만)
python3 - <<'PY'
import sys, json
sys.path.insert(0, "engine")
import coupang
out = {}
for key, kw in [("6-4mm", "샷시 모헤어 비접착 하이샷시 6.4mm"), ("post-15", "샷시 풍지판 잘라쓰는 날개형"),
                ("10-1", "제습기 10리터 컴프레서 1등급"), ("post-19", "데시칸트 제습기 제올라이트")]:
    p = coupang.find(kw)
    out[key] = {"url": p["productUrl"], "picked": p["productName"][:80], "price": p.get("productPrice"), "rocket": bool(p.get("isRocket"))} if p else None
print("RESULT " + json.dumps(out, ensure_ascii=False))
PY
