"""승인된 글을 올려요: 블로그(워드프레스/네이버) · 인스타 · 스레드.

  python3 engine/publish.py <글폴더> <blog|instagram|threads> [--dry-run]

- 워드프레스: REST API + 앱 비밀번호 (사이트 설정 blog.wordpress.user, 비밀키 이름 app_password_secret)
- 인스타·스레드: Meta 공식 API (비밀키 이름 instagram.token_secret / threads.token_secret)
  카드 이미지는 공개 저장소 주소(raw.githubusercontent.com)로 넘겨요
- 결과는 post.json 의 published 에 기록돼요
"""
import base64
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from common import ROOT, load_json, load_site, log, now_kst, save_json, secret, supabase_base  # noqa: E402
import mdhtml  # noqa: E402

REPO = os.environ.get("GITHUB_REPOSITORY", "kim-wasp/woodenjoy-autopilot")
TEST = False
RAW = f"https://raw.githubusercontent.com/{REPO}/main"


def raw_url(d, name):
    return f"{RAW}/{d.relative_to(ROOT).as_posix()}/{name}"


def link_for(site, post):
    return (post.get("published") or {}).get("blog_url") or post.get("link") or site.get("url", "")


def body_images(d, post, md):
    """본문의 [[card:N]]·[[photo:N]] 자리에 들어갈 파일과 대체 텍스트"""
    import re
    slides = (load_json(d / "cards.json") or {}).get("slides", [])
    alts = {p["file"]: p.get("alt", "") for p in post.get("photos", [])}
    out = {}
    for kind, n in re.findall(r"\[\[(card|photo):(\d+)\]\]", md):
        n = int(n)
        if kind == "card":
            f = d / "cards" / f"{n:02d}.jpg"
            alt = slides[n - 1]["title"].replace("*", "").replace("\n", " ") if n <= len(slides) else ""
        else:
            f = d / f"photo{n}.jpg"
            alt = alts.get(f.name, "")
        if f.exists():
            out[f"{kind}:{n}"] = (f, alt)
    return out


# ---------- 네이버 (uplika) ----------
def coupang_guard(site, d, post):
    """12/4 사장님: 우드엔조이는 쿠팡이 수익원이라 쿠팡 링크 없이 올리면 안 돼요.
    링크가 없으면 coupang_wish 로 받아 둔 링크를 '이 글에 쓴 준비물' 칸에 넣고(글 파일에도 저장), 그래도 없으면 발행을 멈춰요"""
    f = d / "article.md"
    md = f.read_text(encoding="utf-8")
    need = ((site.get("monetization") or {}).get("coupang") or {}).get("require") and post.get("kind") != "issue"
    if not need or "link.coupang.com" in md:
        return md
    sys.path.insert(0, str(ROOT / "engine"))
    from generate import supplies_block, load_json as _lj
    items = (_lj(ROOT / "topics/coupang_links.json", {}) or {}).get("items", [])
    by = {(i.get("search") or i.get("name") or "").replace(" ", ""): i for i in items}
    got = []
    for w in post.get("coupang_wish") or []:
        i = by.get((w.get("search") or w.get("name") or "").replace(" ", ""))
        if i and i.get("url"):
            got.append({"name": w["name"], "url": i["url"], "why": w.get("why", "")})
    md2 = supplies_block(md, got)
    if "link.coupang.com" not in md2:
        raise RuntimeError("쿠팡 링크가 없어서 발행을 멈췄어요 → 관리화면 쿠팡 링크에서 이 글 상품 링크를 채운 뒤 다시 발행")
    if "쿠팡 파트너스 활동" not in md2:
        md2 = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.\n\n" + md2
    f.write_text(md2, encoding="utf-8")
    log(f"  쿠팡 링크 {len(got)}개를 준비물 칸에 넣고 발행해요")
    return md2


def naver_url(pid, tries=1):
    """12/9: uplika 는 글을 올린 직후엔 주소(permalink)를 안 줄 때가 있어요 → 나중에 다시 물어봐요.
    (주소 없이 스레드가 먼저 올라가서 링크가 블로그 첫 화면으로 간 글이 여럿 있었어요)"""
    if not pid:
        return None
    try:
        os.environ.setdefault("UPLIKA_API_KEY", secret("UPLIKA_API_KEY"))
        from publish_naver import Uplika
        api = Uplika(False)
        for i in range(tries):
            st = api.call("GET", f"/v1/posts/{pid}")
            t = (st.get("targets") or [{}])[0]
            url = st.get("permalink") or t.get("permalink") or t.get("url")
            if url and re.search(r"blog\.naver\.com/[^/]+/\d+", url):
                return url
            if i < tries - 1:
                time.sleep(15)
    except Exception as e:  # noqa: BLE001
        log(f"  네이버 글 주소 확인 실패: {str(e)[:120]}")
    return None


def post_link_ok(site, d, post):
    """스레드에 걸 링크가 '그 글'의 주소인지 확인해요. 없거나 틀리면 다시 받아 오고, 그래도 안 되면 False.
    - 네이버: blog.naver.com/<아이디>/<글번호> 꼴이어야 하고, uplika 에 다시 물어 받은 주소와 같아야 해요
    - 그 밖: 사이트 첫 화면이 아니고, 실제로 열려야 해요"""
    pub = post.setdefault("published", {})
    url = pub.get("blog_url") or ""
    home = (site.get("url") or "").rstrip("/")
    if site["blog"].get("platform") == "naver":
        real = naver_url(pub.get("blog"), tries=4) if pub.get("blog") else None
        if real and real != url:
            log(f"  블로그 글 주소 확인: {url or '(없음)'} → {real}")
            pub["blog_url"] = url = real
            save_json(d / "post.json", post)
        if not re.search(r"blog\.naver\.com/[^/]+/\d+", url or ""):
            return False
    elif not url or url.rstrip("/") == home:
        return False
    try:
        sys.path.insert(0, str(ROOT / "engine"))
        import sources
        if not sources.alive(url):
            log(f"  블로그 글 주소가 열리지 않아요: {url}")
            return False
    except Exception:  # noqa: BLE001
        pass
    return True


NEED_CP_KINDS = ("buy", "tool")


MARKER_LEFT = re.compile(r"\[(?:/?인용구[^\]]*|/?형광|구분선|표 서식[^\]]*|표 이미지 후보|이미지:[^\]]*|사진:[^\]]*|쿠팡:[^\]]*)\]")


def naver_markers(text):
    """12/21: 원고 표시 형식([구분선], [형광], [인용구-팁] 등)이 네이버에 글자 그대로 보인 글이 있었어요
    (12/1 현관문 패킹 글 등) → 네이버 형식으로 바꾸고, 남은 게 있으면 아래 관문에서 멈춰요"""
    text = re.sub(r"^[ \t]*\[구분선\][ \t]*$", "---", text, flags=re.M)
    text = re.sub(r"^[ \t]*\[표 서식[^\]]*\][ \t]*\n?", "", text, flags=re.M)
    text = re.sub(r"\[형광\](.+?)\[/형광\]", lambda m: f"**{m.group(1).strip()}**", text, flags=re.S)
    text = re.sub(r"^[ \t]*\[인용구[^\]]*\](.+?)\[/인용구\][ \t]*$", lambda m: "> " + " ".join(m.group(1).split()), text, flags=re.M | re.S)
    return text


