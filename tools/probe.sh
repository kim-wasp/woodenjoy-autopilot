#!/bin/bash
# 12/9: 우드엔조이 샤시 글 스레드 링크 대댓글 실제 내용 확인 (읽기만)
python3 - <<'PY'
import os, requests
for i in ["18172992193466938", "18122505928791868", "17918518227554626"]:
    r = requests.get(f"https://graph.threads.net/v1.0/{i}", params={"fields": "text,permalink,is_reply", "access_token": os.environ["THREADS_TOKEN"]}, timeout=30)
    print(i, r.status_code, r.text[:900])
PY
