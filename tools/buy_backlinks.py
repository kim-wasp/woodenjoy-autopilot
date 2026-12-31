"""예전 정보 글 → 새 구매 가이드로 보내는 한 줄 링크 목록 만들기

구매 가이드(kind == "buy") 글이 네이버에 올라가면, 같은 품목을 다룬 예전 정보 글(올라간 지 2일 넘은 글)을
최대 3개 찾아 status/backlinks.json 에 '확인 대기'로 올려요.
- 처음 한 건은 사장님이 관리화면(네이버 키우기)에서 승인해야 해요
- 한 건이라도 '완료'가 된 뒤에는 site.json backlinks.auto=true 인 사이트는 바로 '승인'으로 올려요
실제로 글을 고치는 건 매일 저녁 Claude 예약 작업이 uplika 로 한 글씩 해요 (사진·서식은 그대로 두고 끝에 한 줄만)
"""
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "status/backlinks.json"
KST = timezone(timedelta(hours=9))
GENERIC = set("추천 비교 고르는 고르기 법 방법 종류 차이 가격 셀프 교체 설치 순위 후기 정리 기준 사는 구매 가이드 집 우리집 diy DIY".split())


def tokens(p):
    kw = p.get("keywords") or {}
    words = [kw.get("main") or ""] + list(kw.get("sub") or [])
    out = set()
    for w in words:
        for t in re.split(r"[\s,/·]+", w):
            t = t.strip()
            if len(t) >= 2 and t not in GENERIC:
                out.add(t)
    return out


def posts(site_id):
    for f in sorted((ROOT / "content" / site_id).glob("*/post.json")):
        try:
            p = json.loads(f.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        pb = p.get("published") or {}
        if pb.get("blog") and pb.get("blog_url"):
            yield f.parent, p


def main():
    data = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"items": []}
    items = data.setdefault("items", [])
    seen = {it["id"] for it in items}
    now = datetime.now(KST)
    added = 0
    for site_dir in sorted((ROOT / "sites").iterdir()):
        site = json.loads((site_dir / "site.json").read_text(encoding="utf-8")) if (site_dir / "site.json").exists() else {}
        cfg = site.get("backlinks") or {}
        if not cfg.get("enabled"):
            continue
        sid = site_dir.name
        all_posts = list(posts(sid))
        buys = [(d, p) for d, p in all_posts if p.get("kind") == "buy"]
        infos = [(d, p) for d, p in all_posts if p.get("kind") != "buy"]
        auto = cfg.get("auto") and any(it.get("status") == "완료" and it.get("site") == sid for it in items)
        for bd, bp in buys:
            bt = tokens(bp)
            scored = []
            for d, p in infos:
                at = (p.get("published") or {}).get("blog_at") or ""
                try:
                    if now - datetime.fromisoformat(at) < timedelta(days=2):
                        continue
                except ValueError:
                    continue
                n = len(bt & tokens(p))
                if n >= cfg.get("min_match", 2):  # 12/31: 한 단어만 겹치면 엉뚱한 글끼리 이어졌어요 (문고리 → 욕실 실리콘)
                    scored.append((n, d, p))
            for n, d, p in sorted(scored, key=lambda x: -x[0])[: cfg.get("per_guide", 3)]:
                iid = f"{d.name}__{bd.name}"
                if iid in seen:
                    continue
                if sum(1 for it in items if it.get("from_dir") == str(d.relative_to(ROOT))) >= cfg.get("per_post", 2):
                    continue  # 한 글에 링크가 몰리면 광고 글처럼 보여요
                items.append({
                    "id": iid, "site": sid,
                    "from_dir": str(d.relative_to(ROOT)), "from_title": p.get("title", ""),
                    "from_url": p["published"]["blog_url"], "from_post_id": p["published"]["blog"],
                    "buy_dir": str(bd.relative_to(ROOT)), "buy_title": bp.get("title", ""), "buy_url": bp["published"]["blog_url"],
                    "line": f"뭘 사야 할지 고민되면 여기 비교해 뒀어요 👉 [{bp.get('title', '')}]({bp['published']['blog_url']})",
                    "match": n, "status": "승인" if auto else "확인 대기",
                    "created": now.isoformat(timespec="minutes"),
                })
                seen.add(iid)
                added += 1
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"구매 가이드 링크 후보 {added}건 추가 (전체 {len(items)}건)")


if __name__ == "__main__":
    main()
