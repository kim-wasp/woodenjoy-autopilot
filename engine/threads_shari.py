"""스하리 모집 글 (2026-11-30 사장님 결정, 팔로워 늘리기). Claude 를 쓰지 않아요.

- 계정마다 월·목 저녁(site.json threads_shari.times 기본 20:17)에 '스하리 하면 반하리 갈게' 글을 1개 올려요
- 그 글에 달린 스하리 댓글은 threads_reply 가 답글 없이 반하리 명단(status/threads_replied.json follow_back)에 모아요
- 사장님이 관리화면 '네이버 키우기' 아래 반하리 명단을 보고 앱에서 직접 팔로우·하트를 눌러요 (API로는 팔로우·하트 불가)
- 팔로워가 threads_shari.until_followers(기본 1000)를 넘으면 자동으로 멈춰요 (계속하면 저품질 위험)
- 기록: status/threads_shari.json

사용: python3 engine/threads_shari.py due [--dry-run]
"""
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT, load_json, load_site, log, now_kst, save_json, secret, site_ids  # noqa: E402
from threads_extra import TH, _publish  # noqa: E402

STATE = ROOT / "status" / "threads_shari.json"

# 계정 성격별 문구. 같은 문구가 연달아 나가지 않게 돌려 써요
TEXTS = {
    "woodenjoy": [
        "집 고치는 얘기 좋아하는 사람 모여 봐\n스하리 하면 반하리 바로 갈게\n셀프 수리, 목공 얘기 자주 올릴 거야",
        "오늘도 경첩이랑 싸운 사람 손\n스하리 해 주면 반하리 꼭 갈게\n집 고치다 막히면 댓글로 물어봐도 돼",
        "셀프 인테리어 하는 친구 찾는 중\n스하리 남기면 반하리 갈게\n원목 가구 만드는 사람이라 나무 얘기는 자신 있어",
        "살림하다 고장 난 거 혼자 고쳐 본 사람?\n스하리 하면 반하리 갈게\n다음엔 실패담도 같이 나누자",
    ],
    "infobay": [
        "이거 나만 이상해? 싶은 얘기 같이 할 사람\n스하리 하면 반하리 갈게",
        "회사, 결혼식, 층간소음 얘기에 할 말 많은 사람 모여\n스하리 남기면 반하리 꼭 갈게",
        "갈리는 상식 얘기 매일 올리는 중\n스하리 해 주면 반하리 바로 갈게\n반대 의견도 환영",
        "오늘 하루 제일 어이없던 일 하나씩 적고 가\n스하리 하면 반하리 갈게",
    ],
    "sisibibi": [
        "뉴스 보고 할 말 많은 사람 모여 봐\n스하리 하면 반하리 갈게\n진보든 보수든 다 환영",
        "정치 얘기 싸우지 않고 할 수 있는 사람?\n스하리 남기면 반하리 꼭 갈게",
        "오늘 뉴스 중에 제일 열받은 거 하나 적고 가\n스하리 하면 반하리 갈게",
        "판결, 법안, 정책 얘기 매일 정리하는 중\n스하리 해 주면 반하리 바로 갈게",
    ],
}


def followers(tok):
    r = requests.get(f"{TH}/me/threads_insights", params={"metric": "followers_count", "access_token": tok}, timeout=30).json()
    try:
        return r["data"][0]["total_value"]["value"]
    except (KeyError, IndexError, TypeError):
        return None  # 권한이 없는 계정은 모르는 걸로 두고 계속 올려요


def due(dry=False):
    st = load_json(STATE, {}) or {}
    now = now_kst()
    today = now.strftime("%Y-%m-%d")
    for sid in site_ids():
        site = load_site(sid)
        cfg = site.get("threads_shari") or {}
        th = site.get("threads") or {}
        if not cfg.get("enabled") or not th.get("token_secret") or sid not in TEXTS:
            continue
        if now.weekday() not in cfg.get("weekdays", [0, 3]):
            continue
        hh, mm = map(int, cfg.get("time", "20:17").split(":"))
        if (now.hour, now.minute) < (hh, mm):  # 그날 늦게라도 (23시까지) 한 번은 올려요
            continue
        rec = st.setdefault(sid, {"history": []})
        if any(h.get("date") == today for h in rec["history"]):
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
        texts = TEXTS[sid]
        text = texts[len(rec["history"]) % len(texts)]
        if dry:
            log(f"[{sid}] [시험] {text!r}")
            continue
        try:
            pid = _publish(tok, text)
            rec["history"].append({"date": today, "id": pid, "followers": n})
            log(f"[{sid}] 스하리 글 올림 {pid} (팔로워 {n})")
        except Exception as e:  # noqa: BLE001
            log(f"[{sid}] 스하리 글 실패: {e}")
    if not dry:
        save_json(STATE, st)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "due":
        due("--dry-run" in sys.argv)
    else:
        print(__doc__)