def cp_fallback(site, post, text):
    """쿠팡이 들어가야 하는 글인데 링크가 0개면, 이미 확인해 둔 쿠팡 링크 목록에서 이 글 검색어와 맞는 상품을 찾아
    '이 글에 쓴 준비물' 칸 + 상품 카드로 넣어요 (API 없이). 못 찾으면 그대로 두고 아래 관문에서 멈춰요."""
    if re.search(r"https://link\.coupang\.com/", text) or not (post.get("kind") in NEED_CP_KINDS or post.get("coupang_wish")):
        return text
    import coupang
    from generate import coupang_items
    kws = [((post.get("keywords") or {}).get("main") or "")]  # 보조 검색어까지 쓰면 엉뚱한 상품(드릴 글에 건전지)이 걸려요
    got = []
    for it in coupang_items(site):
        nm = it.get("picked") or it.get("name") or ""
        if any(k and coupang.relevant(nm, k) for k in kws) and it["url"] not in [g["url"] for g in got]:
            got.append({"name": it.get("name") or nm, "url": it["url"]})
        if len(got) >= 2:
            break
    if not got:
        return text
    disc = ((site.get("monetization") or {}).get("coupang") or {}).get("disclosure", "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.")
    rows = "\n\n".join(f"👉 [{g['name']} 가격, 후기 보기]({g['url']})\n\n@card({g['url']})" for g in got)
    block = "## 이 글에 쓴 준비물\n\n" + rows + "\n\n"
    i = text.find("## 자주 묻는 질문")
    text = text[:i] + block + text[i:] if i >= 0 else text.rstrip() + "\n\n" + block
    if disc not in text:
        text = f"**{disc}** {{.size=19 .color=#e7000b}}\n\n" + text
    log(f"  쿠팡 링크가 없어 확인된 목록에서 {len(got)}개 넣음: " + ", ".join(g["name"] for g in got))
    return text


def naver_gate(site, post, text):
    """12/21 사장님: 새 규칙을 넣으면서 기존 규칙이 빠지면 안 돼요 → 네이버 발행 직전 마지막 관문.
    지켜야 할 기존 규칙을 여기서 한 번 더 확인하고, 하나라도 어기면 발행하지 않고 멈춰요 (관리화면 실패 + 휴대폰 알림)."""
    cp = ((site.get("monetization") or {}).get("coupang") or {})
    if not cp.get("enabled"):
        return
    links = set(re.findall(r"https://link\.coupang\.com/[^\s)\]]+", text))
    bad = []
    if (post.get("kind") in NEED_CP_KINDS or post.get("coupang_wish")) and not links:
        bad.append("쿠팡 상품이 들어가야 하는 글(구매 가이드, 공구 사용법)인데 쿠팡 링크가 0개")
    if links:
        if text.count("@card(") < 1:
            bad.append("쿠팡 링크가 있는데 상품 카드(@card)가 하나도 없어 눈에 안 띔")
        disc = cp.get("disclosure", "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.")
        head = text[:400]
        if disc not in head:
            bad.append("쿠팡 대가성 문구가 글 맨 앞에 쿠팡이 준 문구 그대로 없음")
        if text.count(disc) > 1:
            bad.append("쿠팡 대가성 문구가 두 번 이상")
    left = sorted(set(MARKER_LEFT.findall(text)))
    if left:
        bad.append("원고 표시 형식이 글자 그대로 남음: " + ", ".join(left[:4]))
    if bad:
        msg = f"{post.get('title', '')}\n" + "\n".join("- " + b for b in bad)
        try:  # 휴대폰 알림 (관리화면 홈에도 실패로 떠요)
            sys.path.insert(0, str(ROOT / "tools"))
            import todo
            todo.ntfy("네이버 발행 멈춤: 규칙 위반", msg, prio=4)
        except Exception as e:  # noqa: BLE001
            log(f"  알림 못 보냄: {e}")
        raise RuntimeError("발행 전 규칙 점검 실패 (발행 안 함): " + " / ".join(bad))


def publish_naver(site, d, post, dry):
    import re
    if not dry:
        os.environ["UPLIKA_API_KEY"] = secret("UPLIKA_API_KEY")
    from publish_naver import Uplika  # tools/publish_naver.py (크롬 확장으로 올려요)
    api = Uplika(dry)
    md = coupang_guard(site, d, post)
    md = with_ai_note(d, post, md)
    media = {}
    imgs = body_images(d, post, md)
    if (d / "hero.jpg").exists():
        imgs["hero"] = (d / "hero.jpg", post["title"])
    real = set(post.get("real_photos") or [])  # 사장님이 찍은 실제 사진은 'AI 활용' 표시를 하지 않아요
    is_real = lambda f: f.name in real
    for key, (f, alt) in imgs.items():
        media[key] = api.upload(f, alt, ai=not is_real(f))
    def rep(m):
        k = m.group(1)
        return (f"![{imgs[k][1]}](media:{media[k]})" + ("" if is_real(imgs[k][0]) else "{.ai}")) if k in media else ""
    text = re.sub(r"\[\[(hero|card:\d+|photo:\d+)\]\]", rep, md)
    # 쿠팡 대가성 문구: 공정위 지침대로 본문 첫 부분에, 본문보다 크고 눈에 띄는 색으로 (굵게 + 19 + 빨강)
    text = re.sub(r"^[*_ ]*(이 포스팅은 쿠팡 파트너스 활동의 일환으로[^\n]*?)[*_ ]*$",
                  lambda m: f"**{m.group(1)}** {{.size=19 .color=#e7000b}}", text, count=1, flags=re.M)
    # 쿠팡 링크가 있는 문단 아래에 상품 이미지 카드(@card) 추가 → 눈에 잘 띄게 (네이버는 HTML 배너를 못 넣어요)
    # 12/21 사고: 링크가 목록(-)이나 표(|) 안에만 있으면 카드를 안 붙여서 본문에서 링크가 안 보였어요
    #   (12/1 현관문 가스켓, 12/16 임팩드릴 글) → 목록·표가 끝나는 자리에 카드를 붙여요
    seen, lines, wait = set(), [], []
    def flush():
        for u in wait:
            lines.extend(["", f"@card({u})", ""])
        wait.clear()
    for line in text.split("\n"):
        in_block = line.lstrip().startswith(("-", "|", "*", "1.", "2.", "3.", "4.", "5."))
        if wait and not in_block:
            flush()
        lines.append(line)
        for u in re.findall(r"https://link\.coupang\.com/[^\s)\]]+", line):
            if u in seen:
                continue
            seen.add(u)
            if in_block:
                wait.append(u)
            else:
                lines.extend(["", f"@card({u})", ""])
    flush()
    text = "\n".join(lines)
    text = naver_markers(text)
    text = cp_fallback(site, post, text)
    naver_gate(site, post, text)
    kw = post.get("keywords") or {}
    tags = [t.replace(" ", "") for t in [kw.get("main", "")] + kw.get("sub", []) if t][:10]
    cfg = site["blog"].get("naver", {})
    acc = cfg.get("account_id")
    if not acc:
        accs = api.call("GET", "/v1/accounts")
        items = accs if isinstance(accs, list) else (accs.get("data") or accs.get("accounts") or [])
        acc = next(a["id"] for a in items if str(a.get("platform", "")).startswith("naver"))
    title = ("[시험] " if TEST else "") + post["title"]
    res = api.call("POST", "/v1/posts", {"content": text, "accountIds": [acc], "mediaIds": list(media.values()), "wait": True,
                                         "options": {"naver_blog": {"title": title, "category": cfg.get("category", ""),
                                                                    "tags": tags, "layout": "as-is",
                                                                    "openType": "private" if TEST else "public"}}})
    t = (res.get("targets") or [{}])[0]
    if t.get("status") == "failed":
        raise RuntimeError(f"네이버 업로드 실패: {t.get('error')}")
    url = res.get("permalink") or t.get("permalink")
    if not url and not dry:
        url = naver_url(res.get("id"), tries=8)  # 최대 2분쯤 기다려 봐요
    return {"blog": res.get("id"), "blog_url": url}


