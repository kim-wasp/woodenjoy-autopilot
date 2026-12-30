"""일정 계산 (모든 사이트).

  python3 engine/scheduler.py due        # 지금 올릴 차례: "글폴더 플랫폼" 줄 목록 (처음 본 승인 글엔 approved_at 기록)
  python3 engine/scheduler.py generate   # 지금 글을 만들 차례인 사이트 id 목록
  python3 engine/scheduler.py board      # 관리화면용 일정표 → status/schedule.json

규칙
- 승인(병합)된 글(status ready)만 올려요. 승인 뒤 다가오는 그 플랫폼의 첫 시간에 올라가요
- 같은 사이트·같은 플랫폼에는 하루 한 편. 먼저 승인한 글부터
- 블로그가 있는 사이트는 블로그가 올라간 뒤에 SNS (링크 연결)
- 시간을 grace_hours 넘게 놓치면 다음 차례로 미뤄요
- 12/17: 스레드를 못 올린 글(threads_retry)은 맨 뒤로 보내서 다른 글을 막지 않아요
- 12/17: 속보는 승인 뒤 12시간이 지나면 안 올려요. threads_fresh_days 가 있는 사이트(시사)는 스레드를 새 글부터, 그 날짜가 지난 글은 안 올려요
"""
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DAYS, KST, ROOT, load_json, load_site, now_kst, post_dirs, save_json, site_ids  # noqa: E402

ORDER = ["blog", "threads", "instagram"]


def next_slot(slot, after):
    hh, mm = map(int, slot["time"].split(":"))
    for i in range(15):
        d = (after + timedelta(days=i)).replace(hour=hh, minute=mm, second=0, microsecond=0)
        if DAYS[d.weekday()] in slot["days"] and d >= after:
            return d
    raise ValueError("요일 설정을 확인하세요")


def due_time(slot, approved, now, grace):
    t = next_slot(slot, approved)
    while now - t > grace:
        t = next_slot(slot, t + timedelta(minutes=1))
    return t


def recently(site_id, platform, now, hours=20):
    ats = []
    for d in post_dirs(site_id):
        pj = load_json(d / "post.json", {})
        if pj.get("rush"):
            continue  # 속보 글은 하루 한 편 계산에서 빼요
        ats.append((pj.get("published") or {}).get(f"{platform}_at"))
    # 예전 방식(posts/)으로 같은 계정에 올린 것도 같이 봐요 (하루 한 편 지키기)
    legacy_dir = (load_site(site_id).get("legacy_posts_dir") or "")
    if legacy_dir:
        for f in (ROOT / legacy_dir).glob("*/post.json"):
            lp = load_json(f, {})
            ats.append((lp.get("published") or {}).get(f"{platform}_at"))
            if platform == "blog":
                ats.append((lp.get("naver") or {}).get("public_at"))
    for at in ats:
        if at and now - datetime.fromisoformat(at).astimezone(KST) < timedelta(hours=hours):
            return True
    return False


def ready_posts(site_id):
    out = []
    for d in post_dirs(site_id):
        p = load_json(d / "post.json", {})
        if p.get("status") == "ready":
            out.append((d, p))
    return sorted(out, key=lambda x: x[1].get("approved_at") or "9999")


RUSH_HOURS = 12


def rush_expired(post, now):
    at = post.get("approved_at")
    return bool(at) and now - datetime.fromisoformat(at).astimezone(KST) > timedelta(hours=RUSH_HOURS)


def threads_stale(site, post, now):
    days = site.get("threads_fresh_days")
    at = (post.get("published") or {}).get("blog_at") or post.get("approved_at")
    return bool(days and at) and now - datetime.fromisoformat(at).astimezone(KST) > timedelta(days=days)


def threads_order(site, posts):
    """스레드 올릴 순서: 못 올렸던 글은 맨 뒤, threads_fresh_days 사이트는 새 글부터"""
    if site.get("threads_fresh_days"):
        posts = sorted(posts, key=lambda x: x[1].get("approved_at") or "", reverse=True)
    return sorted(posts, key=lambda x: (bool(x[1].get("threads_retry")), not x[1].get("threads_first")))  # threads_first: 때가 지나면 안 되는 글 먼저 (새해 인사 등)


