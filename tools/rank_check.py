"""발행한 글의 네이버 검색 순위 확인 (uplika 경유: 사장님 브라우저의 uplika 확장이 네이버 통합검색 공개 화면을 읽어요).

- 대상: 콘텐츠 스튜디오로 올린 글 중 발행 후 30일 안의 글. 발행 1·3·7·14·30일째에 한 번씩 (하루 최대 40개 검색어)
- 검색어: 글의 핵심 키워드(keywords.main)
- 네이버 블로그 글은 블로그 아이디로, 다른 사이트 글은 주소(도메인)로 결과 목록에서 찾아요
- 결과: status/ranks.json (스튜디오 '순위' 화면, 다음 글감 고르기에 참고)
- 구글 순위는 서치콘솔 연결(구글 클라우드)이 필요해서 아직 없어요
- (12/5 중단) 확장이 꺼져 있으면 네이버 검색 공식 API로 대신 재던 것 → 약관(검색 결과 표시 용도만) 때문에 끔. 예전 설명:: 블로그 글은 '블로그' 검색 순위,
  다른 사이트 글은 '웹문서' 검색 순위 (상위 100개 안). 통합검색 화면 순위와는 달라서 method 로 구분해요
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

import requests

ROOT = Path(__file__).resolve().parent.parent
KST = timezone(timedelta(hours=9))
NOW = datetime.now(KST)
CHECK_DAYS = (1, 3, 7, 14, 30)
MAX_KEYWORDS = 40
OUT = ROOT / "status/ranks.json"


def check(args):
    """uplika REST: 네이버 통합검색 확인 (사장님 계정 전체 범위 키 필요 → UPLIKA_RESEARCH_KEY)"""
    import time
    key = os.environ.get("UPLIKA_RESEARCH_KEY") or os.environ.get("UPLIKA_API_KEY")
    h = {"authorization": f"Bearer {key}", "content-type": "application/json"}
    for _ in range(12):  # 다른 확인이 돌고 있으면(429 naver_search_busy) 기다렸다 다시
        r = requests.post("https://api.uplika.com/v1/naver/visibility/checks", json=args, headers=h, timeout=120)
        if r.status_code != 429:
            break
        try:
            wait = int(r.json()["error"].get("retryAfterSeconds") or 40)
        except Exception:  # noqa: BLE001
            wait = 40
        print(f"  다른 확인이 진행 중이라 {wait}초 뒤 다시")
        time.sleep(min(wait, 90))
    if r.status_code >= 400:
        raise RuntimeError(f"uplika {r.status_code}: {r.text[:300]}")
    res = r.json()
    res = res.get("data", res) if isinstance(res, dict) else res
    for _ in range(12):  # 확장이 아직 읽는 중이면 잠시 뒤 결과 다시 받기
        if not (res.get("partial") and res.get("pending") and res.get("runId")):
            break
        time.sleep(30)
        g = requests.get(f"https://api.uplika.com/v1/naver/visibility/runs/{res['runId']}", headers=h, timeout=60)
        if g.status_code >= 400:
            break
        res = g.json().get("data", g.json())
    return res


def api_rank(t):
    """네이버 검색 공식 API로 순위 (개발자센터 NAVER_CLIENT_ID/SECRET). 못 읽으면 None, 100위 밖이면 0"""
    cid, sec = os.environ.get("NAVER_CLIENT_ID"), os.environ.get("NAVER_CLIENT_SECRET")
    hid, hkey = os.environ.get("NAVER_HUB_ID"), os.environ.get("NAVER_HUB_KEY")
    naver = "blog.naver.com" in t["url"]
    kind = "blog" if naver else "webkr"
    params = {"query": t["keyword"], "display": 100, "sort": "sim"}
    if cid and sec:
        r = requests.get(f"https://openapi.naver.com/v1/search/{kind}.json", params=params,
                         headers={"X-Naver-Client-Id": cid, "X-Naver-Client-Secret": sec}, timeout=20)
    elif hid and hkey:  # NAVER API HUB (같은 검색 API)
        r = requests.get(f"https://naverapihub.apigw.ntruss.com/search/v1/{kind}", params=params,
                         headers={"X-NCP-APIGW-API-KEY-ID": hid, "X-NCP-APIGW-API-KEY": hkey}, timeout=20)
    else:
        return None
    if not r.ok:
        print(f"  API {kind} {r.status_code}")
        return None
    host = urlparse(t["url"]).netloc.replace("www.", "")
    log_no = t["url"].rstrip("/").split("/")[-1]
    for i, it in enumerate(r.json().get("items", []), 1):
        link = it.get("link", "")
        if (naver and log_no in link) or (not naver and (link.rstrip("/") == t["url"].rstrip("/") or (host in link and urlparse(t["url"]).path.strip("/") in link))):
            return i
    return 0


def by_api(data, todo):
    n = 0
    for t in todo:
        try:
            rank = api_rank(t)
        except Exception as e:  # noqa: BLE001
            print("  API 실패:", e); rank = None
        if rank is None:
            continue
        rec = data["posts"].setdefault(t["url"], {"title": t["title"], "keyword": t["keyword"], "site": t["site"], "checks": []})
        rec["checks"].append({"day": t["day"], "at": NOW.isoformat(timespec="minutes"), "rank": rank or None,
                              "area": "블로그 검색" if "blog.naver.com" in t["url"] else "웹문서 검색", "method": "api", "read": True})
        print(f"  [API] {t['site']} {t['keyword']}: {rank or '100위 밖'} ({t['day']}일째)")
        n += 1
    return n


def targets(data):
    out = []
    for f in sorted((ROOT / "content").glob("*/*/post.json")):
        p = json.loads(f.read_text(encoding="utf-8"))
        pub = p.get("published") or {}
        url, at = pub.get("blog_url"), pub.get("blog_at")
        kw = ((p.get("keywords") or {}).get("main") or "").strip()
        if not (url and at and kw):
            continue
        age = (NOW - datetime.fromisoformat(at)).days
        if age > 31:
            continue
        rec = data["posts"].get(url) or {}
        last = max([c["day"] for c in rec.get("checks", [])] or [0])  # 늦게 확인한 날 이전 차수는 건너뜀
        due = [d for d in CHECK_DAYS if last < d <= max(age, 0)]
        if age >= 1 and due:
            out.append({"url": url, "keyword": kw, "title": p.get("title", ""), "site": p.get("site") or f.parts[-3], "age": age, "day": due[-1]})
    # 사이트마다 고르게 (이름순으로 자르면 우드엔조이가 늘 빠졌어요): 사이트별로 번갈아 담기
    by = {}
    for t in out:
        by.setdefault(t["site"], []).append(t)
    mixed = []
    while any(by.values()):
        for k in sorted(by, key=lambda k: k != "woodenjoy"):  # 수익이 나는 우드엔조이 먼저
            if by[k]:
                mixed.append(by[k].pop(0))
    return mixed[:MAX_KEYWORDS]


def fill_urls():
    """12/31: 올릴 때 주소를 못 받은 네이버 글(32편 중 9편)이 순위 확인과 내부 링크에서 계속 빠졌어요 → 매번 다시 받아 채워요"""
    import re
    key = os.environ.get("UPLIKA_API_KEY")
    if not key:
        return
    for f in sorted((ROOT / "content").glob("*/*/post.json")):
        p = json.loads(f.read_text(encoding="utf-8"))
        pub = p.get("published") or {}
        if not str(pub.get("blog") or "").startswith("post_") or pub.get("blog_url"):
            continue
        try:
            r = requests.get(f"https://api.uplika.com/v1/posts/{pub['blog']}", headers={"authorization": f"Bearer {key}"}, timeout=30).json()
            r = r.get("data", r)
            url = r.get("permalink") or ((r.get("targets") or [{}])[0]).get("permalink") or ""
        except Exception as e:  # noqa: BLE001
            print("  주소 다시 받기 실패:", str(e)[:100])
            continue
        if re.search(r"blog\.naver\.com/[^/]+/\d+", url):
            pub["blog_url"] = url
            f.write_text(json.dumps(p, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print("  빠진 주소 채움:", p.get("title", "")[:30], url)


def main():
    fill_urls()
    data = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"posts": {}}
    todo = targets(data)
    print(f"확인할 글 {len(todo)}개")
    if not todo:
        return
    data.pop("last_error", None)
    offline = not (os.environ.get("UPLIKA_RESEARCH_KEY") or os.environ.get("UPLIKA_API_KEY"))
    done = set()
    for i in range(0 if not offline else len(todo), len(todo), 10):
        batch = todo[i:i + 10]
        naver = [t for t in batch if "blog.naver.com" in t["url"]]
        blog = urlparse(naver[0]["url"]).path.strip("/").split("/")[0] if naver else None
        args = {"keywords": sorted({t["keyword"] for t in batch})}
        if blog:
            args["blog"] = blog
        try:
            res = check(args)
        except Exception as e:  # noqa: BLE001
            msg = str(e)
            if "bridge_offline" in msg:
                msg = "uplika 확장이 켜진 브라우저가 없어서 다음 시간에 다시 시도"
            print("순위 확인 실패:", msg)
            data["last_error"] = msg[:300]
            offline = True
            break
        if res.get("partial") and res.get("pending"):
            print("확장이 아직 읽는 중인 검색어:", res["pending"])
        by_kw = {r["keyword"]: r for r in res.get("results") or []}
        missing = [t["keyword"] for t in batch if t["keyword"] not in by_kw or by_kw[t["keyword"]].get("error")]
        if missing:
            print("  결과 없음:", missing, {k: by_kw[k].get("error") for k in missing if k in by_kw})
        for t in batch:
            r = by_kw.get(t["keyword"])
            if not r or r.get("error"):
                continue
            host = urlparse(t["url"]).netloc.replace("www.", "")
            rank, area = None, None
            for o in r.get("organic") or []:
                ou = o.get("url", "")
                if ou.rstrip("/") == t["url"].rstrip("/") or ("blog.naver.com" not in t["url"] and host in ou) or \
                        ("blog.naver.com" in t["url"] and o.get("logNo") and o["logNo"] in t["url"]):
                    rank, area = o.get("order"), o.get("area")
                    break
            v = r.get("verdict") or {}
            rec = data["posts"].setdefault(t["url"], {"title": t["title"], "keyword": t["keyword"], "site": t["site"], "checks": []})
            rec["checks"].append({"day": t["day"], "at": r.get("checkedAt"), "rank": rank, "area": area,
                                  "read": r.get("organicRead", True), "briefing": bool(r.get("briefing")), "cited": bool(v.get("cited"))})
            print(f"  {t['site']} {t['keyword']}: {rank or '10위 밖'} ({t['day']}일째)")
            done.add(t["url"])
    rest = [t for t in todo if t["url"] not in done]
    if rest:  # 12/5: 네이버 검색 API 대신 확인은 약관 때문에 끔. 확장이 켜졌을 때 다음 차례(하루 4번)에 다시 확인해요
        print(f"이번에 못 본 글 {len(rest)}개 → 다음 차례에 다시")
    # 네이버 검색 API 로 얻은 순위는 API HUB 특약상 오래 보관하지 않아요 (서버 이력 조회 목적 최대 21일) → 21일 지난 api 기록은 지움
    cutoff = (NOW - timedelta(days=21)).isoformat()
    for rec in data["posts"].values():
        rec["checks"] = [c for c in rec.get("checks", []) if c.get("method") != "api" or (c.get("at") or "") >= cutoff]
    data["updated"] = NOW.isoformat(timespec="minutes")
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