# ---------- 앱 블로그 (커먼센스 /blog, Supabase) ----------
def publish_appblog(site, d, post, dry):
    """사진은 Supabase Storage(공개 버킷)에, 글은 posts 표에 넣어요. 앱의 /blog 페이지가 이 표를 읽어요."""
    import re
    cfg = site["blog"].get("app", {})
    app = site.get("app") or {}
    base = supabase_base("https://example.supabase.co" if dry else secret(app.get("supabase_url_secret", "SUPABASE_URL")))
    key = "DRY" if dry else secret(app.get("supabase_key_secret", "SUPABASE_SERVICE_KEY"))
    h = {"apikey": key, **({} if key.startswith("sb_") else {"Authorization": f"Bearer {key}"})}
    bucket, table = cfg.get("bucket", "blog"), cfg.get("table", "posts")
    slug = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", d.name)

    def upload(f):
        path = f"{slug}/{f.name if f.parent == d else 'card-' + f.name}"
        if dry:
            log(f"  [미리보기] 사진 올리기 {bucket}/{path}")
        else:
            r = requests.post(f"{base}/storage/v1/object/{bucket}/{path}", headers={**h, "Content-Type": "image/jpeg", "x-upsert": "true"},
                              data=f.read_bytes(), timeout=120)
            if r.status_code >= 400:
                raise RuntimeError(f"사진 올리기 실패 {r.status_code}: {r.text[:200]}")
        return f"{base}/storage/v1/object/public/{bucket}/{path}"
    md = with_ai_note(d, post, (d / "article.md").read_text(encoding="utf-8"))
    urls = {}
    if (d / "hero.jpg").exists():
        urls["hero"] = upload(d / "hero.jpg")
    for k, (f, alt) in body_images(d, post, md).items():
        urls[k] = upload(f)
    alts = {k: a for k, (f, a) in body_images(d, post, md).items()}
    html = mdhtml.convert(md, lambda k: (urls.get(k), post["title"] if k == "hero" else alts.get(k, "")))
    row = {"slug": slug, "title": post["title"], "description": post.get("meta_description", ""), "content_html": html, "content_md": md,
           "hero_url": urls.get("hero"), "keywords": [(post.get("keywords") or {}).get("main", "")] + (post.get("keywords") or {}).get("sub", []),
           "sources": post.get("sources", []), "category": post.get("category") if post.get("category") in (cfg.get("categories") or []) else cfg.get("category", ""), "status": "published",
           "published_at": now_kst().isoformat(timespec="seconds")}
    if dry:
        log(f"  [미리보기] {table} 에 글 추가: {row['slug']} ({len(html)}자 HTML)")
    else:
        r = requests.post(f"{base}/rest/v1/{table}", headers={**h, "Content-Type": "application/json", "Prefer": "resolution=merge-duplicates,return=representation"},
                          params={"on_conflict": "slug"}, json=row, timeout=60)
        if r.status_code >= 400:
            raise RuntimeError(f"글 저장 실패 {r.status_code}: {r.text[:300]}")
    url = site["blog"].get("url", site.get("url", "")).rstrip("/") + cfg.get("path", "/blog") + "/" + slug
    return {"blog": slug, "blog_url": url}


