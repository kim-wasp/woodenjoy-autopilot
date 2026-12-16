#!/bin/bash
# 12/16 우드엔조이 스레드: 하루 글 수와 쿠팡 링크 들어간 수 (최근 14일)
python3 - <<'PY'
import os, requests, collections, datetime
T=os.environ["THREADS_TOKEN"]; TH="https://graph.threads.net/v1.0"
def pull(edge):
    out=[]; url=f"{TH}/me/{edge}"; p={"fields":"id,text,timestamp,permalink,is_reply,root_post","limit":100,"access_token":T,"since":int((datetime.datetime.utcnow()-datetime.timedelta(days=14)).timestamp())}
    while url and len(out)<500:
        r=requests.get(url,params=p,timeout=30).json(); out+=r.get("data",[]); url=(r.get("paging") or {}).get("next"); p=None
    return out
posts=pull("threads"); reps=pull("replies")
kst=lambda ts: (datetime.datetime.strptime(ts[:19],"%Y-%m-%dT%H:%M:%S")+datetime.timedelta(hours=9)).strftime("%m-%d")
day=collections.defaultdict(lambda:[0,0,0])
roots_cp=set()
for r in reps:
    t=r.get("text") or ""
    if "link.coupang" in t or "쿠팡 파트너스" in t or "coupa.ng" in t:
        roots_cp.add((r.get("root_post") or {}).get("id"))
for p in posts:
    d=kst(p["timestamp"]); day[d][0]+=1
    t=p.get("text") or ""
    if "link.coupang" in t or "쿠팡 파트너스" in t: day[d][1]+=1
    if p["id"] in roots_cp: day[d][2]+=1
print("DAY 날짜 | 본글 | 본문에 쿠팡 | 댓글에 쿠팡")
for d in sorted(day): print("DAY",d,*day[d])
print("TOTAL posts",len(posts),"replies",len(reps),"cp_roots",len(roots_cp))
PY
