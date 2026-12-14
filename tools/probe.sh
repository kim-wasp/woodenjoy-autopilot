#!/bin/bash
# 12/14 제습기 후보 보기 (상위 6개)
python3 - <<'PY'
import sys, json
sys.path.insert(0, "engine")
import coupang
out = {}
for kw in ["컴프레서 제습기 10L", "제습기 10L 1등급", "데시칸트 제습기", "제올라이트 제습기"]:
    out[kw] = [{"n": p["productName"][:60], "price": p.get("productPrice"), "r": bool(p.get("isRocket")), "rank": p.get("rank"), "url": p["productUrl"]} for p in coupang.search(kw, 6)]
print("RESULT " + json.dumps(out, ensure_ascii=False))
PY
