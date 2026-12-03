#!/bin/bash
# 점검용 (필요할 때 바꿔 써요)
# 12/4: 11/16 벽 구멍 퍼티 글 쿠팡 상품 링크 만들기 (Claude 안 씀, 쿠팡 API 최대 4회)
python3 - <<'PY'
import sys
sys.path.insert(0, "engine")
import coupang
items = [{"name": "월패치 석고보드 보수 패치", "search": "월패치 석고보드 보수", "url": ""},
         {"name": "벽 보수 퍼티 내부용 (헤라 포함)", "search": "벽 보수 퍼티 메꾸미", "url": ""}]
coupang.fill(items, "12/04")
for i in items: print("LINK", i["name"], "|", i.get("product") or i.get("product_name") or "", "|", i.get("url"))
PY
