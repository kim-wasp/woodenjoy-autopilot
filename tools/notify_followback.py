"""반하리 명단 알림 (2026-11-30): 인포베이·우드엔조이 반하리 명단에 사람이 있으면 하루 한 번(밤 9시 이후) 휴대폰으로 알려요.
알림을 누르면 관리화면 '네이버 키우기'(반하리 명단)가 열려요. 시시비비는 밤 자동 작업이 하니까 빼요."""
import json, os, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ST = ROOT / "status/threads_replied.json"
now = datetime.now(timezone(timedelta(hours=9)))
topic = (os.environ.get("NTFY_TOPIC") or "").strip()
if not topic or now.hour < 21 or not ST.exists():
    raise SystemExit(0)
st = json.loads(ST.read_text(encoding="utf-8"))
today = now.strftime("%Y-%m-%d")
if st.get("followback_notified") == today:
    raise SystemExit(0)
names = {"infobay": "인포베이"}  # 12/17: 우드엔조이, 시시비비는 자동 반하리
cnt = {k: len((st.get(k) or {}).get("follow_back") or {}) for k in names}
if not sum(cnt.values()):
    raise SystemExit(0)
msg = ", ".join(f"{names[k]} {v}명" for k, v in cnt.items() if v) + " 반하리 기다려요. 눌러서 명단을 보고 앱에서 팔로우와 하트를 눌러 주세요."
url = "https://woodenjoy-autopilot-studio.vercel.app/#/threads"
body = json.dumps({"topic": topic, "title": "스레드 반하리 명단", "message": msg, "click": url,
                   "actions": [{"action": "view", "label": "명단 보기", "url": url}]}, ensure_ascii=False).encode()
urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/", data=body, headers={"Content-Type": "application/json"}), timeout=20)
st["followback_notified"] = today
ST.write_text(json.dumps(st, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("반하리 명단 알림 보냄:", msg)
