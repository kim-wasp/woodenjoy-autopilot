"""구글 검색 성적 분석 (서치 콘솔 Search Analytics API, 무료) — 12/4 사장님 요청 (OpenSEO 방식을 우리 프로그램에 직접)

OpenSEO 가이드의 1~4번을 서치 콘솔 데이터로 그대로 해요 (추가 도구, 추가 비용 없음)
1. 2페이지(11~20위) 글 중 조금 고치면 1페이지 갈 글
2. 노출은 많은데 클릭이 적은 글 → 제목 고칠 후보
3. 사이트마다 제일 먼저 고칠 것 3개
4. 매주 월요일 지난주 성적 + 할 일 (휴대폰 알림)
결과: status/gsc_report.json (관리화면 '구글 성적'), 월요일엔 ntfy 알림
12/10 추가 (open-seo-mcp-skills 의 rank-tracking / seo-audit 방식, Ryze 유료 연결 없이 서치 콘솔로)
5. 검색어 순위 변화: 최근 28일 vs 그 전 28일 → 떨어진 검색어(클릭 잃은 순), 새로 생긴 검색어
6. 클릭이 30% 넘게 줄어든 글
7. 같은 검색어에 우리 글 2편 이상이 나와 서로 클릭을 나눠 먹는 경우(카니발리제이션) → 한 편으로 합치거나 각도 나누기
8. 사이트별 노출 검색어 목록(all_queries) → 글 만들 때 '이미 노출되는 검색어' 로 넘겨서 겹치는 새 글을 막아요
비밀키: GSC_SA_JSON (index_check 와 같은 서비스 계정)
사용: python3 tools/gsc_report.py [--notify]
"""
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from index_check import google_token  # noqa: E402

KST = timezone(timedelta(hours=9))
NOW = datetime.now(KST)
OUT = ROOT / "status/gsc_report.json"
SITES = {"sisibibi": "sc-domain:sisibibinote.kr", "forsmartlife": "https://forsmartlife.com/", "infobay": "sc-domain:myinfobay.com"}
NAMES = {"sisibibi": "시시비비", "forsmartlife": "forsmartlife", "infobay": "myinfobay"}
# 순위별 기대 클릭률(대략). 이보다 많이 낮으면 제목·설명 문제로 봐요
EXP_CTR = {1: .25, 2: .15, 3: .10, 4: .07, 5: .05, 6: .04, 7: .03, 8: .025, 9: .02, 10: .02}


def query(tok, prop, start, end, dims, limit=5000):
    r = requests.post(f"https://searchconsole.googleapis.com/webmasters/v3/sites/{quote(prop, safe='')}/searchAnalytics/query",
                      headers={"Authorization": f"Bearer {tok}"}, timeout=60,
                      json={"startDate": str(start), "endDate": str(end), "dimensions": dims, "rowLimit": limit})
    r.raise_for_status()
    return r.json().get("rows", [])


