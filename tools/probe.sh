#!/bin/bash
# 점검용 (필요할 때 바꿔 써요)
# 11/30: 스레드 계정별 최근 30일 성과 (속보/수다/일반 글 나눠서, 링크 클릭, 팔로워) — Claude 안 씀
python3 - <<'PY'
import os, json, time, requests, re
TH = "https://graph.threads.net/v1.0"
import glob
ISSUE = {}
for f in glob.glob("content/*/*/post.json"):
    p = json.load(open(f)); ids = (p.get("published") or {}).get("threads") or []
    if isinstance(ids, str): ids = [ids]
    k = "속보" if "-issue-" in f else ("구매가이드" if p.get("kind") == "buy" else "글 홍보")
    for i in ids[:1]: ISSUE[str(i)] = k
for f in glob.glob("status/threads_extra*.json"):
    for v in (json.load(open(f)).get("posted") or []):
        if isinstance(v, dict) and v.get("id"): ISSUE[str(v["id"])] = "수다"
since = int(time.time()) - 30 * 86400
for name, sec in [("woodenjoy", "THREADS_TOKEN"), ("infobay", "THREADS_TOKEN_INFOBAY"), ("sisibibi", "THREADS_TOKEN_SISIBIBI")]:
    tok = os.environ.get(sec)
    if not tok: print(name, "토큰 없음"); continue
    g = lambda u, **p: requests.get(u, params={**p, "access_token": tok}, timeout=30).json()
    acc = g(f"{TH}/me/threads_insights", metric="views,likes,replies,reposts,quotes,clicks,followers_count", since=since, until=int(time.time()))
    tot = {}
    for d in acc.get("data", []):
        v = d.get("total_value", {}).get("value")
        if v is None: v = sum(x.get("value", 0) for x in d.get("values", []))
        if d["name"] == "clicks": v = sum(x.get("value", 0) for x in d.get("link_total_values", [])) or v
        tot[d["name"]] = v
    print(f"== {name} 30일 계정 합계:", tot, acc.get("error", {}).get("message", ""))
    r = g(f"{TH}/me/threads", fields="id,text,timestamp,media_type", limit=100, since=since)
    if "error" in r: print("  글 목록 오류:", r["error"].get("message")); continue
    groups = {}
    for x in r.get("data", []):
        if x.get("media_type") == "REPOST_FACADE": continue
        t = x.get("text") or ""
        kind = ISSUE.get(x["id"], "일반")
        m = g(f"{TH}/{x['id']}/insights", metric="views,likes,replies,reposts")
        mm = {d["name"]: (d.get("values") or [{}])[0].get("value", 0) for d in m.get("data", [])}
        groups.setdefault(kind, []).append((mm.get("views", 0), mm.get("likes", 0), mm.get("reposts", 0), t[:28].replace("\n", " ")))
    for k, L in groups.items():
        L.sort(reverse=True)
        print(f"  {k}: {len(L)}개, 평균 조회 {sum(a for a,*_ in L)/len(L):.0f}, 평균 좋아요 {sum(b for _,b,*_ in L)/len(L):.1f}, 최고 {L[0][0]} ({L[0][3]})")
PY
