#!/bin/bash
# 12/20 독자 투표 문장 3개 고치기 (카드 표)
python3 - <<'PY'
import sys, json, requests
sys.path.insert(0, "engine")
import polls
from common import load_site
db = polls._db(load_site("sisibibi"))
for cid, st in json.load(open("status/poll_fix.json")).items():
    r = requests.patch(f"{db.url}/cards", headers=db.h, params={"id": f"eq.{cid}", "category": "eq.시시비비"}, json={"statement": st}, timeout=30)
    print("FIX", cid, r.status_code)
PY
