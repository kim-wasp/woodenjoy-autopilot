"""스레드 댓글 자동 답글: 우리 글에 달린 댓글에 1시간 안에 반말로 짧게 답해요 (2026-11-29 사장님 결정, 팔로워 늘리기).

왜: 스레드는 대화가 이어지는 글을 더 멀리 퍼뜨려요. 댓글 단 사람에게 답이 오면 그 사람이 다시 들어오고, 팔로우로 이어지기 쉬워요.

- 대상: site.json threads.enabled 이고 threads.auto_reply 가 false 가 아닌 사이트
- 범위: 최근 48시간 안에 올린 우리 글의 댓글 중, 우리가 아직 답하지 않은 다른 사람 댓글
- 한 번에 사이트당 최대 12개. 한 글에서 같은 사람에게는 답글 2번까지(그 뒤 댓글은 건너뜀). 욕설·광고·스하리 요청만 있는 댓글 등은 답하지 않고 건너뜀(모델이 skip 판단)
- 기록: status/threads_replied.json (답한 댓글 id, 건너뛴 id)
- 모델: Sonnet (짧은 답글이라 Opus 불필요)

사용:
  python3 engine/threads_reply.py            답글 달기
  python3 engine/threads_reply.py --dry-run  달 답글만 출력
"""
import json
import random
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT, load_json, load_site, log, now_kst, save_json, secret, site_ids  # noqa: E402
import llm  # noqa: E402
import shari_text  # noqa: E402

TH = "https://graph.threads.net/v1.0"
STATE = ROOT / "status" / "threads_replied.json"
MAX_PER_SITE = 12
MAX_PER_USER = 2  # 한 글에서 같은 사람에게 다는 답글 최대 횟수
WINDOW_H = 48

GUIDE = """너는 이 스레드 계정 주인이야. 우리 글에 달린 댓글에 답글을 달아.
규칙:
- 친구한테 말하듯 친근한 반말. 1~2문장, 80자 이내. 사람이 폰으로 바로 친 것처럼 자연스럽게.
- 댓글 내용에 맞춰 구체적으로 답해. '좋은 의견 감사해요' 같은 뻔한 말, 같은 문장 반복 금지. 답글끼리도 말투·첫 단어를 다르게.
- 질문이면 아는 범위에서 사실만 짧게 답하고, 모르면 모른다고. 숫자·규격은 우리 글에 있는 것만.
- 공감이면 맞장구 + 가볍게 한 마디 더(경험을 물어보거나 반대편 얘기를 살짝). 대화가 이어지게 끝을 열어 둬.
- 링크, 해시태그, 홍보 문구, '팔로우해 줘' 같은 요청 금지. 이모지는 0~1개.
- 반박 댓글에는 싸우지 말고 인정할 건 인정하고 근거 한 줄. 정치 계정이면 어느 정당·정치인 편도 들지 않아.
- 답하지 말아야 할 댓글은 skip: 욕설·혐오·성적인 말, 광고·스팸·링크 홍보, '스하리/맞팔해요'만 있는 댓글, 개인정보, 내용 없는 이모지 하나, 답하면 싸움만 커질 댓글.
출력 JSON: {"replies": [{"id": "댓글 id", "text": "답글 또는 빈 문자열", "skip_reason": "건너뛰면 이유, 아니면 빈 문자열"}]}"""


def _get(url, params):
    r = requests.get(url, params=params, timeout=30)
    if r.status_code >= 400:
        raise RuntimeError(f"{r.status_code} {r.text[:200]}")
    return r.json()


def _ts(s):
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S%z")
    except Exception:  # noqa: BLE001
        return None


