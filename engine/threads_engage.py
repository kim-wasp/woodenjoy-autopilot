"""스레드 댓글 후보 (12/13, 메타 앱 검수 threads_keyword_search 용).

하는 일
- 하루 한 번(10시 넘어) 사이트 키워드로 스레드 최근 글을 찾아 후보 6개와 댓글 초안을 만들어 둬요
- 관리화면 '키우기 > 스레드 댓글 후보' 에서 사장님이 고치고 [이 댓글 달기] 누른 것만 다음 차례에 달아요
- 사장님이 안 누르면 아무것도 안 올라가요 (자동 댓글 없음)
- 검수 전이라 권한이 없으면(code 10) 오류만 적어 두고 넘어가요

설정: sites/<id>/site.json "threads_engage": {"enabled": true, "keywords": ["원목가구", ...], "include_self": true}
  include_self: 검수 녹화용 시험 모드. 승인 전 개발 모드에선 검색이 내 글만 나와서, 녹화 때만 내 글도 후보로 보여요 (승인 뒤 끄기)
  관리화면 [지금 다시 찾기] 를 누르면 다음 차례(20분 안)에 다시 찾아요
기록: status/threads_engage.json

사용:
  python3 engine/threads_engage.py due            찾을 차례면 찾고, 승인된 댓글 달기
  python3 engine/threads_engage.py due --dry-run  찾기만 하고 출력
"""
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT, load_json, load_site, log, now_kst, save_json, secret, site_ids  # noqa: E402
import llm  # noqa: E402
from threads_extra import _publish  # noqa: E402

TH = "https://graph.threads.net/v1.0"
STATE = ROOT / "status" / "threads_engage.json"
PER_DAY = 6
KEEP = 40

SYS = """사장님(원목가구 15년, 셀프 집수리 블로그 운영) 계정으로 남의 스레드 글에 달 댓글 초안을 써요.
- 반말, 1~2문장, 60자 안팎. 그 글 내용에 딱 맞는 공감이나 질문 하나
- 링크, 홍보, 내 계정 소개, 해시태그, 이모지 금지
- 사장님이 겪은 일처럼 지어내지 않기. 아는 사실이면 짧게 한 줄 도움말은 괜찮아요
- 글이 광고, 정치, 다툼, 개인 신상 이야기면 skip: true
JSON 으로만: {"items":[{"id":"...","skip":false,"draft":"..."}]}"""


def search(tok, q):
    r = requests.get(f"{TH}/keyword_search", params={"q": q, "search_type": "RECENT",
                     "fields": "id,text,username,permalink,timestamp", "access_token": tok}, timeout=30)
    if r.status_code >= 400:
        raise RuntimeError(f"{r.status_code} {r.text[:200]}")
    return r.json().get("data", [])


def find(site, st, dry=False):
    cfg = site.get("threads_engage") or {}
    tok = secret(site["threads"]["token_secret"])
    me = (site["threads"].get("handle") or "").lower()
    seen = {x["id"] for x in st.get("items", [])}
    cands, errs = [], []
    for kw in cfg.get("keywords", [])[:5]:
        try:
            for p in search(tok, kw):
                mine = (p.get("username") or "").lower() == me
                if p.get("id") in seen or (mine and not cfg.get("include_self")) or len(p.get("text") or "") < 15:
                    continue
                seen.add(p["id"])
                cands.append({**p, "keyword": kw})
        except Exception as e:  # noqa: BLE001
            errs.append(f"{kw}: {e}")
            if " 10" in str(e) or '"code":10' in str(e):
                break  # 권한 없음: 키워드마다 다시 부를 필요 없어요
    st["searched_at"] = now_kst().strftime("%Y-%m-%d %H:%M")
    st["error"] = "; ".join(errs)[:300] if errs and not cands else ""
    cands = cands[: PER_DAY * 2]
    if not cands:
        return []
    res = llm.ask_json(SYS, "\n\n".join(f"[id {c['id']}] @{c['username']}: {c['text'][:400]}" for c in cands),
                       model="claude-haiku-5-5", max_tokens=3000, mock_name="threads_engage")
    drafts = {str(x.get("id")): x for x in res.get("items", []) if not x.get("skip") and x.get("draft")}
    out = []
    for c in cands:
        d = drafts.get(str(c["id"]))
        if d:
            out.append({"id": c["id"], "username": c.get("username"), "text": (c.get("text") or "")[:400],
                        "permalink": c.get("permalink"), "keyword": c["keyword"], "draft": d["draft"][:300],
                        "status": "후보", "found_at": st["searched_at"]})
        if len(out) >= PER_DAY:
            break
    if dry:
        for o in out:
            print(f"@{o['username']} {o['text'][:60]} → {o['draft']}")
    return out


def post_approved(site, st, dry=False):
    tok = None
    for it in st.get("items", []):
        if it.get("status") != "승인":
            continue
        if dry:
            print("달 댓글:", it.get("reply"))
            continue
        tok = tok or secret(site["threads"]["token_secret"])
        try:
            it["reply_id"] = _publish(tok, it.get("reply") or it["draft"], reply_to=it["id"])
            it["status"] = "달음"
            it["posted_at"] = now_kst().strftime("%Y-%m-%d %H:%M")
            log(f"스레드 댓글 달음 @{it.get('username')}")
            time.sleep(20)
        except Exception as e:  # noqa: BLE001
            it["status"] = "실패"
            it["fail"] = str(e)[:200]


def due(dry=False):
    allst = load_json(STATE, {}) or {}
    for sid in site_ids():
        site = load_site(sid)
        if not site.get("enabled") or not (site.get("threads_engage") or {}).get("enabled"):
            continue
        st = allst.setdefault(sid, {"items": []})
        post_approved(site, st, dry)
        now = now_kst()
        if now.hour >= 10 and not str(st.get("searched_at", "")).startswith(now.strftime("%Y-%m-%d")):
            week = (now - __import__("datetime").timedelta(days=7)).strftime("%Y-%m-%d")
            old = [x for x in st.get("items", []) if str(x.get("found_at", "")) >= week]  # 검수 설명대로 7일 넘은 건 지워요
            st["items"] = (old + find(site, st, dry))[-KEEP:]
    if not dry:
        save_json(STATE, allst)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "due":
        due("--dry-run" in sys.argv)