# ---------- 독립 정적 블로그 (예: 시시비비노트, GitHub 저장소 → Cloudflare가 자동으로 띄움) ----------
def publish_static(site, d, post, dry):
    """글 폴더를 블로그 저장소의 posts/<날짜>-<슬러그>/ 로 복사하고 올려요. 저장소에 올라가면 Cloudflare가 1~2분 안에 사이트를 다시 만들어요."""
    import re
    import shutil
    import subprocess
    import tempfile
    import yaml
    cfg = site["blog"].get("static", {})
    slug = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", d.name)
    today = now_kst().date().isoformat()
    prev = re.match(r".*?(\d{4}-\d{2}-\d{2})-", str((post.get("published") or {}).get("blog") or ""))
    if prev and os.environ.get("FORCE"):
        today = prev.group(1)  # 다시 올리기: 처음 올린 날짜 그대로
    md = with_ai_note(d, post, (d / "article.md").read_text(encoding="utf-8"))
    md = re.sub(r"^\s*\[\[hero\]\]\s*$", "", md, flags=re.M)  # 대표 사진은 블로그 틀이 제목 아래에 넣어요
    imgs = body_images(d, post, md)
    files = []

    def rep(m):
        k = m.group(1)
        if k not in imgs:
            return ""
        f, alt = imgs[k]
        name = f.name if f.parent == d else "card-" + f.name
        files.append((f, name))
        return f"![{alt}]({name})"
    md = re.sub(r"^\s*\[\[(card:\d+|photo:\d+)\]\]\s*$", rep, md, flags=re.M)
    # 출처 목록은 블로그 틀이 글 끝에 따로 보여 줘요 → 본문의 참고 자료 칸은 빼요
    md = re.sub(r"\n## (참고 자료|참고|출처)\s*\n.*?(?=\n## |\Z)", "\n", md, flags=re.S)
    md = re.sub(r"\n{3,}", "\n\n", md).strip() + "\n"
    if site.get("poll") and post.get("poll_statement") and not post.get("poll_id") and not dry:
        try:  # 12/20 독자 투표 카드 (커먼센스 Supabase)
            import polls
            post["poll_id"] = polls.create(site, post["poll_statement"])
            log(f"  독자 투표 카드 {post['poll_id']}")
        except Exception as e:  # noqa: BLE001
            log(f"  독자 투표 카드 못 만듦(글은 그대로 올려요): {e}")
    cats = cfg.get("categories") or []
    meta = {"title": post["title"], "description": post.get("meta_description", ""), "date": today,
            "category": post.get("category") if post.get("category") in cats else cfg.get("category", ""),
            "conclusion": post.get("conclusion", ""), **({"term_def": post["term_def"]} if post.get("term_def") else {}),
            **({"poll_id": post["poll_id"], "poll_statement": post["poll_statement"]} if post.get("poll_id") else {}), "tags": [(post.get("keywords") or {}).get("main", "")] + (post.get("keywords") or {}).get("sub", []),
            "sources": [{"title": x.get("title", ""), "url": x["url"]} for x in post.get("sources", []) if x.get("url")]}
    if (d / "hero.jpg").exists():
        meta["hero"] = "hero.jpg"
        meta["hero_alt"] = post["title"]
        files.append((d / "hero.jpg", "hero.jpg"))
    text = "---\n" + yaml.safe_dump(meta, allow_unicode=True, sort_keys=False) + "---\n" + md
    folder = f"{cfg.get('path', 'posts')}/{today}-{slug}"
    url = site["blog"].get("url", site.get("url", "")).rstrip("/") + f"/posts/{slug}/"
    if dry:
        log(f"  [미리보기] {cfg['repo']} {folder}/post.md ({len(md)}자) + 사진 {len(files)}장 → {url}")
        return {"blog": folder, "blog_url": url}
    tok = secret(cfg.get("token_secret", "SISIBIBI_TOKEN"))
    tmp = Path(tempfile.mkdtemp())
    run = lambda *a: subprocess.run(a, cwd=tmp, check=True, capture_output=True, text=True)  # noqa: E731
    subprocess.run(["git", "clone", "-q", "--depth", "1", f"https://x-access-token:{tok}@github.com/{cfg['repo']}.git", str(tmp)],
                   check=True, capture_output=True, text=True)
    old = [p for p in (tmp / cfg.get("path", "posts")).glob(f"*-{slug}") if p.is_dir()]
    for p in old:  # 같은 글을 다시 올리면 바꿔요 (날짜가 달라도 하나만)
        shutil.rmtree(p)
    out = tmp / folder
    out.mkdir(parents=True, exist_ok=True)
    (out / "post.md").write_text(text, encoding="utf-8")
    for f, name in files:
        shutil.copy(f, out / name)
    run("git", "config", "user.name", "studio-bot")
    run("git", "config", "user.email", "bot@users.noreply.github.com")
    run("git", "add", "-A")
    run("git", "commit", "-qm", f"글 올림: {post['title']}")
    for i in range(3):
        r = subprocess.run(["git", "push", "-q", "origin", "HEAD"], cwd=tmp, capture_output=True, text=True)
        if r.returncode == 0:
            break
        subprocess.run(["git", "pull", "-q", "--rebase"], cwd=tmp, capture_output=True, text=True)
    else:
        raise RuntimeError(f"블로그 저장소에 올리기 실패: {r.stderr.replace(tok, '***')[:300]}")
    shutil.rmtree(tmp, ignore_errors=True)
    return {"blog": folder, "blog_url": url}


# ---------- 워드프레스 ----------
class WP:
    def __init__(self, site, dry):
        cfg = site["blog"]["wordpress"]
        self.base = site["blog"]["url"].rstrip("/") + "/wp-json/wp/v2"
        self.dry = dry
        if not dry:
            token = base64.b64encode(f"{cfg['user']}:{secret(cfg['app_password_secret'])}".encode()).decode()
            self.h = {"Authorization": f"Basic {token}"}

    def req(self, method, path, **kw):
        if self.dry:
            log(f"  [미리보기] {method} {self.base}{path} {list(kw.get('json', {}).keys()) if 'json' in kw else ''}")
            return {"id": 1, "source_url": "https://example.com/x.jpg", "link": "https://example.com/post"}
        r = requests.request(method, self.base + path, headers={**self.h, **kw.pop("headers", {})}, timeout=120, **kw)
        if r.status_code >= 400:
            raise RuntimeError(f"워드프레스 오류 {r.status_code} {path}: {r.text[:300]}")
        return r.json()

    def media(self, f, alt):
        m = self.req("POST", "/media", data=f.read_bytes() if not self.dry else b"",
                     headers={"Content-Disposition": f'attachment; filename="{f.name}"', "Content-Type": "image/jpeg"})
        if alt and not self.dry:
            self.req("POST", f"/media/{m['id']}", json={"alt_text": alt})
        return m

    def category_id(self, name):
        if not name:
            return None
        found = self.req("GET", "/categories", params={"search": name, "per_page": 20})
        for c in found if isinstance(found, list) else []:
            if c.get("name") == name:
                return c["id"]
        return self.req("POST", "/categories", json={"name": name})["id"]


def publish_wordpress(site, d, post, dry):
    wp = WP(site, dry)
    urls = {}
    hero_id = None
    if (d / "hero.jpg").exists():
        m = wp.media(d / "hero.jpg", post["title"])
        hero_id, urls["hero"] = m["id"], m["source_url"]
    elif site["blog"]["wordpress"].get("hero_from_card") and (d / "cards" / "01.jpg").exists():
        hero_id = wp.media(d / "cards" / "01.jpg", post["title"])["id"]  # 12/24 forsmartlife: AI 사진 대신 첫 카드(도표)를 대표 이미지로
    md = with_ai_note(d, post, (d / "article.md").read_text(encoding="utf-8"))
    if hero_id and not site["blog"]["wordpress"].get("hero_in_body", False):
        md = re.sub(r"^\s*\[\[hero\]\]\s*$\n?", "", md, flags=re.M)  # 대표 이미지가 글 위에 이미 보여서 본문에 또 넣지 않아요
    for key, (f, alt) in body_images(d, post, md).items():
        urls[key] = wp.media(f, alt)["source_url"]
    html = mdhtml.convert(md, lambda k: (urls.get(k), post["title"] if k == "hero" else ""))
    body = {"title": post["title"], "content": html, "status": site["blog"]["wordpress"].get("status", "publish"),
            "excerpt": post.get("meta_description", ""), "slug": d.name[11:]}
    if hero_id:
        body["featured_media"] = hero_id
    allowed = site["blog"].get("categories") or []
    name = post.get("category") if post.get("category") in allowed else site["blog"]["wordpress"].get("category")
    cat = wp.category_id(name)
    if cat:
        body["categories"] = [cat]
    old_id = (post.get("published") or {}).get("blog")
    if isinstance(old_id, int) and os.environ.get("FORCE"):  # 다시 올리기: 새 글을 만들지 않고 그 글을 고쳐요
        body.pop("slug", None)
        res = wp.req("POST", f"/posts/{old_id}", json=body)
    else:
        res = wp.req("POST", "/posts", json=body)
    rank_math_meta(wp, site, res.get("id"), post)
    return {"blog": res.get("id"), "blog_url": res.get("link")}


