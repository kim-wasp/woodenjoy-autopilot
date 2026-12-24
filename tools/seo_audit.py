"""12/24 사이트별 SEO / AEO / GEO 기술 점검 (읽기만). 결과: status/audit/seo1224.json"""
import json, re, html, requests, xml.etree.ElementTree as ET
U = {"User-Agent": "Mozilla/5.0 (seo-audit)"}
S = requests.Session(); S.headers.update(U)
SITES = {"sisibibi": "https://sisibibinote.kr", "forsmartlife": "https://forsmartlife.com", "infobay": "https://myinfobay.com"}
AI_BOTS = ["GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-SearchBot", "PerplexityBot", "Google-Extended", "Yeti", "CCBot", "Bingbot"]


def get(u):
    try:
        r = S.get(u, timeout=40)
        return r.status_code, r.text
    except Exception as e:  # noqa: BLE001
        return 0, str(e)


def sitemap_urls(base):
    out = []
    for path in ["/sitemap.xml", "/sitemap_index.xml"]:
        c, t = get(base + path)
        if c != 200 or "<" not in t:
            continue
        locs = re.findall(r"<loc>([^<]+)</loc>", t)
        subs = [l for l in locs if l.endswith(".xml")]
        for s in subs[:4]:
            c2, t2 = get(s)
            if "post" in s or "blog" in s or len(subs) == 1:
                out += re.findall(r"<loc>([^<]+)</loc>", t2)
        out += [l for l in locs if not l.endswith(".xml")]
        if out:
            return path, out
    return None, []


def page(u):
    c, t = get(u)
    if c != 200:
        return {"url": u, "status": c}
    head = t.split("</head>")[0]
    m = lambda p: (re.search(p, head, re.I | re.S) or [None, None])[1]
    ld_types, authors, dates = [], [], {}
    for blk in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', t, re.S):
        try:
            j = json.loads(blk)
        except Exception:  # noqa: BLE001
            ld_types.append("깨진 JSON-LD"); continue
        items = j.get("@graph", [j]) if isinstance(j, dict) else j
        for it in items if isinstance(items, list) else [items]:
            if not isinstance(it, dict):
                continue
            ty = it.get("@type"); ld_types += ty if isinstance(ty, list) else [ty]
            a = it.get("author")
            if a:
                authors.append(a.get("name") if isinstance(a, dict) else str(a)[:60])
            for k in ("datePublished", "dateModified"):
                if it.get(k): dates[k] = it[k]
    body = t.split("<body", 1)[-1]
    main = re.search(r"<(article|main)[^>]*>(.*?)</\1>", body, re.S)
    b = main.group(2) if main else body
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", b, flags=re.S)))).strip()
    h2 = [re.sub(r"<[^>]+>", "", x).strip() for x in re.findall(r"<h2[^>]*>(.*?)</h2>", b, re.S)]
    ps = [re.sub(r"<[^>]+>", "", x).strip() for x in re.findall(r"<p[^>]*>(.*?)</p>", b, re.S)]
    ps = [x for x in ps if len(x) > 20]
    imgs = re.findall(r"<img[^>]*>", b)
    links = re.findall(r'href="(https?://[^"]+)"', b)
    host = re.sub(r"https?://([^/]+).*", r"\1", u)
    return {"url": u, "status": c, "title": html.unescape(m(r"<title>(.*?)</title>") or ""), "title_len": len(html.unescape(m(r"<title>(.*?)</title>") or "")),
            "desc": html.unescape(m(r'<meta name="description" content="([^"]*)"') or ""), "canonical": m(r'<link rel="canonical" href="([^"]+)"'),
            "robots": m(r'<meta name="robots" content="([^"]+)"'), "og_title": bool(m(r'property="og:title" content="([^"]+)"')), "og_image": bool(m(r'property="og:image" content="([^"]+)"')),
            "lang": (re.search(r'<html[^>]*lang="([^"]+)"', t) or [None, None])[1], "ld_types": sorted({str(x) for x in ld_types}), "authors": authors[:3], "dates": dates,
            "h1": len(re.findall(r"<h1", t)), "h2": len(h2), "h2_question": sum(1 for x in h2 if re.search(r"[?？]|나요|까요|할까|인가|언제|얼마|어떻게|왜|무엇|뭔가", x)), "h2_sample": h2[:5],
            "first_p": ps[0][:200] if ps else "", "chars": len(text), "tables": len(re.findall(r"<table", b)), "lists": len(re.findall(r"<(ul|ol)", b)),
            "faq": bool(re.search(r"자주 묻는|FAQ", b)), "imgs": len(imgs), "img_no_alt": sum(1 for i in imgs if not re.search(r'alt="[^"]+"', i)),
            "ext_links": len([l for l in links if host not in l]), "int_links": len([l for l in links if host in l]),
            "date_visible": bool(re.search(r"20\d\d[.년-]\s?\d{1,2}[.월-]\s?\d{1,2}", text[:1500])), "byline": bool(re.search(r"작성자|글쓴이|편집|by ", text[:1500], re.I))}


res = {}
for sid, base in SITES.items():
    c, rb = get(base + "/robots.txt")
    blocked = {}
    cur = []
    for line in rb.splitlines():
        l = line.strip()
        if l.lower().startswith("user-agent:"):
            cur = [l.split(":", 1)[1].strip()]
        elif l.lower().startswith("disallow:") and l.split(":", 1)[1].strip() == "/":
            for a in cur:
                blocked[a] = True
    path, urls = sitemap_urls(base)
    posts = [u for u in urls if u.rstrip("/") != base and not re.search(r"/(about|contact|privacy|terms|category|tag|page|author|glossary|editorial|medical|flu-weekly|health-calc|%ed%99%88)", u)]
    pick = posts[:3] if sid != "infobay" else [u for u in posts if "/blog/" in u][:3] or posts[:3]
    res[sid] = {"robots_status": c, "robots_txt": rb[:1200], "blocked_all": blocked, "ai_bots_blocked": [a for a in AI_BOTS if blocked.get(a) or (blocked.get("*") and a not in rb)],
                "sitemap": path, "sitemap_count": len(urls), "llms_txt": get(base + "/llms.txt")[0], "rss": get(base + "/feed/")[0] if sid == "forsmartlife" else get(base + "/rss.xml")[0],
                "home": page(base + "/"), "posts": [page(u) for u in pick]}
    print(sid, "sitemap", path, len(urls), "posts", [p.get("url") for p in res[sid]["posts"]])
json.dump(res, open("status/audit/seo1224.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
