"""쿠팡 파트너스 실적 → status/coupang_report.json (2026-11-29)

네이버 유입 → 쿠팡 수익 구조가 실제로 돈이 되는지 보려고 매일 받아요. Claude 를 쓰지 않아요(무료).
- 최근 30일 날짜별 클릭·주문·수수료, 주문 상품 이름
- 클릭한 상품(ctag)이 우리 글에 넣은 상품(링크 주소의 pageKey)과 같으면 어느 글인지 붙여요 (짧은 주소 link.coupang.com/a/.. 는 못 맞춰요)
- 쿠팡 주문은 '링크 클릭 뒤 24시간 안에 산 모든 상품'이라 우리 글 상품이 아닌 것도 잡혀요
"""
import glob
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
import coupang  # noqa: E402

OUT = ROOT / "status/coupang_report.json"


def our_products():
    """우리 글에 넣은 쿠팡 링크의 상품 번호(pageKey) → 글 제목"""
    out = {}
    for f in glob.glob(str(ROOT / "content/*/*/article.md")):
        md = Path(f).read_text(encoding="utf-8")
        p = (json.loads((Path(f).parent / "post.json").read_text(encoding="utf-8")) or {}) if (Path(f).parent / "post.json").exists() else {}
        if not (p.get("published") or {}).get("blog"):
            continue  # 12/31: 올리지 않은 글(보류)에 클릭이 붙어 있었어요
        title = p.get("title", "")
        for pk in re.findall(r"link\.coupang\.com/re/[^)\s]*?pageKey=(\d+)", md):
            out.setdefault(pk, title)
    return out


def main():
    if not coupang.ready():
        print("쿠팡 키 없음 → 건너뜀")
        return
    e = date.today() - timedelta(days=1)
    s = e - timedelta(days=29)
    a, b = s.strftime("%Y%m%d"), e.strftime("%Y%m%d")
    # 집계에서 빼는 것 (사장님 11/29: 그때까지 실적은 집에서 필요한 걸 산 것이라 블로그 성과가 아님)
    cfg = ((json.loads((ROOT / "config/settings.json").read_text(encoding="utf-8")).get("affiliate") or {}).get("coupang") or {})
    until = str(cfg.get("exclude_until", "")).replace("-", "")
    skip_ids = {str(x) for x in cfg.get("exclude_order_ids", [])}
    keep = lambda r: str(r.get("date", "")) > until  # noqa: E731
    com = [r for r in (coupang.report("commission", a, b) or []) if keep(r)]
    orders = [r for r in (coupang.report("orders", a, b) or []) if keep(r) and str(r.get("orderId")) not in skip_ids]
    clicks = [r for r in (coupang.report("clicks", a, b) or []) if keep(r)]
    ours = our_products()
    by_post = {}
    for c in clicks:
        t = ours.get(str(c.get("ctag")))
        if t:
            by_post.setdefault(t, {"clicks": 0, "orders": 0, "commission": 0})["clicks"] += c.get("click", 0)
    for o in orders:
        t = ours.get(str(o.get("productId")))
        if t:
            r = by_post.setdefault(t, {"clicks": 0, "orders": 0, "commission": 0})
            r["orders"] += 1
            r["commission"] += o.get("commission", 0)
    total = {k: sum(x.get(k, 0) for x in com) for k in ("click", "order", "cancel", "commission", "gmv")}
    data = {"updated": date.today().isoformat(), "period": f"{s.isoformat()} ~ {e.isoformat()}", "total_30d": total,
            "daily": [{k: x.get(k) for k in ("date", "click", "order", "cancel", "commission", "gmv")} for x in com],
            "orders": [{"date": o.get("date"), "product": (o.get("productName") or "")[:60], "qty": o.get("quantity"),
                        "commission": o.get("commission"), "ours": bool(ours.get(str(o.get("productId"))))} for o in orders][-40:],
            "by_post": by_post,
            "excluded_until": until,
            "note": "집에서 산 실적은 빼요(settings affiliate.coupang.exclude_until / exclude_order_ids). 주문은 클릭 뒤 24시간 안에 산 모든 상품이라 우리 글 상품이 아닌 것도 있어요(ours=false)."}
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"30일: 클릭 {total['click']}, 주문 {total['order']}, 수수료 {int(total['commission']):,}원, 글별 {len(by_post)}개")


if __name__ == "__main__":
    main()
