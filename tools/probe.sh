#!/bin/bash
# 12/12: 스레드 키워드 검색 권한 확인 (조회만)
python3 - <<'PY'
import os, requests
TH = "https://graph.threads.net/v1.0"
for name in ["THREADS_TOKEN", "THREADS_TOKEN_INFOBAY", "THREADS_TOKEN_SISIBIBI", "THREADS_TOKEN_FORSMARTLIFE"]:
    tok = os.environ.get(name)
    if not tok: continue
    me = requests.get(f"{TH}/me", params={"fields": "username", "access_token": tok}, timeout=30).json()
    fl = requests.get(f"{TH}/me/threads_insights", params={"metric": "followers_count", "access_token": tok}, timeout=30).json()
    r = requests.get(f"{TH}/keyword_search", params={"q": "셀프인테리어", "search_type": "TOP", "fields": "id,username,text,permalink,timestamp", "access_token": tok}, timeout=30)
    d = r.json()
    others = [x for x in d.get("data", []) if x.get("username") != me.get("username")]
    print(name, me.get("username"), "팔로워", (fl.get("data") or [{}])[0].get("total_value"), "| 검색", r.status_code, "결과", len(d.get("data", [])), "남의 글", len(others), str(d.get("error", ""))[:150])
    for x in others[:3]: print("   @", x.get("username"), (x.get("text") or "")[:50].replace("\n"," "))
PY
