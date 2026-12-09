"""참고 자료·본문 링크 검증: 실제로 열리는 주소만 남겨요.
- 연결 실패, 404/410, 서비스가 끝난 주소(예: 다음 블로그)는 빼요
- 403·429처럼 '로봇 접근만 막는' 응답은 사람은 열 수 있어서 남겨요
"""
import re

import requests

DEAD_HOSTS = ("blog.daum.net", "cafe.daum.net/_c21_", "plus.google.com", "blog.me/")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
      "Accept-Language": "ko-KR,ko;q=0.9"}
_cache = {}


def alive(url):
    if url in _cache:
        return _cache[url]
    ok = True
    if any(h in url for h in DEAD_HOSTS):
        ok = False
    else:
        try:
            r = requests.get(url, headers=UA, timeout=12, allow_redirects=True, stream=True)
            ok = r.status_code < 400 or r.status_code in (401, 403, 405, 429, 999)
            r.close()
        except requests.RequestException:
            ok = False
    _cache[url] = ok
    return ok


LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
LINK_URL = re.compile(r"\]\((https?://[^)\s]+)\)")


def verify_article(md, keep_hosts=("link.coupang.com", "blog.naver.com/cafe_peanut", "commonsense-one.vercel.app", "myinfobay.com")):
    """반환: (고친 글, 뺀 주소 목록). 참고 자료 줄은 통째로 빼고, 본문 링크는 글자만 남겨요."""
    removed = []
    out = []
    in_refs = False
    for line in md.split("\n"):
        if line.startswith("## "):
            in_refs = bool(re.match(r"## (참고|출처)", line))
        links = LINK.findall(line)
        bad = [(t, u) for t, u in links if not any(k in u for k in keep_hosts) and not alive(u)]
        if bad:
            removed += [u for _, u in bad]
            if in_refs and line.lstrip().startswith(("-", "*", "1", "2", "3", "4", "5", "6", "7", "8", "9")):
                continue
            for t, u in bad:
                line = line.replace(f"[{t}]({u})", t)
        out.append(line)
    return "\n".join(out), removed


# ── 숫자 출처 대조 (12/9, claude-blog 의 factcheck 아이디어) ──────────────────
# 글에 쓴 통계 숫자(%·배·명·건·억/조 원·징역 N년 등)가 출처 페이지에 실제로 있는지 봐요.
# 출처를 하나도 못 열면(봇 차단 등) 판단하지 않아요. 가격(만 원)·크기·시간 같은 생활 숫자는 보지 않아요.
STAT = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(%p|%|퍼센트|배|명|건|억\s*원|억|조\s*원|조|개국|가구)"
                  r"|(?:징역|구형|형량|금고)\s*(\d+)\s*년")
_text_cache = {}


def page_text(url):
    if url in _text_cache:
        return _text_cache[url]
    t = ""
    try:
        r = requests.get(url, headers=UA, timeout=15, allow_redirects=True)
        if r.status_code < 400 and "html" in r.headers.get("content-type", "html"):
            r.encoding = r.apparent_encoding if not r.encoding or r.encoding.lower() == "iso-8859-1" else r.encoding
            h = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", r.text)
            t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))
            if len(t) < 300:  # 자바스크립트로만 그리는 페이지 → 못 본 걸로
                t = ""
    except requests.RequestException:
        t = ""
    _text_cache[url] = t
    return t


def _num(s):
    return s.replace(",", "")


def factcheck(md, urls):
    """반환: {"checked": 연 출처 수, "missing": [출처에서 못 찾은 숫자 표현]}"""
    skip = ("link.coupang.com", "blog.naver.com/cafe_peanut")
    urls = [u for u in dict.fromkeys(urls) if u and not any(k in u for k in skip)][:25]
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(8) as ex:
        texts = [x for x in ex.map(page_text, urls) if x]
    if not texts:
        return {"checked": 0, "missing": []}
    pool = _num(" ".join(texts))
    body = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", md)
    body = re.sub(r"<[^>]+>", " ", body)
    body = re.sub(r"(?m)^## (참고 자료|참고|출처).*", "", body, flags=re.S)
    body = re.sub(r"(?m)(이어 읽기|함께 보면|같이 보면).*$", "", body)  # 우리 다른 글 제목
    # 우리가 직접 잰 숫자(네이버 검색광고·데이터랩·서치 콘솔)는 웹 출처가 없어도 돼요
    body = re.sub(r"[^.\n]*(검색광고|데이터랩|키워드 도구|서치 ?콘솔|서치어드바이저)[^.\n]*", "", body)
    missing = []
    for m in STAT.finditer(body):
        if body[max(0, m.start() - 1):m.start()] == "제":
            continue  # 형사소송법 제374조 같은 조문 번호
        n = _num(m.group(1) or m.group(3))
        if not n or n in ("0", "1", "2", "100") and (m.group(2) or "") in ("%", "배"):
            continue  # '2배', '100%' 같은 흔한 말은 넘어가요 (100% 과장은 따로 걸러요)
        if not re.search(rf"(?<![\d.]){re.escape(n)}(?![\d])", pool):
            missing.append(m.group(0).strip())
    return {"checked": len(texts), "missing": list(dict.fromkeys(missing))[:8]}
