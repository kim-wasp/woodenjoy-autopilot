"""12/24 사장님 결정: forsmartlife 애드센스 두 번째 거절 뒤 정리
- 3~5월 옛 글(2026-06 이전 발행) 휴지통으로 (WP 휴지통, 30일 안 되살릴 수 있음), 주제는 sites/forsmartlife/rewrite_topics.json 에 남겨 새로 씀
- 남은 글: 삭제한 글로 가는 본문 링크 빼기, AI 사진과 AI 안내 줄 빼기(대표 이미지 포함), 글이 표로 시작하면 표를 첫 소제목 앞(도입부 뒤)으로
- 작성자 표시: gracelyun28 → wellnote0707 (로그인 아이디는 WP 가 못 바꿔서 그대로, 화면에 보이는 이름과 주소만)
사용: WP=비번 python3 tools/fsl_reset.py [--apply]   (없으면 읽기만, status/audit/fsl_reset.json 에 계획)"""
import base64, json, os, re, sys, html
import requests
APPLY = "--apply" in sys.argv
B = "https://forsmartlife.com/wp-json"
A = {"Authorization": "Basic " + base64.b64encode(f"gracelyun28:{os.environ['WP']}".encode()).decode(), "User-Agent": "Mozilla/5.0"}
S = requests.Session(); S.headers.update(A)
CUT = "2026-06-01"


def all_posts():
    out, page = [], 1
    while True:
        r = S.get(B + "/wp/v2/posts", params={"per_page": 20, "page": page, "context": "edit", "status": "publish"}, timeout=120)
        if r.status_code != 200:
            raise SystemExit(f"글 목록 {page}쪽 실패 {r.status_code} → 멈춤(일부만 읽고 지우지 않게)")
        if not r.json():
            break
        out += r.json()
        if page >= int(r.headers.get("X-WP-TotalPages", 1)):
            break
        page += 1
    return out


posts = all_posts()
total = int(S.get(B + "/wp/v2/posts", params={"per_page": 1, "status": "publish", "context": "edit"}, timeout=60).headers.get("X-WP-Total", 0))
assert len(posts) == total, f"읽은 글 {len(posts)} != 전체 {total}"
old = [p for p in posts if p["date"] < CUT]
keep = [p for p in posts if p["date"] >= CUT]
old_slugs = {p["slug"] for p in old}
plan = {"apply": APPLY, "old": [], "keep": [], "redirects": [], "user": {}}


def season(title):
    if re.search(r"봄|춘곤|꽃가루|꽃샘|황사|미세먼지|진드기|4월|5월|환절기", title):
        return "spring"
    if re.search(r"온열|폭염|열사병|여름", title):
        return "summer"
    return "any"


for p in old:
    plan["old"].append({"id": p["id"], "date": p["date"][:10], "slug": p["slug"], "title": p["title"]["raw"], "season": season(p["title"]["raw"])})

AI_LINE = re.compile(r"<p[^>]*>\s*※\s*이 글의 사진은[^<]*AI[^<]*</p>\s*|※\s*이 글의 사진은[^\n<]*AI로 만든[^\n<]*", re.S)


def strip_old_links(c):
    n = 0
    def rep(m):
        nonlocal n
        href, inner = m.group(1), m.group(2)
        slug = href.rstrip("/").split("/")[-1]
        if "forsmartlife.com" in href and slug in old_slugs:
            n += 1
            return inner
        return m.group(0)
    c = re.sub(r'<a [^>]*href="([^"]+)"[^>]*>(.*?)</a>', rep, c, flags=re.S)
    return c, n


def strip_images(c):
    n = len(re.findall(r"<img\b", c))
    c = re.sub(r"<!-- wp:image[^>]*-->.*?<!-- /wp:image -->\s*", "", c, flags=re.S)
    c = re.sub(r"<figure[^>]*>\s*(<a[^>]*>)?\s*<img[^>]*>\s*(</a>)?\s*(<figcaption.*?</figcaption>)?\s*</figure>\s*", "", c, flags=re.S)
    c = re.sub(r"<p[^>]*>\s*<img[^>]*>\s*</p>\s*", "", c)
    c = re.sub(r"<img[^>]*>\s*", "", c)
    return c, n


