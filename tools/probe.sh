#!/bin/bash
# 12/12: 우드엔조이 스레드 최근 글 조회수 비교 (조회만)
python3 - <<'PY'
import os, requests
TH = "https://graph.threads.net/v1.0"; tok = os.environ["THREADS_TOKEN"]
me = requests.get(f"{TH}/me", params={"fields": "id,username", "access_token": tok}, timeout=30).json()
fl = requests.get(f"{TH}/{me['id']}/threads_insights", params={"metric": "followers_count", "access_token": tok}, timeout=30).json()
print("팔로워", fl.get("data", [{}])[0].get("total_value"))
posts = requests.get(f"{TH}/me/threads", params={"fields": "id,text,timestamp,permalink", "limit": 25, "access_token": tok}, timeout=30).json().get("data", [])
for p in posts:
    m = requests.get(f"{TH}/{p['id']}/insights", params={"metric": "views,likes,replies,reposts,shares", "access_token": tok}, timeout=30).json().get("data", [])
    v = {x["name"]: x["values"][0]["value"] for x in m}
    print(p["timestamp"][:16], v, (p.get("text") or "").split("\n")[0][:40])
PY
