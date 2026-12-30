#!/usr/bin/env bash
# 12/31: 세 스레드 계정의 최근 글과 댓글을 그대로 읽기 (올리거나 지우지 않음)
python3 - <<'P'
import os, requests
for n in ("THREADS_TOKEN","THREADS_TOKEN_INFOBAY","THREADS_TOKEN_SISIBIBI"):
    t=os.environ.get(n)
    for kind in ("threads","replies"):
        r=requests.get(f"https://graph.threads.net/v1.0/me/{kind}",params={"fields":"id,timestamp,permalink,text,media_type,is_quote_post,root_post","limit":25,"access_token":t},timeout=30)
        print("==",n,kind,r.status_code)
        for x in r.json().get("data",[]):
            print(x["timestamp"],x["id"],x.get("permalink"),x["media_type"],(x.get("root_post") or {}).get("id",""),repr((x.get("text") or "")[:70]))
P