def plan(site, post, now):
    sch = site.get("schedule", {})
    slots, grace = sch.get("slots", {}), timedelta(hours=sch.get("grace_hours", 3))
    approved = datetime.fromisoformat(post["approved_at"]).astimezone(KST)
    from common import active_platforms
    return {p: due_time(slots[p], approved, now, grace) for p in ORDER if p in active_platforms(site, post) and p in slots}


def threads_week_full(site, now):
    """threads_blog_per_week: 최근 7일 블로그 연결 스레드가 이만큼이면 다음 주로 미뤄요"""
    cap = site.get("threads_blog_per_week")
    if not cap:
        return False
    n = 0
    for d in post_dirs(site["id"]):
        at = ((load_json(d / "post.json", {}) or {}).get("published") or {}).get("threads_at")
        if at and datetime.fromisoformat(at).astimezone(KST) > now - timedelta(days=7):
            n += 1
    return n >= cap


def sns_full(site, now):
    """quality.sns_per_week: 최근 일주일 스레드(블로그 연결 + 사장님 글감)가 이만큼이면 쉬어요 (12/30 사장님: SNS 주 2회)"""
    import quality
    return quality.sns_full(site, now)


def cmd_due():
    now = now_kst()
    for sid in site_ids():
        site = load_site(sid)
        if not site.get("enabled") or site.get("legacy"):
            continue
        taken = set()
        posts = ready_posts(sid)
        for d, post in posts:
            if not post.get("approved_at"):
                post["approved_at"] = now.isoformat(timespec="minutes")
                save_json(d / "post.json", post)
        others = [(d, post, [p for p in ORDER if p != "threads"]) for d, post in posts]
        for d, post, only in others + [(d, post, ["threads"]) for d, post in threads_order(site, posts)]:
            pub = post.get("published") or {}
            start = (site.get("schedule") or {}).get("start_from")
            if post.get("rush"):  # 속보: 승인되면 시간표를 기다리지 않고 바로
                if rush_expired(post, now):
                    continue
                for p in post.get("platforms", []):
                    if p in only and not pub.get(p) and p not in taken and p not in (post.get("hold") or []):
                        taken.add(p)
                        print(d.relative_to(ROOT).as_posix(), p)
                continue
            for p, t in plan(site, post, now).items():
                if p not in only:
                    continue
                st = start.get(p) if isinstance(start, dict) else start  # 플랫폼별 시작일도 가능
                if st and now.strftime("%Y-%m-%d") < st:
                    continue
                if p in (post.get("hold") or []):
                    continue
                if pub.get(p) or now < t or p in taken or recently(sid, p, now):
                    continue
                if p == "threads" and (threads_week_full(site, now) or sns_full(site, now) or threads_stale(site, post, now)):
                    continue
                if p != "blog" and "blog" in post["platforms"] and not pub.get("blog"):
                    continue
                taken.add(p)
                print(d.relative_to(ROOT).as_posix(), p)


GEN_STATE = ROOT / "status" / "generated.json"


def last_slot(g, now):
    """지금 이전의 가장 최근 '글 만들기' 시각"""
    t = next_slot(g, now - timedelta(days=8))
    last = None
    while t <= now:
        last = t
        t = next_slot(g, t + timedelta(minutes=1))
    return last


def cmd_generate():
    """'글 만들기' 시각이 지났는데 아직 그 회차를 안 만든 사이트 (GitHub 예약이 늦거나 건너뛰어도 20시간 안이면 따라잡아요)"""
    now = now_kst()
    state = load_json(GEN_STATE, {})
    for sid in site_ids():
        site = load_site(sid)
        g = (site.get("schedule") or {}).get("generate")
        if not site.get("enabled") or site.get("legacy") or not g:
            continue
        t = last_slot(g, now)
        if not t or now - t > timedelta(hours=20):
            continue
        done = state.get(sid)
        dd = datetime.fromisoformat(done) if done else None
        if dd and dd.tzinfo is None:
            dd = dd.replace(tzinfo=t.tzinfo)  # 예전 기록(시간대 없음)은 한국 시간으로
        if dd and dd >= t:
            continue
        print(sid)


