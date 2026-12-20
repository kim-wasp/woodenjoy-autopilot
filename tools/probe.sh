#!/bin/bash
# 12/20 시시비비 독자 투표 준비: 커먼센스 카드 구조 확인 (읽기만)
python3 - <<'PY'
import sys, json, re, requests
sys.path.insert(0, "engine")
from commonsense import DB
from common import load_site
db = DB(load_site("infobay").get("app") or {})
rows = db.get("cards", {"select": "*", "limit": 2, "order": "id.desc"})
print("CARD", json.dumps(rows, ensure_ascii=False)[:1500])
print("CATS", json.dumps(db.get("categories", {"select": "*"}), ensure_ascii=False)[:1500])
print("TRACKS", sorted({r.get("track") for r in db.get("cards", {"select": "track", "limit": 5000})}))
print("STATUS", sorted({str(r.get("status")) for r in db.get("cards", {"select": "status", "limit": 5000})}))
print("RESP", json.dumps(db.get("responses", {"select": "*", "limit": 1}), ensure_ascii=False)[:400])
h = requests.get("https://myinfobay.com/", timeout=30).text
js = set(re.findall(r'/_next/static/chunks/[^"]+\.js', h))
for u in js:
    t = requests.get("https://myinfobay.com" + u, timeout=30).text
    for k in set(re.findall(r'(sb_publishable_[A-Za-z0-9_\-]+|eyJ[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{10,})', t)):
        print("ANONKEY_FOUND", k[:18] + "...", len(k))
PY