def rank_math_meta(wp, site, pid, post):
    """Rank Math 'SEO 키워드(초점 키워드)'와 검색 설명 채우기. 구글 순위 신호는 아니고(구글은 키워드 메타를 안 씀),
    Rank Math 점검 점수와 검색 결과 설명 문구에 쓰여요. 실패해도 글 발행에는 영향 없어요."""
    if wp.dry or not pid:
        return
    kw = post.get("keywords") or {}
    focus = ",".join(dict.fromkeys(k for k in [kw.get("main", "")] + kw.get("sub", [])[:4] if k))
    meta = {k: v for k, v in {"rank_math_focus_keyword": focus, "rank_math_description": post.get("meta_description", "")}.items() if v}
    if not meta:
        return
    try:
        url = site["blog"]["url"].rstrip("/") + "/wp-json/rankmath/v1/updateMeta"
        r = requests.post(url, headers=wp.h, json={"objectType": "post", "objectID": pid, "meta": meta}, timeout=60)
        log(f"  Rank Math SEO 키워드·설명: {r.status_code}")
    except Exception as e:  # noqa: BLE001
        log(f"  Rank Math 설정 건너뜀: {e}")


# ---------- 인스타 · 스레드 ----------
IG, TH = "https://graph.instagram.com", "https://graph.threads.net/v1.0"


def _post(dry, url, data):
    if dry:
        log(f"  [미리보기] POST {url} {[k for k in data if k != 'access_token']}")
        return {"id": "DRY"}
    r = requests.post(url, data=data, timeout=60)
    if r.status_code >= 400:
        raise RuntimeError(f"업로드 실패 {r.status_code}: {r.text[:300]}")
    return r.json()


def _wait(dry, base, cid, tok, field):
    if dry:
        return
    for _ in range(25):
        st = requests.get(f"{base}/{cid}", params={"fields": field, "access_token": tok}, timeout=30).json().get(field)
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"처리 실패: {st}")
        time.sleep(6)
    raise RuntimeError("처리 시간이 너무 오래 걸려요")


def card_urls(d):
    qa = load_json(d / "cards/qa.json", {})
    return [raw_url(d, f"cards/{f}") for f in qa.get("files", [])]


def make_reel(d, sec=2.8):
    """카드 이미지 → 세로 영상(1080x1920, 흐린 배경 위에 카드, 무음 트랙). 2026-11-17 분석: 캐러셀 도달 1~19명, 릴스 1개 124명."""
    import subprocess
    files = [d / "cards" / f for f in load_json(d / "cards/qa.json", {}).get("files", [])]
    files = [f for f in files if f.exists()]
    if not files:
        raise RuntimeError("카드 이미지가 없어요")
    out = d / "cards" / "reel.mp4"
    args = ["ffmpeg", "-y", "-loglevel", "error"]
    for i, f in enumerate(files):
        args += ["-loop", "1", "-t", str(sec + (0.7 if i == 0 else 0)), "-i", str(f)]
    args += ["-f", "lavfi", "-t", str(sec * len(files) + 0.7), "-i", "anullsrc=r=44100:cl=stereo"]
    parts = []
    for i in range(len(files)):
        parts.append(f"[{i}:v]split[a{i}][b{i}];[a{i}]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=30:3,eq=brightness=-0.08[bg{i}];"
                     f"[b{i}]scale=1080:-2[fg{i}];[bg{i}][fg{i}]overlay=(W-w)/2:(H-h)/2,fps=30,format=yuv420p,setsar=1[v{i}]")
    fc = ";".join(parts) + ";" + "".join(f"[v{i}]" for i in range(len(files))) + f"concat=n={len(files)}:v=1:a=0[v]"
    args += ["-filter_complex", fc, "-map", "[v]", "-map", f"{len(files)}:a", "-c:v", "libx264", "-preset", "medium", "-crf", "23",
             "-c:a", "aac", "-b:a", "64k", "-shortest", "-movflags", "+faststart", str(out)]
    subprocess.run(args, check=True)
    return out


def media_url(path):
    """영상은 저장소 main 을 무겁게 하지 않게 'media' 가지에 올리고 그 공개 주소를 써요"""
    import shutil
    import subprocess
    rel = path.relative_to(ROOT).as_posix()
    wt = Path("/tmp/mediawt")
    sh = lambda *a, **k: subprocess.run(list(a), check=True, cwd=k.get("cwd", ROOT), capture_output=True)  # noqa: E731
    shutil.rmtree(wt, ignore_errors=True)
    subprocess.run(["git", "worktree", "prune"], cwd=ROOT)
    if subprocess.run(["git", "fetch", "-q", "--depth", "1", "origin", "media"], cwd=ROOT).returncode == 0:
        sh("git", "worktree", "add", "-q", "-f", str(wt), "FETCH_HEAD")
        sh("git", "checkout", "-q", "-B", "media", cwd=wt)
    else:
        sh("git", "worktree", "add", "-q", "-f", "--detach", str(wt))
        sh("git", "checkout", "-q", "--orphan", "media", cwd=wt)
        sh("git", "rm", "-rqf", ".", cwd=wt)
    (wt / rel).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(path, wt / rel)
    vj = wt / "studio" / "vercel.json"  # 이 가지는 Vercel 미리보기 배포를 하지 않게 (실패 메일 방지)
    if not vj.exists():
        vj.parent.mkdir(exist_ok=True)
        vj.write_text('{\n  "git": { "deploymentEnabled": false }\n}\n')
    sh("git", "add", rel, "studio/vercel.json", cwd=wt)
    sh("git", "-c", "user.name=studio-bot", "-c", "user.email=bot@users.noreply.github.com", "commit", "-qm", f"영상: {rel}", cwd=wt)
    sh("git", "push", "-q", "origin", "HEAD:media", cwd=wt)
    subprocess.run(["git", "worktree", "remove", "-f", str(wt)], cwd=ROOT)
    url = f"https://raw.githubusercontent.com/{REPO}/media/{rel}"
    for _ in range(10):  # 공개 주소가 열릴 때까지
        if requests.head(url, timeout=20).status_code == 200:
            break
        time.sleep(3)
    return url


def publish_reel(site, d, post, tok, dry):
    if dry:
        log("  [미리보기] 릴스 영상 만들기 → media 가지 → REELS")
        return {"instagram": "DRY", "instagram_format": "reels"}
    url = media_url(make_reel(d))
    cover = (card_urls(d) or [None])[0]
    data = {"media_type": "REELS", "video_url": url, "caption": post["instagram"]["caption"], "share_to_feed": "true", "access_token": tok}
    if cover:
        data["cover_url"] = cover
    c = _post(dry, f"{IG}/me/media", data)
    for _ in range(4):  # 영상 처리는 오래 걸려요 (최대 약 10분)
        try:
            _wait(dry, IG, c["id"], tok, "status_code")
            break
        except RuntimeError as e:
            if "오래" not in str(e):
                raise
    out = {"instagram": _post(dry, f"{IG}/me/media_publish", {"creation_id": c["id"], "access_token": tok})["id"], "instagram_format": "reels"}
    out.update(publish_clip(site, d, post))
    return out