def cmd_mark_generated(sid):
    state = load_json(GEN_STATE, {})
    state[sid] = now_kst().isoformat(timespec="minutes")
    save_json(GEN_STATE, state)


def cmd_board():
    """일정표: 실제 올리는 규칙(하루 한 편, 블로그 먼저, 시작일)을 그대로 따라 예상 시각을 계산해요"""
    now = now_kst()
    items = []
    for sid in site_ids():
        site = load_site(sid)
        sch = site.get("schedule") or {}
        slots = sch.get("slots", {})
        start = sch.get("start_from")

        def start_dt(p):
            st = start.get(p) if isinstance(start, dict) else start
            return datetime.fromisoformat(st + "T00:00").replace(tzinfo=KST) if st else None
        used = {}  # 플랫폼별로 이미 차 있는 날짜
        for d in post_dirs(sid):
            pub = load_json(d / "post.json", {}).get("published") or {}
            for p in ORDER:
                if pub.get(f"{p}_at"):
                    used.setdefault(p, set()).add(datetime.fromisoformat(pub[f"{p}_at"]).astimezone(KST).date())
        for d in post_dirs(sid):
            post = load_json(d / "post.json", {})
            pub = post.get("published") or {}
            base = {"site": sid, "site_name": site.get("name"), "dir": d.relative_to(ROOT).as_posix(), "title": post.get("title")}
            for p in post.get("platforms", []):
                if pub.get(f"{p}_at"):
                    items.append({**base, "platform": p, "at": pub[f"{p}_at"], "state": "done",
                                  "url": pub.get("blog_url") if p == "blog" else None})
        posts = [x for x in ready_posts(sid) if x[1].get("approved_at")]
        blog_ts = {}
        others = [(d, post, [p for p in ORDER if p != "threads"]) for d, post in posts]
        for d, post, only in others + [(d, post, ["threads"]) for d, post in threads_order(site, posts)]:
            pub, hold = post.get("published") or {}, post.get("hold") or []
            base = {"site": sid, "site_name": site.get("name"), "dir": d.relative_to(ROOT).as_posix(), "title": post.get("title")}
            if post.get("rush"):
                if rush_expired(post, now):
                    continue
                for p in post.get("platforms", []):
                    if p in only and p not in hold and not pub.get(p):
                        items.append({**base, "platform": p, "at": now.isoformat(timespec="minutes"), "state": "planned"})
                continue
            for p, t in plan(site, post, now).items():
                if p not in only or p in hold or pub.get(p) or (p == "threads" and threads_stale(site, post, now)):
                    continue
                floor = max([x for x in (now, start_dt(p), blog_ts.get(d)) if x is not None])
                if t < floor:
                    t = next_slot(slots[p], floor)
                for _ in range(60):
                    if t.date() not in used.get(p, set()):
                        break
                    t = next_slot(slots[p], t + timedelta(minutes=1))
                if p == "threads" and threads_stale(site, post, t):
                    continue
                used.setdefault(p, set()).add(t.date())
                if p == "blog":
                    blog_ts[d] = t
                items.append({**base, "platform": p, "at": t.isoformat(timespec="minutes"), "state": "planned"})
    items.sort(key=lambda x: x["at"])
    save_json(ROOT / "status/schedule.json", {"updated": now.isoformat(timespec="minutes"), "items": items[-200:]})
    print(f"일정 {len(items)}건 → status/schedule.json")


if __name__ == "__main__":
    if sys.argv[1] == "mark-generated":
        cmd_mark_generated(sys.argv[2])
    else:
        {"due": cmd_due, "generate": cmd_generate, "board": cmd_board}[sys.argv[1]]()
