#!/bin/bash
# 12/20 시시비비 투표 카드 시험 넣기 → 지우기
python3 - <<'PY'
import sys, json, requests
sys.path.insert(0, "engine")
from commonsense import DB
from common import load_site
db = DB(load_site("infobay").get("app") or {})
row = {"id": "SBB-0", "statement": "시험 카드(곧 지워요)", "track": "POLL", "category": "시시비비", "region_scope": "KR", "locale": "ko-KR", "is_event": False, "status": "draft"}
for tr, cat in [("POLL", "시시비비"), ("NORM", "시시비비"), ("POLL", "공공·매너")]:
    row.update(track=tr, category=cat)
    r = requests.post(f"{db.url}/cards", headers={**db.h, "Prefer": "return=representation"}, json=row, timeout=30)
    print("TRY", tr, cat, r.status_code, r.text[:250])
    if r.status_code < 300:
        x = requests.post(f"{db.url}/rpc/card_results", headers=db.h, json={"p_card_id": "SBB-0"}, timeout=30)
        print("RPC", x.status_code, x.text[:300])
        d = requests.delete(f"{db.url}/cards", headers=db.h, params={"id": "eq.SBB-0"}, timeout=30)
        print("DEL", d.status_code)
        break
PY