def publish_clip(site, d, post):
    """릴스 영상을 네이버 클립에도 올려요 (uplika 크롬 확장). 블로그 글 링크를 '콘텐츠 링크'로 붙여요.
    site.json naver_clip.enabled 이고 uplika 에 네이버 클립이 연결돼 있을 때만. 실패해도 인스타는 그대로 둬요."""
    cfg = site.get("naver_clip") or {}
    reel = d / "cards" / "reel.mp4"
    if not cfg.get("enabled") or not reel.exists() or (post.get("published") or {}).get("naver_clip"):
        return {}
    if not (cfg.get("category") or cfg.get("categoryId")):
        log("  네이버 클립: 카테고리가 아직 없어 건너뜀 (클립 연결 후 site.json naver_clip.category 채우기)")
        return {}
    try:
        os.environ.setdefault("UPLIKA_API_KEY", secret("UPLIKA_API_KEY"))
        from publish_naver import Uplika
        api = Uplika(False)
        accs = api.call("GET", "/v1/accounts")
        accs = accs if isinstance(accs, list) else (accs.get("data") or accs.get("accounts") or [])
        clip = next((a for a in (accs or []) if isinstance(a, dict) and a.get("platform") == "naver_clip" and a.get("status") == "active"), None)
        if not clip:
            log("  네이버 클립: uplika 에 연결된 클립이 없어 건너뜀")
            return {}
        data = reel.read_bytes()
        pre = api.call("POST", "/v1/media/presign", {"fileName": "reel.mp4", "contentType": "video/mp4", "bytes": len(data), "aiGenerated": True})
        requests.put(pre["uploadUrl"], data=data, headers={"content-type": pre.get("contentType", "video/mp4")}, timeout=300).raise_for_status()
        for i in range(8):
            try:
                api.call("POST", f"/v1/media/{pre['id']}/complete", {})
                break
            except RuntimeError as e:
                if "media_not_uploaded" not in str(e) or i == 7:
                    raise
                time.sleep(4 * (i + 1))
        cap = (post.get("instagram") or {}).get("caption", "") or post.get("title", "")
        first = [x.strip() for x in cap.split("\n") if x.strip() and not x.strip().startswith("#")]
        desc = (first[0] if first else post.get("title", ""))[:200]
        if len(desc) < 10:
            desc = post.get("title", "")[:200]
        kw = post.get("keywords") or {}
        tags = [t.replace(" ", "") for t in [kw.get("main", "")] + list(kw.get("sub") or []) if t][:5]
        opts = {"category": cfg.get("category", ""), "tags": tags, "aiGenerated": True}
        if cfg.get("categoryId"):
            opts = {**opts, "categoryId": cfg["categoryId"]}
            opts.pop("category")
        url = (post.get("published") or {}).get("blog_url")
        if url:
            opts["contentLink"] = url
        res = api.call("POST", "/v1/posts", {"content": desc, "accountIds": [clip["id"]], "mediaIds": [pre["id"]],
                                              "options": {"naver_clip": opts}, "wait": True})
        t = (res.get("targets") or [{}])[0]
        if res.get("status") == "failed" or t.get("status") == "failed":
            log(f"  네이버 클립 실패: {json.dumps(t, ensure_ascii=False)[:300]}")
            return {}
        log(f"  네이버 클립 올림: {t.get('permalink') or res.get('id')}")
        return {"naver_clip": res.get("id"), "naver_clip_url": t.get("permalink")}
    except Exception as e:  # noqa: BLE001
        log(f"  네이버 클립 건너뜀: {str(e)[:300]}")
        return {}


def ig_caption(d, post):
    cap = post["instagram"]["caption"]
    slides = (load_json(d / "cards.json") or {}).get("slides", [])
    real = set(post.get("real_photos") or [])
    pics = [s.get("photo") or ((s.get("body") or {}).get("src") if (s.get("body") or {}).get("kind") == "image" else None) for s in slides]
    if any(p and p not in real for p in pics) and "AI" not in cap:
        lines = cap.rstrip().split("\n")
        tags = [l for l in lines if l.strip().startswith("#")]
        body = [l for l in lines if not l.strip().startswith("#")]
        cap = "\n".join(body).rstrip() + "\n\n(사진은 AI로 만든 이미지예요)" + ("\n\n" + "\n".join(tags) if tags else "")
    return cap


def publish_instagram(site, d, post, dry):
    tok = "DRY" if dry else secret(site["instagram"]["token_secret"])
    post = {**post, "instagram": {**post["instagram"], "caption": ig_caption(d, post)}}
    if (site.get("instagram") or {}).get("format", "reels") == "reels":
        try:
            return publish_reel(site, d, post, tok, dry)
        except Exception as e:  # noqa: BLE001
            log(f"  릴스 실패 → 카드뉴스로 올려요: {str(e)[:300]}")
    urls = card_urls(d)
    kids = []
    for u in urls:
        kids.append(_post(dry, f"{IG}/me/media", {"image_url": u, "is_carousel_item": "true", "access_token": tok})["id"])
    for k in kids:
        _wait(dry, IG, k, tok, "status_code")
    car = _post(dry, f"{IG}/me/media", {"media_type": "CAROUSEL", "children": ",".join(kids),
                                         "caption": post["instagram"]["caption"], "access_token": tok})
    _wait(dry, IG, car["id"], tok, "status_code")
    return {"instagram": _post(dry, f"{IG}/me/media_publish", {"creation_id": car["id"], "access_token": tok})["id"]}


THREADS_CP_NOTE = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."  # 12/9 사장님: 쿠팡이 제시한 문구 그대로 (블로그와 같은 문구)


def threads_coupang(site, d, post, texts):
    """12/7 사장님 결정, 12/9 전체 글로 확대: 쿠팡 필수 사이트(우드엔조이) 글의 링크 대댓글(마지막)에
    대가성 문구(첫 줄) + 쿠팡 상품 1개 + 블로그 링크. 본문·댓글에는 링크를 넣지 않아요(노출 보호). 스레드 글자 수 500자 안."""
    # 12/9 사장님: 구매 가이드만이면 2주에 1번꼴이라 너무 적어요 → 쿠팡 상품이 들어간 글이면 종류 상관없이 전부
    need = ((site.get("monetization") or {}).get("coupang") or {}).get("require")
    if not need or not texts or "{LINK}" not in texts[-1]:
        return texts
    try:
        md = (d / "article.md").read_text(encoding="utf-8")
    except OSError:
        return texts
    m = re.search(r"\[([^\]]{2,40})\]\((https://link\.coupang\.com/[^)\s]+)\)", md)
    if not m:
        return texts
    name, url = m.group(1).strip(), m.group(2)
    try:  # 짧은 주소가 되면 짧게
        sys.path.insert(0, str(ROOT / "engine"))
        import coupang
        short = (coupang.deeplink([url]) or {}).get(url)
        url = short or url
    except Exception:  # noqa: BLE001
        pass
    post["_threads_card"] = url  # 12/14: 링크 미리보기 카드는 쿠팡 상품으로 (상품 사진이 보여요)
    last = f"{THREADS_CP_NOTE}\n\n{name} 가격, 후기 보기 👉 {url}\n\n" + texts[-1]
    if len(last.replace("{LINK}", "https://blog.naver.com/cafe_peanut/000000000000")) > 495:
        log("  스레드 쿠팡 링크: 글자 수가 넘쳐서 넣지 않아요")
        return texts
    log(f"  스레드 링크 대댓글에 쿠팡 상품 1개: {name}")
    return texts[:-1] + [last]


