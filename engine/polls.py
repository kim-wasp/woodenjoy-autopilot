"""시시비비 독자 투표 (2026-12-20 사장님: 투표로 데이터 쌓고 스레드 유입 늘리기)

커먼센스와 같은 Supabase 의 cards / responses 표를 써요.
- 카드: id SBB-번호, category '시시비비', track 'NORM' (커먼센스 앱 목록에서는 빠져요)
- 투표: 사이트 글 안에서 익명 로그인 → responses 에 찬성/반대/모르겠음
- 결과: rpc card_results → overall_n(참여 수), overall_pct(찬성 %, 찬성+반대 기준)
"""
import re

import requests

from commonsense import DB

CATEGORY = "시시비비"


def _db(site):
    return DB(site.get("app") or {"supabase_url_secret": "SUPABASE_URL", "supabase_key_secret": "SUPABASE_SERVICE_KEY"})


def next_id(db):
    rows = db.get("cards", {"select": "id", "id": "like.SBB-*", "limit": 5000})
    nums = [int(m.group(1)) for r in rows if (m := re.fullmatch(r"SBB-(\d+)", str(r.get("id"))))]
    return f"SBB-{max(nums + [0]) + 1}"


def create(site, statement):
    """투표 카드를 만들고 id 를 돌려줘요"""
    db = _db(site)
    st = re.sub(r"\s+", " ", str(statement)).strip().strip('"“”')[:80]
    if not st:
        return ""
    for _ in range(3):
        cid = next_id(db)
        try:
            db.insert("cards", {"id": cid, "statement": st, "track": "NORM", "category": CATEGORY, "region_scope": "KR",
                                "locale": "ko-KR", "is_event": False, "status": "draft"})
            return cid
        except RuntimeError as e:
            if "duplicate" not in str(e) and "23505" not in str(e):
                raise
    return ""


def results(site, ids):
    """{id: (참여 수, 찬성 %)}"""
    db = _db(site)
    out = {}
    for cid in ids:
        r = requests.post(f"{db.url}/rpc/card_results", headers=db.h, json={"p_card_id": cid}, timeout=30)
        if r.status_code < 300 and isinstance(r.json(), dict):
            out[cid] = (r.json().get("overall_n") or 0, r.json().get("overall_pct"))
    return out