def titles():
    """글 주소 → 우리 글 제목/폴더 (content/*/post.json)"""
    out = {}
    for f in (ROOT / "content").glob("*/*/post.json"):
        try:
            p = json.loads(f.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        u = ((p.get("published") or {}).get("blog_url") or "").replace("https://commonsense-one.vercel.app/", "https://myinfobay.com/")
        if u.startswith("http"):
            out[u.rstrip("/")] = {"title": p.get("title", ""), "dir": str(f.parent.relative_to(ROOT))}
    return out


def analyze(tok, sid, prop, known):
    end = date.today() - timedelta(days=2)  # 서치 콘솔은 2~3일 늦게 들어와요
    start = end - timedelta(days=27)
    pages = query(tok, prop, start, end, ["page"])
    pq = query(tok, prop, start, end, ["page", "query"])
    wk_end, wk_start = end, end - timedelta(days=6)
    wk = query(tok, prop, wk_start, wk_end, ["date"])
    prev = query(tok, prop, wk_start - timedelta(days=7), wk_start - timedelta(days=1), ["date"])
    p_end, p_start = start - timedelta(days=1), start - timedelta(days=28)
    prev_q = {r["keys"][0]: r for r in query(tok, prop, p_start, p_end, ["query"])}
    prev_p = {r["keys"][0]: r for r in query(tok, prop, p_start, p_end, ["page"])}
    cur_q = {r["keys"][0]: r for r in query(tok, prop, start, end, ["query"])}
    top_q = {}
    for r in pq:
        page, q = r["keys"]
        if r["impressions"] > top_q.get(page, {}).get("impressions", 0):
            top_q[page] = {"query": q, "impressions": r["impressions"], "position": round(r["position"], 1)}
    info = lambda u: known.get(u.rstrip("/"), {})  # noqa: E731
    page2, lowctr = [], []
    for r in pages:
        u = r["keys"][0]
        pos, imp, clk = r["position"], r["impressions"], r["clicks"]
        row = {"url": u, "title": info(u).get("title", ""), "dir": info(u).get("dir", ""), "position": round(pos, 1),
               "impressions": imp, "clicks": clk, "ctr": round(r["ctr"] * 100, 1), "top_query": top_q.get(u, {}).get("query", "")}
        if 10.5 <= pos <= 20.5 and imp >= 3:  # 사이트가 작아서 기준을 낮게
            page2.append(row)
        exp = EXP_CTR.get(max(1, min(10, round(pos))), 0)
        if pos <= 10.5 and imp >= 10 and r["ctr"] < exp * 0.5:
            lowctr.append(row)
    allrows = sorted(({"url": r["keys"][0], "title": info(r["keys"][0]).get("title", ""), "position": round(r["position"], 1),
                       "impressions": r["impressions"], "clicks": r["clicks"], "top_query": top_q.get(r["keys"][0], {}).get("query", "")}
                      for r in pages), key=lambda x: -x["impressions"])
    # 5. 검색어 순위 변화 (서치 콘솔이 실제로 보여 준 순위)
    losers, new_q, winners = [], [], []
    for q, r in cur_q.items():
        o = prev_q.get(q)
        if not o:
            if r["impressions"] >= 3:
                new_q.append({"query": q, "position": round(r["position"], 1), "impressions": r["impressions"], "clicks": r["clicks"]})
            continue
        d = r["position"] - o["position"]
        row = {"query": q, "before": round(o["position"], 1), "after": round(r["position"], 1),
               "clicks_before": o["clicks"], "clicks_after": r["clicks"], "impressions": r["impressions"]}
        if d >= 2 and o["impressions"] >= 3:
            losers.append(row)
        elif d <= -2 and r["impressions"] >= 3:
            winners.append(row)
    lost = sorted(({"query": q, "position": round(o["position"], 1), "impressions": o["impressions"], "clicks": o["clicks"]}
                   for q, o in prev_q.items() if q not in cur_q and o["impressions"] >= 3), key=lambda x: -x["impressions"])
    losers.sort(key=lambda x: (-(x["clicks_before"] - x["clicks_after"]), -x["impressions"]))
    winners.sort(key=lambda x: -x["impressions"])
    new_q.sort(key=lambda x: -x["impressions"])
    # 6. 클릭이 30% 넘게 줄어든 글
    decay = []
    for r in pages:
        u = r["keys"][0]
        o = prev_p.get(u)
        if o and o["clicks"] >= 3 and r["clicks"] < o["clicks"] * 0.7:
            decay.append({"url": u, "title": info(u).get("title", ""), "dir": info(u).get("dir", ""),
                          "clicks_before": o["clicks"], "clicks_after": r["clicks"], "position": round(r["position"], 1)})
    # 7. 같은 검색어에 우리 글 여러 편 (서로 나눠 먹기)
    byq = {}
    for r in pq:
        page, q = r["keys"]
        if r["impressions"] >= 2:
            byq.setdefault(q, []).append({"url": page, "title": info(page).get("title", ""), "position": round(r["position"], 1),
                                          "impressions": r["impressions"], "clicks": r["clicks"]})
    cannibal = sorted(({"query": q, "impressions": sum(x["impressions"] for x in v), "pages": sorted(v, key=lambda x: x["position"])}
                       for q, v in byq.items() if len({x["url"].split("#")[0] for x in v}) >= 2), key=lambda x: -x["impressions"])
    page2.sort(key=lambda x: -x["impressions"])
    lowctr.sort(key=lambda x: -x["impressions"])
    tot = lambda rows, k: sum(x[k] for x in rows)  # noqa: E731
    week = {"clicks": tot(wk, "clicks"), "impressions": tot(wk, "impressions"),
            "prev_clicks": tot(prev, "clicks"), "prev_impressions": tot(prev, "impressions"),
            "from": str(wk_start), "to": str(wk_end)}
    # 제일 먼저 고칠 것 3개 (색인 상태 + 위 분석에서 우선순위대로)
    ix = json.loads((ROOT / "status/index.json").read_text(encoding="utf-8")) if (ROOT / "status/index.json").exists() else {}
    fix = []
    miss = (ix.get("sitemap_missing") or {}).get(sid)
    if miss:
        fix.append(f"사이트맵에 최근 글 {len(miss)}편이 빠져 있어요 → 구글이 새 글을 못 찾아요")
    notidx = [u for u, r in (ix.get("posts") or {}).items() if r.get("site") == sid and r.get("google", {}).get("checked") and not r["google"].get("ok")]
    if notidx:
        fix.append(f"구글 색인 안 된 글 {len(notidx)}편 → 관리화면 검색 색인에서 요청")
    if lowctr:
        x = lowctr[0]
        fix.append(f"'{x['title'] or x['url']}' 노출 {x['impressions']}회인데 클릭 {x['clicks']}회 → 제목을 '{x['top_query']}' 찾는 사람에 맞게")
    if page2:
        x = page2[0]
        fix.append(f"'{x['title'] or x['url']}' {x['position']}위 (검색어 '{x['top_query']}') → 본문 보강하면 1페이지 가능")
    if cannibal and cannibal[0]["impressions"] >= 5:
        x = cannibal[0]
        fix.append(f"검색어 '{x['query']}'에 우리 글 {len(x['pages'])}편이 같이 나와 클릭을 나눠요 → 한 편으로 합치거나 각도를 나누기")
    if decay:
        x = decay[0]
        fix.append(f"'{x['title'] or x['url']}' 클릭 {x['clicks_before']} → {x['clicks_after']} → 최신 내용으로 보강")
    if not pages:
        fix.append("최근 4주 구글 노출이 거의 없어요 → 색인부터")
    return {"top": allrows[:15], "queries": sorted(({"query": r["keys"][1], "url": r["keys"][0], "impressions": r["impressions"], "clicks": r["clicks"], "position": round(r["position"], 1)} for r in pq), key=lambda x: -x["impressions"])[:20],
            "page2": page2[:10], "low_ctr": lowctr[:10], "week": week, "fix": fix[:3],
            "losers": losers[:10], "winners": winners[:10], "new_queries": new_q[:10], "lost_queries": lost[:10],
            "decay": decay[:10], "cannibal": cannibal[:10],
            "all_queries": sorted(({"query": r["keys"][1], "url": r["keys"][0], "title": info(r["keys"][0]).get("title", ""),
                                    "impressions": r["impressions"], "position": round(r["position"], 1)} for r in pq),
                                  key=lambda x: -x["impressions"])[:150],
            "pages": len(pages), "clicks28": tot(pages, "clicks"), "impressions28": tot(pages, "impressions")}


def main():
    tok = google_token()
    if not tok:
        print("GSC_SA_JSON 없음"); return
    known = titles()
    data = {"updated": NOW.isoformat(timespec="minutes"), "sites": {}}
    for sid, prop in SITES.items():
        try:
            data["sites"][sid] = analyze(tok, sid, prop, known)
            s = data["sites"][sid]
            print(f"{sid}: 4주 노출 {s['impressions28']} 클릭 {s['clicks28']} / 2페이지 {len(s['page2'])} / 클릭 적음 {len(s['low_ctr'])} / 떨어짐 {len(s['losers'])} 새 검색어 {len(s['new_queries'])} / 나눠 먹기 {len(s['cannibal'])} / 클릭 감소 글 {len(s['decay'])}")
        except Exception as e:  # noqa: BLE001
            data["sites"][sid] = {"error": str(e)[:200]}
            print(sid, "실패", e)
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    data["sent"] = old.get("sent", "")
    if "--notify" in sys.argv and NOW.weekday() == 0 and NOW.hour >= 8 and data["sent"] != str(NOW.date()):
        lines = []
        for sid, s in data["sites"].items():
            w = s.get("week") or {}
            if not w:
                continue
            d = w["clicks"] - w["prev_clicks"]
            lines.append(f"{NAMES[sid]}: 클릭 {w['clicks']} ({'+' if d >= 0 else ''}{d}), 노출 {w['impressions']}")
            lines += [f"  - {x}" for x in s.get("fix", [])[:2]]
        topic = os.environ.get("NTFY_TOPIC")
        if topic and lines:
            requests.post("https://ntfy.sh/", timeout=20, json={"topic": topic, "title": "지난주 구글 검색 성적",
                          "message": "\n".join(lines)[:3800], "click": "https://woodenjoy-autopilot-studio.vercel.app/#/grow", "tags": ["chart_with_upwards_trend"]})
            data["sent"] = str(NOW.date())
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