def threads_texts(site, post):
    """스레드 전용 글(속보)은 블로그 글이 없어요. 우리 글 주소(link)가 확인되면 그대로 올리고,
    없으면 링크가 들어간 댓글만 빼고 올려요. (12/17: 속보 한 편이 블로그 주소를 기다리며 12/10부터 뒤의 글을 전부 막았어요)"""
    import checks
    texts = [checks.drop_score(t) if i == 0 else t for i, t in enumerate(post["threads"]["posts"])]
    if "blog" in (post.get("platforms") or []):
        return texts
    link, home = (post.get("link") or "").strip(), (site.get("url") or "").rstrip("/")
    if home and link.startswith(home + "/") and link.rstrip("/") != home:
        import sources
        if sources.alive(link):
            return texts
    out = [t for i, t in enumerate(texts) if i == 0 or "{LINK}" not in t]
    out[0] = out[0].replace("{LINK}", "").rstrip()
    if len(out) < len(texts):
        log("  연결할 블로그 글이 없어서 링크 댓글은 빼고 올려요")
    return out


def publish_threads(site, d, post, dry):
    """본문 → 댓글 → 대댓글. 중간에 실패해도 올린 것까지 기록해서, 다음 실행 때 본문을 또 올리지 않고 이어서 올려요."""
    tok = "DRY" if dry else secret(site["threads"]["token_secret"])
    link = link_for(site, post)
    prog = post.setdefault("threads_progress", {"ids": []})
    ids = list(prog.get("ids") or [])
    reply_to = ids[-1] if ids else None
    texts = threads_coupang(site, d, post, threads_texts(site, post))
    for i, text in enumerate(texts):
        if i < len(ids):
            continue
        is_link = i == len(texts) - 1 and i > 0 and "{LINK}" in text
        if is_link and site.get("poll") and post.get("poll_id"):
            # 12/20 사장님: 스레드에 투표 링크 → 데이터도 쌓이고 유입도 늘게
            link = link.split("#")[0] + "#vote"
            text = f"{post.get('poll_statement', '')}\n찬성? 반대? 투표하면 다른 사람들 생각도 바로 보여 👉 {{LINK}}"
        data = {"text": text.replace("{LINK}", link), "access_token": tok, "media_type": "TEXT"}  # 글만 (사장님 지시)
        if is_link and ids:
            # 12/14 사장님: 링크 대댓글(댓글의 댓글, 3번째 칸)은 조회 0~9, 클릭 0 → 본문에 바로 단 댓글로 올리고 미리보기 카드를 붙여요
            reply_to = ids[0]
            data["link_attachment"] = post.get("_threads_card") or link
        if reply_to:
            data["reply_to_id"] = reply_to
        tag = re.sub(r"[.&#]", "", str((post["threads"].get("topic_tag") or ""))).strip()[:50]
        if i == 0 and tag:
            data["topic_tag"] = tag  # 주제 태그 1개 (본문에만)
        if i == 0 and not dry:
            import threads_extra
            old = threads_extra.already_posted(tok, data["text"])
            if old:  # 12/31: 기록이 안 남은 채 다시 돌면 본문이 두 번 올라가요 → 있는 글에 이어서 달아요
                log(f"  같은 본문이 이미 있어요({old}) → 다시 올리지 않고 댓글부터 이어요")
                ids.append(old)
                reply_to = old
                prog["ids"] = ids
                save_json(d / "post.json", post)
                continue
        try:
            try:
                c = _post(dry, f"{TH}/me/threads", data)
            except Exception as e:  # 태그나 미리보기 카드 때문에 거절되면 빼고 한 번 더
                if "topic_tag" not in data and "link_attachment" not in data:
                    raise
                if "link_attachment" in data:
                    log(f"  링크 카드 거절됨 → 카드 없이 올려요: {str(e)[:120]}")
                    data.pop("link_attachment")
                else:
                    log(f"  주제 태그 '{tag}' 거절됨 → 태그 없이 올려요: {str(e)[:120]}")
                    data.pop("topic_tag")
                c = _post(dry, f"{TH}/me/threads", data)
            _wait(dry, TH, c["id"], tok, "status")
            p = _post(dry, f"{TH}/me/threads_publish", {"creation_id": c["id"], "access_token": tok})
        except Exception as e:
            if not dry:
                prog["ids"] = ids
                prog["error"] = str(e)[:300]
                save_json(d / "post.json", post)
                if "permission" in str(e) and ids:
                    raise RuntimeError(f"스레드 본문은 올라갔는데 댓글 권한이 없어요(토큰을 댓글 권한까지 넣어 다시 받아야 해요): {e}")
            raise
        ids.append(p["id"])
        reply_to = p["id"]
        if not dry:
            prog["ids"] = ids
            save_json(d / "post.json", post)
    post.pop("threads_progress", None)
    return {"threads": ids}


INFO_NOTE = "※ 이 글의 표와 그림은 공개 자료를 모아 AI로 만든 이미지예요."
AI_NOTE = "※ 이 글의 사진은 이해를 돕기 위해 AI로 만든 이미지예요. 실제 인물·장소가 아니에요."


COUPANG_NOTE = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."


def with_coupang_note(md):
    """마지막 안전장치: 쿠팡 링크가 있는데 대가성 문구가 없으면 글 맨 위에 넣어요 (공정위 지침: 본문 첫 부분)"""
    if "link.coupang.com" in md and "쿠팡 파트너스 활동" not in md:
        print("  쿠팡 대가성 문구가 빠져 있어서 맨 위에 넣었어요")
        return COUPANG_NOTE + "\n\n" + md
    return md


def with_ai_note(d, post, md):
    """AI로 만든 사진이 한 장이라도 들어가면 글 끝에 안내 한 줄 (사장님 원칙: AI 이미지는 고지)
    모든 블로그 업로드가 이 함수를 거치므로 쿠팡 대가성 문구 점검도 여기서 해요"""
    md = with_coupang_note(md)
    real = set(post.get("real_photos") or [])
    used = [f for f in ["hero.jpg"] + [f"photo{n}.jpg" for n in re.findall(r"\[\[photo:(\d+)\]\]", md)] if (d / f).exists() and f not in real]
    if not used or "AI로 만든" in md:
        return md
    return md.rstrip() + "\n\n" + (INFO_NOTE if post.get("info_image") else AI_NOTE) + "\n"


