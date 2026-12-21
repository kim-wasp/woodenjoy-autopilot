"""발행한 글이 구글, 네이버 검색에 들어갔는지(색인) 자동 확인 (2026-12-03 사장님 요청)

- 대상: 발행 2~90일 된 글 (블로그 주소가 있는 글). 이미 들어간 글은 다시 안 봐요
- 구글: 서치 콘솔 URL 검사 API (조회만. 일반 글은 구글이 자동 신청을 허용하지 않아요)
  GitHub 비밀키 GSC_SA_JSON (서비스 계정 JSON). 그 계정을 서치 콘솔 각 속성에 사용자로 추가해야 해요.
  없으면 구글 확인은 건너뛰어요. 우드엔조이(네이버 블로그)는 구글 확인 대상이 아니에요
- 네이버: uplika 확장으로 네이버 통합검색에 글 제목을 넣어 그 주소가 나오는지 봐요 (12/5부터, 검색 API는 약관 때문에 안 써요)
  나오지 않으면 IndexNow로 한 번 더 알려요 (자동 재신청, 사이트 설정 indexnow_key 있는 사이트)
- 결과: status/index.json. 발행 4일이 지나도 안 들어간 글은 관리화면 '내가 할 일'과 '네이버 키우기 → 검색 색인'에 떠요
사용: python3 tools/index_check.py
"""
import base64
import sys
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

import requests

ROOT = Path(__file__).resolve().parent.parent
KST = timezone(timedelta(hours=9))
NOW = datetime.now(KST)
OUT = ROOT / "status/index.json"
RECHECK_DAYS = 2      # 안 들어간 글은 이틀마다 다시 확인
LATE_DAYS = 4         # 이 날수가 지나도 안 들어가면 사장님께 알림
MAX_GOOGLE = 60       # 한 번에 구글 조회 최대 (하루 한도 2,000건보다 훨씬 적게)

GSTATE = {  # 서치 콘솔 coverageState → 쉬운 말
    "Submitted and indexed": "색인됨",
    "Indexed, not submitted in sitemap": "색인됨 (사이트맵 밖)",
    "URL is unknown to Google": "구글이 아직 모름",
    "Discovered - currently not indexed": "발견했지만 아직 안 넣음",
    "Crawled - currently not indexed": "읽었지만 안 넣음",
    "Page with redirect": "다른 주소로 넘어감",
    "Duplicate without user-selected canonical": "중복으로 봄",
    "Duplicate, Google chose different canonical than user": "중복으로 봄 (다른 주소를 대표로)",
    "Excluded by 'noindex' tag": "noindex 로 막힘",
    "Blocked by robots.txt": "robots.txt 로 막힘",
    "Not found (404)": "페이지 없음 (404)",
}


def j(p, d):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return d


def days_since(at):
    try:
        return (NOW - datetime.fromisoformat(at)).total_seconds() / 86400
    except Exception:  # noqa: BLE001
        return 999