def pending_comments(tok, done, capped=None):
    """최근 우리 글(본문)마다 대화를 읽어, 우리가 아직 답하지 않은 남의 댓글을 모아요.
    같은 사람과 이미 MAX_PER_USER 번 주고받은 댓글 id 는 capped 에 담아요(답하지 않음)"""
    capped = [] if capped is None else capped
    since = datetime.now(timezone.utc) - timedelta(hours=WINDOW_H)
    me = _get(f"{TH}/me", {"fields": "id,username", "access_token": tok})
    posts = _get(f"{TH}/me/threads", {"fields": "id,text,timestamp,is_quote_post", "limit": 25, "access_token": tok}).get("data", [])
    out = []
    for p in posts:
        t = _ts(p.get("timestamp", ""))
        if not t or t < since:
            continue
        try:
            conv = _get(f"{TH}/{p['id']}/conversation", {
                "fields": "id,text,username,timestamp,is_reply_owned_by_me,replied_to,hide_status", "reverse": "false",
                "limit": 100, "access_token": tok}).get("data", [])
        except Exception as e:  # noqa: BLE001
            log(f"  대화 읽기 실패 {p['id']}: {e}")
            continue
        answered = {((c.get("replied_to") or {}).get("id")) for c in conv if c.get("is_reply_owned_by_me")}
        # 같은 사람과 한 글에서 답글은 MAX_PER_USER 번까지 (2026-12-01 사장님 결정: 자동 답글끼리 끝없이 주고받던 일 막기)
        who = {c["id"]: c.get("username", "") for c in conv}
        talked = {}
        for c in conv:
            if c.get("is_reply_owned_by_me"):
                u = who.get((c.get("replied_to") or {}).get("id"), "")
                if u:
                    talked[u] = talked.get(u, 0) + 1
        for c in conv:
            if c.get("is_reply_owned_by_me") or c.get("username") == me.get("username"):
                continue
            if c["id"] in done or c["id"] in answered or (c.get("hide_status") or "").upper() in ("HIDDEN", "COVERED"):
                continue
            if not (c.get("text") or "").strip():
                continue
            u = c.get("username", "")
            if talked.get(u, 0) >= MAX_PER_USER:
                capped.append(c["id"])
                continue
            talked[u] = talked.get(u, 0) + 1  # 이번에 같은 사람 댓글이 여러 개여도 한도까지만
            out.append({"id": c["id"], "post_id": p["id"], "post": (p.get("text") or "")[:400], "comment": c["text"][:400],
                        "user": c.get("username", "")})
    return out


def write_replies(site, items):
    prof = f"계정: @{site['threads'].get('handle')} ({site.get('name')}) / 주제: {site.get('topic', '')} / 말투: {site.get('tone', '')}"
    rows = "\n".join(f"- id {x['id']}\n  우리 글: {x['post']}\n  댓글(@{x['user']}): {x['comment']}" for x in items)
    res = llm.ask_json(GUIDE, f"[계정]\n{prof}\n\n[답할 댓글]\n{rows}", model=(site.get("llm") or {}).get("helper_model", "claude-sonnet-5-5"),
                       web_search=False, max_tokens=3000, mock_name="threads_reply")
    return {str(r.get("id")): r for r in res.get("replies") or []}


def post_reply(tok, reply_to, text):
    c = requests.post(f"{TH}/me/threads", data={"media_type": "TEXT", "text": text, "reply_to_id": reply_to, "access_token": tok}, timeout=30)
    if c.status_code >= 400:
        raise RuntimeError(f"{c.status_code} {c.text[:200]}")
    cid = c.json()["id"]
    for _ in range(10):  # 공식 안내: 만든 뒤 잠시 기다렸다 올리기
        time.sleep(3)
        s = requests.get(f"{TH}/{cid}", params={"fields": "status", "access_token": tok}, timeout=30).json()
        if s.get("status") in ("FINISHED", None):
            break
    p = requests.post(f"{TH}/me/threads_publish", data={"creation_id": cid, "access_token": tok}, timeout=30)
    if p.status_code >= 400:
        raise RuntimeError(f"{p.status_code} {p.text[:200]}")
    return p.json()["id"]


# 12/14 전까지 쓰던 고정 답글(지금은 engine/shari_text.reply_text 가 조합해요)
SHARI_REPLIES = ["반하리 갈게! 고마워", "오 와줘서 고마워, 반하리 바로 갈게", "스하리 고마워! 나도 갈게", "반하리 간다 ㅎㅎ 자주 보자",
                 "고마워! 반하리 꼭 갈게", "와줘서 반가워, 반하리 갈게!"]