def missing_images(site, d, post, md=None):
    """글에 들어가야 하는데 파일이 없는 이미지 (대표사진, [[photo:N]])"""
    md = md if md is not None else ((d / "article.md").read_text(encoding="utf-8") if (d / "article.md").exists() else "")
    out = []
    if post.get("hero_prompt") and not (d / "hero.jpg").exists() and ((site.get("images") or {}).get("hero") or {}).get("provider", "gemini") != "none":
        out.append("대표사진")
    for n in sorted(set(re.findall(r"\[\[photo:(\d+)\]\]", md))):
        if not (d / f"photo{n}.jpg").exists():
            out.append(f"사진 {n}")
    return out


def fill_missing_images(site, d, post):
    """만들 때 이미지가 실패한 글(예: 이미지 크레딧 소진)은 올리기 직전에 한 번 더 만들어요"""
    miss = missing_images(site, d, post)
    if not miss:
        return
    log(f"  빠진 이미지 {', '.join(miss)} → 지금 다시 만들어요")
    import generate
    res = {"hero_prompt": post.get("hero_prompt"), "thumb_text": post.get("thumb_text"),
           "photo_prompts": [{"id": int(re.sub(r"\D", "", p["file"]) or 0), "prompt": p.get("prompt", ""), "alt": p.get("alt", "")}
                             for p in post.get("photos") or [] if p.get("prompt")]}
    generate.make_images(site, res, d)
    left = missing_images(site, d, post)
    if left:
        log(f"  ::warning::이미지 {', '.join(left)} 를 끝내 못 만들었어요 (글은 이미지 없이 올라가요)")


def threads_retry(d, post):
    """못 올린 글 표시. scheduler 가 이 글을 맨 뒤로 보내서 다른 글이 막히지 않게 해요"""
    if not TEST and not post.get("threads_retry"):
        post["threads_retry"] = now_kst().isoformat(timespec="minutes")
        save_json(d / "post.json", post)


def publish(d, platform, dry=False):
    d = Path(d).resolve()
    post = load_json(d / "post.json")
    site = load_site(post["site"])
    import usage
    usage.SITE = post["site"]
    pub = post.setdefault("published", {})
    # 12/7: 발행된 글을 '다시 만들기'로 보강해 승인하면(revise_request) 블로그는 같은 글을 고쳐 올려요 (FORCE 와 같게)
    revise = platform == "blog" and post.get("revise_request") and not post["revise_request"].get("done") and pub.get("blog")
    if revise and not dry:
        os.environ["FORCE"] = "1"
    if pub.get(platform) and not dry and not os.environ.get("FORCE"):
        log("이미 올라갔어요")
        return
    log(f"[{site['name']}] {post['title']} → {platform}")
    if platform == "blog" and not dry:
        fill_missing_images(site, d, post)
    if platform == "blog":
        kind = site["blog"]["platform"]
        if kind == "wordpress":
            res = publish_wordpress(site, d, post, dry)
        elif kind == "naver":
            res = publish_naver(site, d, post, dry)
        elif kind == "appblog":
            res = publish_appblog(site, d, post, dry)
        elif kind == "static":
            res = publish_static(site, d, post, dry)
        else:
            raise SystemExit(f"블로그 종류 {kind} 는 아직 이 엔진에서 올리지 않아요")
    elif platform == "instagram":
        res = publish_instagram(site, d, post, dry)
    elif platform == "threads":
        # 12/9 사장님: 스레드에 거는 블로그 링크는 검증해서 그 글의 주소로만 (블로그 첫 화면 링크 금지)
        # 12/17: 블로그가 없는 스레드 전용 글(속보)은 이 검사를 하지 않아요 (threads_texts 가 링크 댓글만 빼요)
        if not dry and "blog" in (post.get("platforms") or []) and not post_link_ok(site, d, post):
            log("  ::warning::블로그 글 주소를 아직 확인 못 해서 스레드는 다음 차례에 올려요 (그동안 뒤의 글 먼저)")
            threads_retry(d, post)
            return
        try:
            res = publish_threads(site, d, post, dry)
        except Exception:
            if not dry:
                threads_retry(d, post)
            raise
        post.pop("threads_retry", None)
    else:
        raise SystemExit(f"알 수 없는 플랫폼 {platform}")
    if dry:
        log("미리보기 끝")
        return
    if TEST:
        log(f"시험 업로드 끝 (기록하지 않음): {res}")
        return
    first_at = pub.get(f"{platform}_at")
    pub.update(res)
    if first_at and os.environ.get("FORCE"):  # 다시 올리기: 처음 올린 날짜는 그대로 두고 고친 시각만 따로
        pub[f"{platform}_updated_at"] = now_kst().isoformat(timespec="seconds")
    else:
        pub[f"{platform}_at"] = now_kst().isoformat(timespec="seconds")
    if platform == "blog" and res.get("blog_url"):
        indexnow(site, [res["blog_url"]])
    if revise:
        post["revise_request"]["done"] = now_kst().isoformat(timespec="minutes")
    from common import active_platforms
    if all(pub.get(p) for p in active_platforms(site, post)):
        post["status"] = "published"
    save_json(d / "post.json", post)
    log(f"완료: {res}")


def indexnow(site, urls):
    """새 글 주소를 IndexNow로 알려요 (네이버, 빙 등 참여 검색엔진이 함께 받음. 구글은 참여 안 함).
    사이트 설정 indexnow_key 가 있고, 사이트 루트에 <키>.txt 파일이 올라가 있어야 해요."""
    key = site.get("indexnow_key")
    if not key or not urls:
        return
    from urllib.parse import urlparse
    host = urlparse(urls[0]).netloc
    try:
        import requests
        r = requests.post("https://api.indexnow.org/indexnow", timeout=30,
                          json={"host": host, "key": key, "keyLocation": f"https://{host}/{key}.txt", "urlList": urls})
        log(f"  IndexNow 알림 {len(urls)}건: {r.status_code}")
    except Exception as e:  # noqa: BLE001
        log(f"  IndexNow 알림 실패(글 발행에는 영향 없음): {e}")


TEST = "--test" in sys.argv  # 네이버 비공개 시험: 제목 앞 [시험], 기록 안 남김

if __name__ == "__main__":
    try:
        publish(sys.argv[1], sys.argv[2], "--dry-run" in sys.argv)
    except RuntimeError as e:
        # 토큰 권한 문제는 사장님이 토큰을 다시 받아야 풀려요. 30분마다 실패 메일이 가지 않게 경고만 남기고 넘어가요
        if "댓글 권한" in str(e):
            print(f"::warning::{e}")
            sys.exit(0)
        raise
