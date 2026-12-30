"""매주 성적표 → 이긴 패턴을 글쓰기 규칙에 자동 반영 (2026-12-12 사장님: 계속 개선하고 발전).

- 스레드: 계정마다 최근 14일 글의 조회수, 남이 단 답글 수(우리 계정 답글 제외), 리포스트, 첫 줄, 종류(블로그 연결/수다 종류)
- 구글: status/gsc_report.json 의 페이지별 노출·클릭·순위 + 제목
- 값싼 모델(Haiku)이 '이긴 첫 줄·제목'과 '진 첫 줄·제목'의 차이를 사이트별로 3~5줄 규칙으로 뽑아요 (숫자로 확인된 것만)
- 결과: status/winning_patterns.json → generate.threads_hook_block / build_prompt 가 다음 글부터 읽어요
- 월요일 한 번 (threads-reply 워크플로가 부름, 이번 주에 했으면 건너뜀). 휴대폰 알림으로 요약 1줄

사용: python3 tools/weekly_learn.py [--force]
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
from common import load_json, load_site, log, now_kst, save_json, secret, site_ids  # noqa: E402
import llm  # noqa: E402

TH = "https://graph.threads.net/v1.0"
OUT = ROOT / "status" / "winning_patterns.json"


def threads_stats(site):
    try:
        tok = secret(site["threads"]["token_secret"])
    except Exception:  # noqa: BLE001
        return []
    me = requests.get(f"{TH}/me", params={"fields": "id,username", "access_token": tok}, timeout=30).json()
    mine = me.get("username")
    since = datetime.now(timezone.utc) - timedelta(days=14)
    posts = requests.get(f"{TH}/me/threads", params={"fields": "id,text,timestamp,is_reply", "limit": 60, "access_token": tok}, timeout=30).json().get("data", [])
    kinds = {}
    for h in ((load_json(ROOT / "status/threads_extra.json", {}) or {}).get(site["id"]) or {}).get("history", []):
        for i in h.get("ids", [])[:1]:
            kinds[i] = "수다:" + h.get("kind", "")
    for f in (ROOT / "content" / site["id"]).glob("*/post.json"):
        p = load_json(f, {}) or {}
        ids = (p.get("published") or {}).get("threads") or []
        if ids:
            ex = (p.get("experiment") or {}).get("threads")
            kinds[ids[0]] = "블로그 연결:" + ((p.get("threads") or {}).get("style") or "") + (f" [실험:{ex}]" if ex else "")
    out = []
    for p in posts:
        if p.get("is_reply") or not p.get("text"):
            continue
        ts = datetime.fromisoformat(p["timestamp"].replace("+0000", "+00:00"))
        if ts < since or ts > datetime.now(timezone.utc) - timedelta(hours=20):
            continue  # 막 올린 글은 아직 성적이 안 나와서 빼요
        m = requests.get(f"{TH}/{p['id']}/insights", params={"metric": "views,likes,replies,reposts", "access_token": tok}, timeout=30).json().get("data", [])
        v = {x["name"]: x["values"][0]["value"] for x in m}
        rs = requests.get(f"{TH}/{p['id']}/replies", params={"fields": "username", "access_token": tok}, timeout=30).json().get("data", [])
        others = sum(1 for r in rs if r.get("username") and r.get("username") != mine)
        out.append({"first": p["text"].split("\n")[0][:60], "kind": kinds.get(p["id"], "직접 쓴 글"), "views": v.get("views", 0),
                    "replies_others": others, "likes": v.get("likes", 0), "reposts": v.get("reposts", 0), "at": p["timestamp"][:10]})
    return out


def gsc_stats(site_id):
    g = ((load_json(ROOT / "status/gsc_report.json", {}) or {}).get("sites") or {}).get(site_id) or {}
    titles = {}
    for f in (ROOT / "content" / site_id).glob("*/post.json"):
        p = load_json(f, {}) or {}
        u = ((p.get("published") or {}).get("blog_url") or "").rstrip("/")
        if u:
            ex = (p.get("experiment") or {}).get("title")
            titles[u] = p.get("title", "") + (f" [실험:{ex}]" if ex else "")
    rows = []
    for r in g.get("top") or []:
        if r.get("impressions", 0) >= 5:
            t = r.get("title") or titles.get(r["url"].rstrip("/")) or ""
            if not t:
                continue  # 제목을 모르는 글은 빼요 (주소를 제목으로 착각해 틀린 규칙이 나왔어요)
            rows.append({"title": t, "impressions": r.get("impressions"),
                         "clicks": r.get("clicks"), "position": r.get("position"), "query": r.get("top_query", "")})
    return rows[:30]


def followers(site):
    """12/14 사장님: 스레드 성적은 조회보다 팔로워 증가, 답글로 봐요. 주마다 팔로워 수를 쌓아요"""
    try:
        tok = secret(site["threads"]["token_secret"])
        r = requests.get(f"{TH}/me/threads_insights", params={"metric": "followers_count", "access_token": tok}, timeout=30).json()
        n = r["data"][0]["total_value"]["value"]
    except Exception:  # noqa: BLE001
        return None
    hist = load_json(ROOT / "status/followers_history.json", {}) or {}
    h = hist.setdefault(site["id"], {})
    prev = h[sorted(h)[-1]] if h else None
    h[datetime.now(timezone.utc).strftime("%Y-%m-%d")] = n
    save_json(ROOT / "status/followers_history.json", hist)
    return {"now": n, "week_gain": (n - prev) if prev is not None else None}


def learn(site, th, gs, fol=None):
    if len(th) < 4 and len(gs) < 4:
        return None
    prompt = f"""[사이트] {site.get('name')}