def main(dry=False):
    st = load_json(STATE, {}) or {}
    total = 0
    for sid in site_ids():
        site = load_site(sid)
        th = site.get("threads") or {}
        if not site.get("enabled") or not th.get("enabled") or th.get("auto_reply") is False:
            continue
        rec = st.setdefault(sid, {"replied": {}, "skipped": {}})
        done = set(rec["replied"]) | set(rec["skipped"])
        try:
            tok = secret(th["token_secret"])
            capped = []
            items = pending_comments(tok, done, capped)[:MAX_PER_SITE]
        except Exception as e:  # noqa: BLE001
            log(f"[{sid}] 댓글 읽기 실패: {e}")
            continue
        if capped:
            log(f"[{sid}] 같은 사람과 {MAX_PER_USER}번 주고받아 답 안 함 {len(capped)}개")
            if not dry:
                for cid in capped:
                    rec["skipped"][cid] = {"at": now_kst().isoformat(timespec="minutes"), "why": f"같은 사람 {MAX_PER_USER}번 한도"}
        if not items:
            log(f"[{sid}] 새 댓글 없음")
            continue
        # 스하리 모집 글(engine/threads_shari.py)에 달린 댓글: Claude 없이 '반하리 갈게' 답글 + 반하리 명단 (2026-11-30)
        # '완료'가 아니라 '갈게'로 써요. 실제 반하리는 시시비비는 밤 자동 작업, 나머지는 사장님이 명단 보고 해요
        shari_ids = {str(h.get("id")) for h in ((load_json(ROOT / "status" / "threads_shari.json", {}) or {}).get(sid) or {}).get("history", [])}
        sh = [x for x in items if str(x["post_id"]) in shari_ids]
        items = [x for x in items if str(x["post_id"]) not in shari_ids]
        if sh and not (site.get("threads_shari") or {}).get("enabled"):
            # 12/30 품앗이 중단: '반하리 갈게'라고 답하고 안 가면 거짓말이라 답하지 않아요
            for x in sh:
                rec["skipped"][x["id"]] = {"at": now_kst().isoformat(timespec="minutes"), "why": "품앗이 중단"}
            sh = []
        for k, x in enumerate(sh):
            # 12/14: 고정 6문구 돌려쓰기 → 조합, 최근 40개 답글과 똑같지 않게
            recent = [v.get("text") for v in list(rec["replied"].values())[-40:] if v.get("shari")]
            text = shari_text.reply_text(sid, x["id"], recent)
            rec.setdefault("follow_back", {})[x["user"]] = now_kst().isoformat(timespec="minutes")
            if dry:
                log(f"  [시험] 스하리 댓글 @{x['user']} → {text}")
                continue
            try:
                rid = post_reply(tok, x["id"], text)
                rec["replied"][x["id"]] = {"at": now_kst().isoformat(timespec="minutes"), "reply": rid, "text": text, "shari": True}
                total += 1
                time.sleep(random.uniform(8, 30))  # 일정한 간격으로 답하지 않게
            except Exception as e:  # noqa: BLE001
                log(f"  스하리 답글 실패 @{x['user']}: {e}")
        if not items:
            continue
        log(f"[{sid}] 답할 댓글 {len(items)}개")
        plan = write_replies(site, items)
        for x in items:
            r = plan.get(x["id"]) or {}
            text = (r.get("text") or "").strip()
            if not text:
                why = (r.get("skip_reason") or "답 없음")[:80]
                rec["skipped"][x["id"]] = {"at": now_kst().isoformat(timespec="minutes"), "why": why}
                if any(w in (why + x["comment"]) for w in ("스하리", "맞팔", "반하리", "스팔")):
                    # 답글로 '반하리 갈게'라고 하고 실제로 안 하면 거짓말이 돼요 → 사장님이 직접 맞팔할 목록에만 남겨요
                    rec.setdefault("follow_back", {})[x["user"]] = now_kst().isoformat(timespec="minutes")
                log(f"  건너뜀 @{x['user']}: {x['comment'][:40]} ({r.get('skip_reason', '')})")
                continue
            if dry:
                log(f"  [시험] @{x['user']}: {x['comment'][:40]} → {text}")
                continue
            try:
                rid = post_reply(tok, x["id"], text[:480])
                rec["replied"][x["id"]] = {"at": now_kst().isoformat(timespec="minutes"), "reply": rid, "text": text[:120]}
                total += 1
                log(f"  답글 @{x['user']}: {x['comment'][:40]} → {text}")
                time.sleep(4)
            except Exception as e:  # noqa: BLE001
                log(f"  답글 실패 {x['id']}: {e}")
        # 기록이 너무 커지지 않게 최근 500개만
        for k in ("replied", "skipped"):
            rec[k] = dict(sorted(rec[k].items(), key=lambda kv: kv[1].get("at", ""))[-500:])
    if not dry:
        st["updated"] = now_kst().isoformat(timespec="minutes")
        save_json(STATE, st)
    log(f"답글 {total}개 달았어요")


if __name__ == "__main__":
    main(dry="--dry-run" in sys.argv)
