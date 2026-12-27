"""스하리 모집 글 (2026-11-30 사장님 결정, 팔로워 늘리기). Claude 를 쓰지 않아요.

- 계정마다 정한 요일 저녁(19:00~21:40 사이 날마다 다른 시각)에 스하리 모집 글을 1개 올려요. 문구는 engine/shari_text.py 가 조합(중복 없음), 주제 태그도 달아요
- 그 글에 달린 스하리 댓글은 threads_reply 가 답글 없이 반하리 명단(status/threads_replied.json follow_back)에 모아요
- 사장님이 관리화면 '네이버 키우기' 아래 반하리 명단을 보고 앱에서 직접 팔로우·하트를 눌러요 (API로는 팔로우·하트 불가)
- 팔로워가 threads_shari.until_followers(기본 1000)를 넘으면 자동으로 멈춰요 (계속하면 저품질 위험)
- 12/17 사장님: 최근 48시간 안에 올라간 내용 글(블로그 연결, 속보, 수다, 투표)이 없으면 모집 글을 쉬어요. 밤 스하리 작업도 같은 기준(content-ok)
- 기록: status/threads_shari.json

사용: python3 engine/threads_shari.py due [--dry-run]
      python3 engine/threads_shari.py content-ok <사이트>   내용 글이 있으면 ok, 없으면 rest
"""
import os
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
from datetime import datetime, timedelta  # noqa: E402

from common import KST, ROOT, load_json, load_site, log, now_kst, post_dirs, save_json, secret, site_ids  # noqa: E402
from threads_extra import TH, _publish  # noqa: E402

STATE = ROOT / "status" / "threads_shari.json"

import shari_text  # noqa: E402


def followers(tok):
    r = requests.get(f"{TH}/me/threads_insights", params={"metric": "followers_count", "access_token": tok}, timeout=30).json()
    try:
        return r["data"][0]["total_value"]["value"]
    except (KeyError, IndexError, TypeError):
        return None  # 권한이 없는 계정은 모르는 걸로 두고 계속 올려요


CONTENT_HOURS = 48


def last_content_at(sid):
    """그 계정 스레드에 마지막으로 올라간 내용 글 시각 (스하리 모집 글은 빼고). 없으면 None"""
    ats = [((load_json(d / "post.json", {}) or {}).get("published") or {}).get("threads_at") for d in post_dirs(sid)]
    extra = (load_json(ROOT / "status/threads_extra.json", {}) or {}).get(sid) or {}
    polls = (load_json(ROOT / "status/threads_polls.json", {}) or {}).get(sid) or {}
    ats += [h.get("at") for h in extra.get("history", [])] + [h.get("at") for h in polls.get("posted", [])]
    times = [datetime.fromisoformat(a) for a in ats if a]
    times = [t if t.tzinfo else t.replace(tzinfo=KST) for t in times]
    return max(times).astimezone(KST) if times else None


def content_ok(sid):
    at = last_content_at(sid)
    return bool(at) and now_kst() - at <= timedelta(hours=CONTENT_HOURS), at


def due(dry=False):
    st = load_json(STATE, {}) or {}
    now = now_kst()
    today = now.strftime("%Y-%m-%d")
    for sid in site_ids():
        site = load_site(sid)
        cfg = site.get("threads_shari") or {}
        th = site.get("threads") or {}
        if not cfg.get("enabled") or not th.get("token_secret") or sid not in shari_text.HOOKS:
            continue
        if now.weekday() not in cfg.get("weekdays", [0, 3]):
            continue
        # 12/14: 매일 같은 시각에 올리지 않게, 그날 시각을 19:00~21:40 사이에서 정해요(같은 날은 같은 시각)
        hh, mm = shari_text.post_time(sid, today)
        if (now.hour, now.minute) < (hh, mm):  # 그날 늦게라도 (23시까지) 한 번은 올려요
            continue
        rec = st.setdefault(sid, {"history": []})
        if any(h.get("date") == today for h in rec["history"]):
            continue
        ok, at = content_ok(sid)
        if not ok:
            log(f"[{sid}] ::warning::최근 {CONTENT_HOURS}시간 안에 내용 글이 없어서 스하리 모집 글을 쉬어요 (마지막 {at:%m/%d %H:%M})" if at
                else f"[{sid}] ::warning::내용 글이 없어서 스하리 모집 글을 쉬어요")
            continue
        try:
            tok = secret(th["token_secret"])
        except Exception as e:  # noqa: BLE001
            log(f"[{sid}] 토큰 없음: {e}")
            continue
        n = followers(tok)
        if n is not None and n >= cfg.get("until_followers", 1000):
            log(f"[{sid}] 팔로워 {n}명이라 스하리 글은 멈춰요")
            continue
        # 12/14: 고정 4문구 돌려쓰기 → 조각 조합, 한 번 쓴 문구는 다시 안 써요. 예전 고정 문구도 피해요
        used = shari_text.OLD_TEXTS.get(sid, []) + [h.get("text") for h in rec["history"] if h.get("text")]
        # 12/27 사장님: 맨날 하던 얘기 말고 새 얘기 → 매번 새 소재(날짜, 최근 글 주제, 팔로워 숫자, 갈리는 질문)로 새로 써요
        titles = []
        for d in reversed(post_dirs(sid)[-15:]):
            pj = load_json(d / "post.json", {}) or {}
            if (pj.get("published") or {}) and pj.get("title"):
                titles.append(pj.get("poll_statement") or pj["title"])
        kind = None
        text = None
        if not dry and not os.environ.get("MOCK_LLM"):
            text, kind = shari_text.fresh_post(sid, today, used, [h.get("kind") for h in rec["history"] if h.get("kind")], n, titles,
                                               (site.get("llm") or {}).get("model"))
        if not text:
            text = shari_text.post_text(sid, today, used, used[-5:])
            kind = "pieces"
        tag = shari_text.topic_tag(sid, today)
        if not text:
            log(f"[{sid}] 새 문구를 못 만들어 건너뜀")
            continue
        if dry:
            log(f"[{sid}] [시험] {hh:02d}:{mm:02d} #{tag} {text!r}")
            continue
        try:
            pid = _publish(tok, text, tag=tag)
            rec["history"].append({"date": today, "id": pid, "followers": n, "text": text, "tag": tag, "kind": kind})
            log(f"[{sid}] 스하리 글 올림 {pid} (팔로워 {n})")
        except Exception as e:  # noqa: BLE001
            log(f"[{sid}] 스하리 글 실패: {e}")
    if not dry:
        save_json(STATE, st)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "due":
        due("--dry-run" in sys.argv)
    elif len(sys.argv) > 2 and sys.argv[1] == "content-ok":
        ok, at = content_ok(sys.argv[2])
        print("ok" if ok else "rest", f"마지막 내용 글 {at:%Y-%m-%d %H:%M}" if at else "내용 글 없음")
    else:
        print(__doc__)