def table_first(c):
    """글이 '흔히 듣는 말과 공식 기준' 표 블록(<!-- wp:html --> sig-myth)으로 시작하면, 그 블록을 두 번째 소제목 앞으로 옮겨요.
    (첫 소제목과 그 답 문단을 먼저 읽고 표를 보게). 모양이 다르면 건드리지 않아요."""
    head = re.sub(r"<[^>]+>", " ", c[:1500])
    if not re.sub(r"\s+", " ", html.unescape(head)).strip().startswith("흔히 듣는 말"):
        return c, False
    m = re.search(r"<!-- wp:html -->\s*<div class=\"sig-myth\".*?<!-- /wp:html -->\s*", c, flags=re.S)
    if not m or re.sub(r"<[^>]+>|<!--.*?-->", "", c[:m.start()], flags=re.S).strip():
        return c, False
    block = m.group(0)
    rest = c[:m.start()] + c[m.end():]
    hs = [x.start() for x in re.finditer(r"<h2", rest)]
    if len(hs) < 2:
        return c, False
    i = hs[1]
    return rest[:i] + block + "\n" + rest[i:], True


for p in keep:
    c0 = p["content"]["raw"]
    c, links = strip_old_links(c0)
    c, imgs = strip_images(c)
    c, n_ai = AI_LINE.subn("", c)
    c, moved = table_first(c)
    row = {"id": p["id"], "slug": p["slug"], "title": p["title"]["raw"][:40], "links_removed": links, "imgs_removed": imgs, "ai_note_removed": n_ai,
           "table_moved": moved, "featured": p.get("featured_media"), "author": p.get("author")}
    plan["keep"].append(row)
    if moved and "sample" not in plan:
        plan["sample"] = {"slug": p["slug"], "before": c0[:4000], "after": c[:4000]}
    if APPLY and (c != c0 or p.get("featured_media")):
        r = S.post(B + f"/wp/v2/posts/{p['id']}", json={"content": c, "featured_media": 0}, timeout=90)
        row["saved"] = r.status_code

# Rank Math 301: 삭제할 옛 글로 가는 연결
rr = S.get(B + "/rankmath/v1/redirections", timeout=60)
plan["redirects_probe"] = rr.status_code
try:
    for x in rr.json() if rr.status_code == 200 else []:
        plan["redirects"].append(x)
except Exception:  # noqa: BLE001
    pass

# 작성자
me = S.get(B + "/wp/v2/users/me", params={"context": "edit"}, timeout=60).json()
plan["user"] = {k: me.get(k) for k in ("id", "username", "name", "slug", "nickname", "first_name", "last_name", "description")}
if APPLY:
    r = S.post(B + f"/wp/v2/users/{me['id']}", json={"name": "wellnote0707", "nickname": "wellnote0707", "slug": "wellnote0707"}, timeout=60)
    plan["user_saved"] = [r.status_code, {k: r.json().get(k) for k in ("name", "slug")} if r.ok else r.text[:200]]

# 고정 페이지 안의 gracelyun28, 편집팀 표기
pages = S.get(B + "/wp/v2/pages", params={"per_page": 100, "context": "edit"}, timeout=60).json()
plan["pages"] = []
for pg in pages:
    raw = pg["content"]["raw"]
    new = raw.replace("gracelyun28", "wellnote0707")
    if APPLY and new != raw:
        r = S.post(B + f"/wp/v2/pages/{pg['id']}", json={"content": new}, timeout=60)
        pg_saved = r.status_code
    else:
        pg_saved = None
    plan["pages"].append({"id": pg["id"], "slug": pg["slug"], "grace": raw.count("gracelyun28"), "team": raw.count("편집팀"), "saved": pg_saved, "about_text": re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw))[:1500] if pg["slug"] == "about" else ""})

if APPLY:
    for p in old:
        r = S.delete(B + f"/wp/v2/posts/{p['id']}", timeout=60)  # force 없이 → 휴지통
        next(x for x in plan["old"] if x["id"] == p["id"])["trashed"] = r.status_code
    json.dump({"note": "12/24 삭제한 옛 글 주제. 제목은 그대로 쓰지 말고 지금 규칙으로 새로 지어요. season 이 지금 계절과 맞거나 any 일 때만 써요",
               "topics": [{"topic": x["title"], "season": x["season"], "old_slug": x["slug"], "used_at": None} for x in plan["old"]]},
              open("sites/forsmartlife/rewrite_topics.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

os.makedirs("status/audit", exist_ok=True)
json.dump(plan, open("status/audit/fsl_reset.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("old", len(old), "keep", len(keep), "links", sum(x["links_removed"] for x in plan["keep"]), "imgs", sum(x["imgs_removed"] for x in plan["keep"]),
      "ai", sum(x["ai_note_removed"] for x in plan["keep"]), "moved", sum(x["table_moved"] for x in plan["keep"]), "redir", plan["redirects_probe"], len(plan["redirects"]), "user", plan["user"])
