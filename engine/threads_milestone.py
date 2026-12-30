"""스레드 팔로워 약속 글 (2026-12-30 사장님 결정).

12/28 우드엔조이 모집 글에 '300명 채우면 셀프 수리 질문 제일 많이 나온 거 골라서 풀어 볼게'라는 약속이 자동으로 들어갔어요.
약속을 지키려고, 팔로워가 정한 숫자를 넘으면 미리 써 둔 글(본문 + 정보 댓글)을 한 번 올려요.

- 글은 status/threads_milestone.json 에 계정별로 미리 써 둬요. approved 가 true 인 것만 올려요(사장님 확인 후 true)
- 팔로워 수는 Threads API(threads_insights followers_count)로 확인해요. 모르면 올리지 않아요
- 한 번 올린 글은 posted_id 를 적고 다시 올리지 않아요
- 올리면 휴대폰(ntfy)으로 알려요

사용: python3 engine/threads_milestone.py due [--dry-run]
"""
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT, load_json, load_site, log, now_kst, save_json, secret  # noqa: E402
from threads_extra import _publish, already_posted  # noqa: E402
from threads_shari import followers  # noqa: E402

STATE = ROOT / "status" / "threads_milestone.json"


def _notify(title, msg):
    topic = (os.environ.get("NTFY_TOPIC") or "").strip()
    if not topic:
        return
    body = json.dumps({"topic": topic, "title": title[:80], "message": msg[:500], "tags": ["tada"]}, ensure_ascii=False).encode()
    try:
        urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/", data=body, headers={"Content-Type": "application/json"}), timeout=20)
    except Exception as e:  # noqa: BLE001
        log(f"알림 실패 {e}")


def due(dry=False):
    st = load_json(STATE, {}) or {}
    changed = False
    for sid, items in st.items():
        if sid.startswith("_"):
            continue
        site = load_site(sid)
        th = site.get("threads") or {}
        todo = [m for m in items if m.get("approved") and not m.get("posted_id")]
        if not todo or not th.get("token_secret"):
            continue
        try:
            tok = secret(th["token_secret"])
        except Exception as e:  # noqa: BLE001
            log(f"[{sid}] 토큰 없음: {e}")
            continue
        n = followers(tok)
        if n is None:
            log(f"[{sid}] 팔로워 수를 몰라서 약속 글은 기다려요")
            continue
        for m in todo:
            target = m.get("followers", 0)
            if n < target:
                log(f"[{sid}] 팔로워 {n}명, {target}명 되면 약속 글을 올려요")
                continue
            if dry:
                log(f"[{sid}] [시험] 팔로워 {n}명이라 약속 글을 올릴 차례: {m['text'][:40]!r}")
                continue
            try:
                pid = already_posted(tok, m["text"]) or _publish(tok, m["text"], tag=m.get("tag"))
                m["posted_id"], m["posted_at"], m["posted_followers"] = pid, now_kst().strftime("%Y-%m-%dT%H:%M+09:00"), n
                changed = True
                save_json(STATE, st)  # 댓글에서 멈춰도 본문을 또 올리지 않게 바로 기록해요
                log(f"[{sid}] 약속 글 올림 {pid} (팔로워 {n})")
                last = pid
                for c in m.get("comments", []):
                    time.sleep(8)
                    last = _publish(tok, c, reply_to=pid)
                    m.setdefault("comment_ids", []).append(last)
                _notify(f"{sid} 팔로워 {target}명 약속 글 올림", f"팔로워 {n}명이 돼서 약속한 글을 올렸어요. {m['text'][:80]}")
            except Exception as e:  # noqa: BLE001
                log(f"[{sid}] ::warning::약속 글 실패: {e}")
    if changed:
        save_json(STATE, st)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "due":
        due("--dry-run" in sys.argv)
    else:
        print(__doc__)
