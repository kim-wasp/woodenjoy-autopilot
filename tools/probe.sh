#!/bin/bash
python3 - <<'PY'
import os, requests, datetime
T=os.environ["THREADS_TOKEN"]; TH="https://graph.threads.net/v1.0"
r=requests.get(f"{TH}/me/threads",params={"fields":"id,text,timestamp,is_reply,is_quote_post,media_type,username","limit":60,"access_token":T},timeout=30).json()
for p in r.get("data",[]):
    ts=(datetime.datetime.strptime(p["timestamp"][:19],"%Y-%m-%dT%H:%M:%S")+datetime.timedelta(hours=9)).strftime("%m-%d %H:%M")
    if ts[:5] in ("12-10","12-14","12-15"):
        print("P",ts,p.get("media_type"),p.get("is_reply"),p.get("is_quote_post"),(p.get("text") or "")[:45].replace("\n"," / "))
PY