# ---------- 구글 ----------
def google_token():
    raw = os.environ.get("GSC_SA_JSON", "").strip()
    if not raw:
        return None
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    sa = json.loads(raw)
    b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()  # noqa: E731
    now = int(time.time())
    head = b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    claim = b64(json.dumps({"iss": sa["client_email"], "scope": "https://www.googleapis.com/auth/webmasters.readonly",
                            "aud": "https://oauth2.googleapis.com/token", "iat": now, "exp": now + 3600}).encode())
    key = serialization.load_pem_private_key(sa["private_key"].encode(), password=None)
    sig = b64(key.sign(f"{head}.{claim}".encode(), padding.PKCS1v15(), hashes.SHA256()))
    r = requests.post("https://oauth2.googleapis.com/token", timeout=30,
                      data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": f"{head}.{claim}.{sig}"})
    r.raise_for_status()
    return r.json()["access_token"]


def google_inspect(tok, url, props):
    host = urlparse(url).netloc
    bare = host.replace("www.", "")
    tries = [props[host]] if props.get(host) else [f"sc-domain:{bare}", f"https://{host}/", f"https://{bare}/", f"http://{host}/"]
    last = None
    for prop in tries:
        r = requests.post("https://searchconsole.googleapis.com/v1/urlInspection/index:inspect", timeout=60,
                          headers={"Authorization": f"Bearer {tok}"}, json={"inspectionUrl": url, "siteUrl": prop, "languageCode": "ko"})
        if r.status_code == 200:
            props[host] = prop
            ix = r.json().get("inspectionResult", {}).get("indexStatusResult", {})
            cov = ix.get("coverageState", "")
            return {"ok": ix.get("verdict") == "PASS", "state": GSTATE.get(cov, cov or ix.get("verdict", "")),
                    "raw": cov, "last_crawl": ix.get("lastCrawlTime", "")}
        last = f"{r.status_code} {r.text[:160]}"
        if r.status_code not in (403, 404, 400):
            break
    raise RuntimeError(last or "조회 실패")


# ---------- 네이버 ----------
def naver_query(title):
    q = re.sub(r"[^\w\s가-힣,.?!%~-]", " ", title)
    return re.sub(r"\s+", " ", q).strip()[:40]


def naver_found_batch(items):
    """네이버 통합검색 화면에서 글 제목으로 검색해 우리 주소가 나오는지 (uplika 확장이 사장님 브라우저로 읽어요).
    12/5: 네이버 검색 API는 약관(검색 결과 표시 용도만)에 걸릴 수 있어 쓰지 않아요.
    items: [(url, title)] → {url: True/False}, 확장이 꺼져 있으면 빈 값"""
    sys.path.insert(0, str(ROOT / "tools"))
    from rank_check import check
    out = {}
    for k in range(0, len(items), 10):
        batch = items[k:k + 10]
        qs = {naver_query(t): u for u, t in batch}
        args = {"keywords": list(qs)}
        blogs = [urlparse(u).path.strip("/").split("/")[0] for u, _ in batch if "blog.naver.com" in u]
        if blogs:
            args["blog"] = blogs[0]
        try:
            res = check(args)
        except Exception as e:  # noqa: BLE001
            print("  네이버 확인 못 함 (uplika):", str(e)[:120])
            break
        for r in res.get("results") or []:
            u = qs.get(r.get("keyword"))
            if not u or r.get("error"):
                continue
            host, path, log_no = urlparse(u).netloc.replace("www.", ""), urlparse(u).path.strip("/"), u.rstrip("/").split("/")[-1]
            hit = False
            for o in (r.get("organic") or []):
                ou = o.get("url", "")
                if ("blog.naver.com" in u and (o.get("logNo") == log_no or log_no in ou)) or \
                        ("blog.naver.com" not in u and host in ou and (path in ou or ou.rstrip("/") == u.rstrip("/"))):
                    hit = True
                    break
            out[u] = hit
    return out


def indexnow(site, url):
    key = site.get("indexnow_key")
    if not key:
        return None
    host = urlparse(url).netloc
    r = requests.post("https://api.indexnow.org/indexnow", timeout=30,
                      json={"host": host, "key": key, "keyLocation": f"https://{host}/{key}.txt", "urlList": [url]})
    return r.status_code


def sitemap_urls(home):
    """사이트맵(색인 사이트맵이면 하위까지)의 주소 모음. 못 읽으면 None"""
    seen, out, todo = set(), set(), [home.rstrip("/") + "/sitemap_index.xml", home.rstrip("/") + "/sitemap.xml"]
    while todo:
        u = todo.pop(0)
        if u in seen or len(seen) > 30:
            continue
        seen.add(u)
        try:
            r = requests.get(u, timeout=30)
        except Exception:  # noqa: BLE001
            continue
        if not r.ok or "<" not in r.text[:200]:
            continue
        locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", r.text)
        if "<sitemapindex" in r.text:
            todo += locs
        else:
            out.update(x.rstrip("/") for x in locs)
        if out and u.endswith("sitemap_index.xml"):
            break
    return out or None


# 12/7 사장님 확정: 사이트별 애드센스 게시자 ID (바뀔 일 없음). 다른 번호가 섞이면 할 일·알림
ADS_PUB = {"forsmartlife.com": "pub-5200246837055912", "sisibibinote.kr": "pub-5492603034209543", "myinfobay.com": "pub-5492603034209543"}
ADS_IGNORE = {"pub-1226089826247541"}  # 워드프레스 Site Kit 플랫폼 번호 (정상)


_EXCL = {}


def excluded(url):
    """12/21: 일부러 검색에서 뺀 글(시시비비 지나간 뉴스 noindex 15편, 대표 글로 canonical 3편)은
    사이트맵 누락·색인 요청 목록에서 빼요. 페이지의 robots noindex / 다른 주소 canonical 로 판단"""
    if url in _EXCL:
        return _EXCL[url]
    why = ""
    try:
        h = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0"}).text[:60000]
        if re.search(r'<meta[^>]+name="robots"[^>]+noindex', h, re.I):
            why = "noindex"
        m = re.search(r'<link[^>]+rel="canonical"[^>]+href="([^"]+)"', h, re.I)
        if m and m.group(1).rstrip("/") != url.rstrip("/"):
            why = why or "canonical"
    except Exception:  # noqa: BLE001
        pass
    _EXCL[url] = why
    return why


def ads_check():
    bad = {}
    for host, want in ADS_PUB.items():
        found = set()
        for path in ("/ads.txt", "/"):
            try:
                r = requests.get(f"https://{host}{path}", timeout=30, headers={"User-Agent": "Mozilla/5.0"})
                found |= set(re.findall(r"pub-\d{16}", r.text))
            except Exception:  # noqa: BLE001
                pass
        wrong = sorted(found - {want} - ADS_IGNORE)
        if wrong or (found and want not in found):
            bad[host] = {"want": want, "found": sorted(found)}
            print(f"  애드센스 번호 이상 {host}: {sorted(found)} (맞는 번호 {want})")
    return bad


def main():
    data = j(OUT, {"posts": {}, "props": {}})
    data["ads_mismatch"] = ads_check()
    data.setdefault("props", {})
    try:
        tok = google_token()
    except Exception as e:  # noqa: BLE001
        print("구글 로그인 실패:", e); tok = None
        data["google_error"] = str(e)[:200]
    if tok:
        data.pop("google_error", None)
    sites = {}
    ng = 0
    naver_todo = []
    for f in sorted((ROOT / "content").glob("*/*/post.json")):
        p = j(f, {})
        pub = p.get("published") or {}
        url, at = pub.get("blog_url"), pub.get("blog_at")
        if not (url and at and url.startswith("http")):
            continue
        url = url.replace("https://commonsense-one.vercel.app/", "https://myinfobay.com/")  # 예전 주소 (11/21 도메인 연결 전)
        age = days_since(at)
        if age < 2 or age > 90:
            continue
        sid = p.get("site") or f.parts[-3]
        site = sites.setdefault(sid, j(ROOT / f"sites/{sid}/site.json", {}))
        rec = data["posts"].setdefault(url, {"site": sid, "title": p.get("title", ""), "at": at})
        rec["age"] = int(age)
        own = "blog.naver.com" not in url
        # 구글
        g = rec.get("google") or {}
        if own and tok and not g.get("ok") and days_since(g.get("checked", "2000-01-01T00:00+09:00")) >= RECHECK_DAYS and ng < MAX_GOOGLE:
            try:
                res = google_inspect(tok, url, data["props"])
                rec["google"] = {**res, "checked": NOW.isoformat(timespec="minutes")}
                ng += 1
                print(f"  구글 {sid} {res['state']}: {url}")
            except Exception as e:  # noqa: BLE001
                rec["google"] = {**g, "error": str(e)[:160], "checked": NOW.isoformat(timespec="minutes")}
                print(f"  구글 조회 실패 {url}: {e}")
        # 네이버: 아래에서 한꺼번에 (uplika)
        n = rec.get("naver") or {}
        if not n.get("ok") and days_since(n.get("checked", "2000-01-01T00:00+09:00")) >= RECHECK_DAYS:
            naver_todo.append((url, rec["title"]))
    found_map = naver_found_batch(naver_todo[:30])
    for url, found in found_map.items():
        rec = data["posts"][url]
        sid, age, own = rec["site"], rec.get("age", 0), "blog.naver.com" not in url
        site = sites.get(sid, {})
        n = {**(rec.get("naver") or {}), "ok": found, "checked": NOW.isoformat(timespec="minutes"), "how": "uplika"}
        if not found and own and not n.get("repinged") and age >= LATE_DAYS:
            try:
                code = indexnow(site, url)
                if code:
                    n["repinged"] = NOW.isoformat(timespec="minutes")
                    print(f"  IndexNow 다시 알림 {code}: {url}")
            except Exception as e:  # noqa: BLE001
                print("  IndexNow 실패:", e)
        rec["naver"] = n
        print(f"  네이버 {sid} {'나옴' if found else '안 나옴'}: {url}")
    # 사장님이 할 일: 늦은 글 (구글은 직접 요청, 네이버 사이트 글은 서치어드바이저 수집 요청)
    late = []
    for url, r in data["posts"].items():
        if r.get("age", 0) < LATE_DAYS or r.get("age", 0) > 90:
            continue
        if "blog.naver.com" not in url and (r.get("excluded") or excluded(url)):
            r["excluded"] = r.get("excluded") or excluded(url)
            continue
        g, n = r.get("google") or {}, r.get("naver") or {}
        own = "blog.naver.com" not in url
        if own and g.get("checked") and not g.get("ok") and not r.get("g_requested"):
            late.append({"url": url, "engine": "google", "site": r["site"], "title": r["title"], "state": g.get("state", "")})
        if own and n.get("checked") and not n.get("ok") and not r.get("n_requested") and (days_since(n.get("repinged", "2999-01-01T00:00+09:00")) >= RECHECK_DAYS or not sites.get(r["site"], {}).get("indexnow_key")):
            late.append({"url": url, "engine": "naver", "site": r["site"], "title": r["title"], "state": "네이버 검색에 안 나옴"})
    # 한 번에 너무 많으면 못 해요: 최근 글부터 엔진별 10편만 (나머지는 다음에)
    late.sort(key=lambda x: data["posts"][x["url"]].get("age", 0))
    late = [x for x in late if x["engine"] == "google"][:10] + [x for x in late if x["engine"] == "naver"][:10]
    data["late"] = late
    # 사이트맵에 빠진 글 (12/3 forsmartlife Rank Math 사이트맵이 11/23 글부터 멈춰 있었음)
    miss = {}
    for sid, site in sites.items():
        home = (site.get("blog") or {}).get("url") or site.get("url") or ""
        if not home.startswith("http") or "blog.naver.com" in home:
            continue
        sm = sitemap_urls(home)
        if sm is None:
            continue
        m = [u for u, r in data["posts"].items() if r["site"] == sid and r.get("age", 0) >= 1 and u.rstrip("/") not in sm and not excluded(u)]
        if m:
            miss[sid] = m
            print(f"  사이트맵에 빠진 글 {sid}: {len(m)}편")
    data["sitemap_missing"] = miss
    data["blog_missing"] = [{"url": u, "title": r["title"], "age": r.get("age")} for u, r in data["posts"].items()
                            if "blog.naver.com" in u and (r.get("naver") or {}).get("checked") and not r["naver"].get("ok") and r.get("age", 0) >= LATE_DAYS]
    data["updated"] = NOW.isoformat(timespec="minutes")
    data["google_on"] = bool(tok)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"확인 끝. 사장님 요청 필요 {len(late)}건, 네이버 블로그 검색 누락 {len(data['blog_missing'])}건")


if __name__ == "__main__":
    main()