[스레드 팔로워] {json.dumps(fol, ensure_ascii=False)}
[스레드 최근 14일 (조회수, 남이 단 답글, 첫 줄, 종류)]
{json.dumps(th, ensure_ascii=False)}
[구글 검색 최근 4주 (제목, 노출, 클릭, 순위)]
{json.dumps(gs, ensure_ascii=False)}

할 일: [실험:…] 표시가 붙은 글은 평소와 다른 방식을 시험한 글이에요. 실험이 이겼으면 그 방식을 규칙에 넣고, 졌으면 '해 봤는데 약했다'로 적어요.
숫자로 확인되는 차이만 보고, 잘 된 쪽과 안 된 쪽의 첫 줄·제목 패턴 차이를 뽑아요.
- (12/14 사장님) 스레드 목표는 클릭이 아니라 팔로워와 신뢰예요. 남이 단 답글이 많은 글(대화가 생긴 글)을 가장 높게, 그다음 조회수로 봐요. 블로그 연결 글의 조회는 참고만.
- 스레드는 조회수와 남이 단 답글을 같이 봐요. 표본이 적으면 '아직 표본 적음'이라고 적고 규칙은 약하게.
- rules 는 다음 글에 바로 적용할 수 있는 지시 3~5개(한 줄씩, 구체적으로, 예시 포함). 숫자 근거를 괄호로.
- 이긴 예와 진 예를 2~3개씩 원문 그대로.
출력 JSON: {{"summary": "한 줄 요약", "threads_rules": ["..."], "title_rules": ["..."], "wins": ["첫 줄이나 제목 (조회 N)"], "loses": ["..."], "sample": "표본 설명"}}"""
    return llm.ask_json("너는 한국 SNS·블로그 성과 분석가야. 데이터에 없는 말은 하지 마. JSON만 출력해.", prompt,
                        model="claude-haiku-5-5", web_search=False, max_tokens=2500, mock_name="weekly_learn")


def main(force=False):
    st = load_json(OUT, {}) or {}
    now = now_kst()
    week = now.strftime("%G-W%V")
    if not force and (now.weekday() != 0 or now.hour < 9 or st.get("week") == week):
        return
    lines = []
    for sid in site_ids():
        site = load_site(sid)
        if not site.get("enabled"):
            continue
        try:
            th = threads_stats(site) if (site.get("threads") or {}).get("enabled") else []
        except Exception as e:  # noqa: BLE001
            log(f"[{sid}] 스레드 성적 못 읽음: {str(e)[:100]}")
            th = []
        if site.get("quality"):  # 12/30: 스하리 품앗이 글은 글이 좋아서 숫자가 나온 게 아니라서 배울 거리에서 빼요
            import quality
            th = [x for x in th if not quality.SHARI.search(x["first"])]
        gs = gsc_stats(sid)
        fol = followers(site) if (site.get("threads") or {}).get("enabled") else None
        res = learn(site, th, gs, fol)
        if not res:
            (st.get("sites") or {}).pop(sid, None)  # 표본이 없으면 지난 규칙도 지워요 (낡은 규칙 방지)
            continue
        st.setdefault("sites", {})[sid] = {**res, "followers": fol, "threads_n": len(th), "gsc_n": len(gs), "updated": now.isoformat(timespec="minutes"),
                                           "top": sorted(th, key=lambda x: -x["views"])[:3]}
        g = (fol or {}).get("week_gain")
        lines.append(f"{site.get('name')}: " + (f"팔로워 {fol['now']}명({'+' if (g or 0) >= 0 else ''}{g}) / " if fol and g is not None else (f"팔로워 {fol['now']}명 / " if fol else "")) + res.get("summary", ""))
        log(f"[{sid}] {res.get('summary')}")
    st["week"] = week
    st["updated"] = now.isoformat(timespec="minutes")
    save_json(OUT, st)
    if lines:
        try:
            sys.path.insert(0, str(ROOT / "tools"))
            from todo import ntfy, STUDIO
            ntfy("이번 주 성적표: 다음 글에 반영했어요", "\n".join(lines), click=STUDIO + "/#/grow")
        except Exception:  # noqa: BLE001
            pass


if __name__ == "__main__":
    main(force="--force" in sys.argv)
