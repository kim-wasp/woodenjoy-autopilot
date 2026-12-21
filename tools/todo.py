"""사장님 할 일 모으기 + 리마인드 알림 (2026-11-30 사장님 요청: 할 일이 많아져서 잊어버림)

status/todo.json 을 만들어요. 관리화면 홈 '내가 할 일'이 이 파일을 보여줘요.
- 자동으로 생기는 일: 반하리 명단, 승인 대기 글, 쿠팡 링크 필요, 구매 가이드 링크 확인, 경험 기록 확인, 시시비비 자동 반하리 멈춤
- 한 번짜리 일: config/todo_manual.json (완료 누르면 빠짐)
- 매일 하는 일: 밤 8시 40분~9시 15분 컴퓨터·크롬·Claude 앱 켜 두기

알림(ntfy): 아침(8시 이후 첫 실행) 할 일 요약 1번, 저녁(8시 이후 첫 실행) '컴퓨터 켜 두기' + 남은 일 1번. 하루 같은 알림은 한 번만.
사용: python3 tools/todo.py [--notify]
"""
import json
import os
import re
import subprocess
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "status/todo.json"
STUDIO = "https://woodenjoy-autopilot-studio.vercel.app"
now = datetime.now(timezone(timedelta(hours=9)))


def j(p, d=None):
    try:
        return json.loads((ROOT / p).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return d


def items():
    out = []
    tr = j("status/threads_replied.json", {}) or {}
    names = {"infobay": "인포베이"}  # 12/17: 우드엔조이, 시시비비는 자동 반하리
    fb = {k: len((tr.get(k) or {}).get("follow_back") or {}) for k in names}
    if sum(fb.values()):
        out.append({"id": "followback", "title": "스레드 반하리 " + ", ".join(f"{names[k]} {v}명" for k, v in fb.items() if v),
                    "how": "관리화면 스레드 → 인포베이 반하리 명단 → 앱에서 팔로우, 하트 → 완료", "link": "#/threads", "urgent": True})
    n = 0
    try:  # 관리화면 승인 대기와 같은 기준: 열린 승인 요청(PR) 중 studio/ 가지
        r = subprocess.run(["gh", "api", "repos/" + os.environ.get("GITHUB_REPOSITORY", "kim-wasp/woodenjoy-autopilot") + "/pulls?state=open&per_page=100",
                            "-q", '[.[]|select(.head.ref|startswith("studio/"))]|length'], cwd=ROOT, capture_output=True, text=True, timeout=30)
        n = int(r.stdout.strip() or 0)
    except Exception:  # noqa: BLE001
        n = 0
    if n:
        out.append({"id": "review", "title": f"승인 대기 글 {n}편", "how": "관리화면 승인 대기에서 보고 승인", "link": "#/review"})
    cp = [x for x in (j("topics/coupang_links.json", {}) or {}).get("items", []) if not x.get("url")]
    if cp:
        out.append({"id": "coupang", "title": f"쿠팡 링크 {len(cp)}개 필요", "how": "관리화면 쿠팡 링크에서 파트너스 링크 넣기", "link": "#/coupang"})
    bl = [x for x in (j("status/backlinks.json", {}) or {}).get("items", []) if x.get("status") == "확인 대기"]
    if bl:
        out.append({"id": "backlinks", "title": f"예전 글에 구매 가이드 링크 {len(bl)}건 확인", "how": "관리화면 네이버 → 예전 글에 구매 가이드 링크에서 이대로 넣기 또는 안 넣기", "link": "#/naver"})
    ix = j("status/index.json", {}) or {}
    late = ix.get("late") or []
    if late:
        g = sum(1 for x in late if x["engine"] == "google"); n = len(late) - g
        out.append({"id": "index", "title": "검색에 안 들어간 글 " + ", ".join(t for t in [f"구글 {g}편" if g else "", f"네이버 {n}편" if n else ""] if t),
                    "how": "관리화면 검색 성적 → 검색 색인에서 주소 복사 → 서치 콘솔(또는 서치어드바이저)에 붙여 넣고 요청 → 요청함", "link": "#/search"})
    for host, x in (ix.get("ads_mismatch") or {}).items():
        out.append({"id": "ads-" + host, "title": f"{host} 애드센스 번호가 섞임: {', '.join(x['found'])}", "how": f"맞는 번호는 {x['want']}. Claude 에게 알려 주세요", "urgent": True})
    for sid, m in (ix.get("sitemap_missing") or {}).items():
        out.append({"id": "sitemap-" + sid, "title": f"{sid} 사이트맵에 최근 글 {len(m)}편이 빠짐", "how": WP_SITEMAP_HOW if sid in WP_SITES else "Claude 에게 알려 주세요 (사장님이 할 일은 없어요. 사이트 프로그램 쪽에서 고쳐요)", "urgent": True})
    exp = (ROOT / "topics/experience.md").read_text(encoding="utf-8") if (ROOT / "topics/experience.md").exists() else ""
    wait = re.findall(r"^## (E\d+[^\n]*)\(사장님 확인 대기\)", exp, re.M)
    if wait:
        out.append({"id": "experience", "title": f"경험 기록 확인 {len(wait)}건: " + ", ".join(w.strip() for w in wait[:3]), "how": "Claude 에게 맞는지만 알려 주세요"})
    runs = (j("status/woodenjoy_banhari.json", {}) or {}).get("runs") or []
    if runs and runs[-1].get("stopped"):
        out.append({"id": "banhari-stopped", "title": f"우드엔조이 자동 반하리가 멈춤: {runs[-1]['stopped']}", "how": "Claude 앱 브라우저에서 threads.com 에 woodenjoy00 로그인 확인 후 Claude 에게 알려 주세요", "urgent": True})
    sr = ((j("status/sisibibi_banhari.json", {}) or {}).get("shari") or {}).get("runs") or []
    if sr and sr[-1].get("stopped"):
        out.append({"id": "shari-stopped", "title": f"시시비비 스하리 참여가 멈춤: {sr[-1]['stopped']}", "how": "크롬에 sisibibi.note 로그인된 창이 있는지 확인 후 Claude 에게 알려 주세요", "urgent": True})
    for m in (j("config/todo_manual.json", {}) or {}).get("items", []):
        if not m.get("done"):
            out.append({"id": "m:" + m["id"], "title": m["title"], "how": m.get("how", ""), "manual": True, "added": m.get("added")})
    return out


# 12/21: 사이트맵 안내를 사이트 종류별로. 워드프레스는 forsmartlife 하나뿐이에요
#   시시비비(sisibibinote.kr) = 정적 사이트 (저장소 kim-wasp/sisibibinote, Cloudflare), myinfobay = 커먼센스 Next.js (Vercel)
WP_SITES = {p.parent.name for p in (ROOT / "sites").glob("*/site.json") if not p.parent.name.startswith("_")
            and ((j(f"sites/{p.parent.name}/site.json", {}) or {}).get("blog") or {}).get("platform") == "wordpress"}
WP_SITEMAP_HOW = "워드프레스 관리자 → Rank Math → 사이트맵 설정 → 사이트당 링크 수를 1 바꿔 저장, 설정 → 고유주소 저장. 그래도 남으면 Claude 에게 알려 주세요"

DAILY = [
    {"time": "20:40~22:30", "title": "컴퓨터, 크롬, Claude 데스크톱 앱 켜 두기 (서이추 20:43, 우드엔조이 반하리 21:43, 시시비비 스하리 22:13)",
     "how": "꺼져 있으면 그날은 건너뛰고 다음 날 다시 해요"},
]


def facts():
    """12/17 사장님: 홈에 알아야 할 것만. 숫자 몇 개만 짧게"""
    out = []
    fh = j("status/followers_history.json", {}) or {}
    names = {"woodenjoy": "우드엔조이", "infobay": "인포베이", "sisibibi": "시시비비"}
    parts = []
    for sid, nm in names.items():
        h = fh.get(sid) or {}
        if h:
            ks = sorted(h)
            g = h[ks[-1]] - h[ks[-2]] if len(ks) > 1 else None
            parts.append(f"{nm} {h[ks[-1]]}" + (f"({'+' if g >= 0 else ''}{g})" if g is not None else ""))
    sr = ((j("status/sisibibi_banhari.json", {}) or {}).get("shari") or {}).get("runs") or []
    if sr and sr[-1].get("followers") and "시시비비" not in " ".join(parts):
        parts.append(f"시시비비 {sr[-1]['followers']}")
    if parts:
        out.append({"title": "스레드 팔로워 " + ", ".join(parts), "detail": "괄호는 지난주 대비. 월요일마다 갱신"})
    cr = j("status/coupang_report.json", {}) or {}
    t30 = cr.get("total_30d") or {}
    if t30:
        out.append({"title": f"쿠팡 최근 30일 클릭 {t30.get('click', 0)}, 주문 {t30.get('order', 0)}, 수수료 {int(t30.get('commission', 0)):,}원",
                    "detail": "쿠팡 파트너스 리포트 기준"})
    return out


def ntfy(title, msg, click=STUDIO + "/#/home", prio=3):
    topic = (os.environ.get("NTFY_TOPIC") or "").strip()
    if not topic:
        return
    body = json.dumps({"topic": topic, "title": title, "message": msg, "click": click, "priority": prio,
                       "actions": [{"action": "view", "label": "할 일 보기", "url": click}]}, ensure_ascii=False).encode()
    urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/", data=body, headers={"Content-Type": "application/json"}), timeout=20)


def main():
    todo = items()
    prev = j("status/todo.json", {}) or {}
    sent = prev.get("sent") or {}
    today = now.strftime("%Y-%m-%d")
    data = {"updated": now.isoformat(timespec="minutes"), "items": todo, "daily": DAILY, "facts": facts(), "sent": sent}
    if "--notify" in sys.argv:
        if now.hour >= 8 and sent.get("morning") != today and todo:
            ntfy(f"오늘 할 일 {len(todo)}개", "\n".join(f"{i + 1}. {x['title']}" for i, x in enumerate(todo[:8])))
            sent["morning"] = today
        if now.hour >= 20 and sent.get("evening") != today:
            rest = f"\n남은 할 일 {len(todo)}개 (관리화면 홈)" if todo else ""
            ntfy("밤 10시 반까지 컴퓨터 켜 두기", "크롬과 Claude 데스크톱 앱도 켜 두세요. 20:43 서이추, 21:43 우드엔조이 반하리, 22:13 시시비비 스하리가 돌아요." + rest, prio=4)
            sent["evening"] = today
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"할 일 {len(todo)}개")


if __name__ == "__main__":
    main()
