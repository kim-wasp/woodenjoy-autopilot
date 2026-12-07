#!/bin/bash
# 점검용 (필요할 때 바꿔 써요)
# 12/7: 스레드 세 계정 팔로워 수 (Claude 안 씀)
python3 - <<'PY'
import os, requests
for name, env in [("infobay", "THREADS_TOKEN_INFOBAY"), ("sisibibi", "THREADS_TOKEN_SISIBIBI"), ("woodenjoy", "THREADS_TOKEN")]:
    tok = os.environ.get(env)
    if not tok: print(name, "토큰 없음"); continue
    r = requests.get("https://graph.threads.net/v1.0/me/threads_insights", params={"metric": "followers_count", "access_token": tok}, timeout=30).json()
    try: print("FOL", name, r["data"][0]["total_value"]["value"])
    except Exception: print("FOL", name, str(r)[:150])
PY
