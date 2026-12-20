#!/bin/bash
# 12/20 독자 투표 실제 흐름 시험 (poll.js 와 같은 순서) → 시험 표는 지워요
python3 - <<'PY'
import sys, re, requests
sys.path.insert(0, "engine")
import polls
from common import load_site
js = requests.get("https://sisibibinote.kr/js/poll-config.js", timeout=30).text
url = re.search(r'url: "([^"]+)"', js).group(1); key = re.search(r'key: "([^"]+)"', js).group(1)
H = {"apikey": key, "Content-Type": "application/json", "Origin": "https://sisibibinote.kr"}
a = requests.post(url + "/auth/v1/signup", headers=H, json={"data": {}}, timeout=30)
print("SIGNUP", a.status_code, a.headers.get("access-control-allow-origin"))
s = a.json(); tok = s["access_token"]; uid = s["user"]["id"]
v = requests.post(url + "/rest/v1/responses?on_conflict=card_id,user_id", headers={**H, "Authorization": "Bearer " + tok, "Prefer": "resolution=merge-duplicates,return=minimal"},
                  json={"card_id": "SBB-17", "user_id": uid, "answer": "UNKNOWN"}, timeout=30)
print("VOTE", v.status_code, v.text[:200])
r = requests.post(url + "/rest/v1/rpc/card_results", headers={**H, "Authorization": "Bearer " + tok}, json={"p_card_id": "SBB-17"}, timeout=30)
print("RESULT", r.status_code, r.text[:200])
page = requests.get("https://sisibibinote.kr/posts/impeachment-meaning-chief-justice-dec-15-vote-susp/", timeout=30).text
print("PAGE", 'data-poll="SBB-17"' in page, "poll.js" in page)
db = polls._db(load_site("sisibibi"))
d = requests.delete(f"{db.url}/responses", headers=db.h, params={"user_id": f"eq.{uid}"}, timeout=30)
print("CLEAN", d.status_code)
PY
