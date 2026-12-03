#!/bin/bash
# 점검용 (필요할 때 바꿔 써요)
# 12/4: 11/16 벽 구멍 퍼티 글의 '링크 필요' 쿠팡 상품 링크 채우기 (Claude 안 씀, 쿠팡 API 2회)
python3 - <<'PY'
import json, sys
sys.path.insert(0, "engine")
import coupang
f = "topics/coupang_links.json"
d = json.load(open(f))
items = [i for i in d["items"] if "wall-hole-filling" in (i.get("post_dir") or "") and not i.get("url")]
print("대상", [i["name"] for i in items])
n = coupang.fill(items, "12/04")
for i in items: print("LINK", i["name"], "|", i.get("product_name") or i.get("title") or "", "|", i.get("url"))
json.dump(d, open(f, "w"), ensure_ascii=False, indent=2)
PY
