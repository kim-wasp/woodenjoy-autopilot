"""링크 없는 스레드 수다 글 (2026-11-29 사장님 결정, 팔로워 늘리기).

왜: 블로그 글과 묶인 스레드만 올리면 계정이 '링크 올리는 계정'으로 보여요. 사람처럼 수다 떠는 글이 섞여야
처음 본 사람이 팔로우하고, 링크 글의 도달도 덜 깎여요.

- 설정: sites/<id>/site.json "threads_extra": {"enabled": true, "times": ["21:30"]}
- 시간이 지났고 그 시간대 글을 아직 안 올렸으면 1개 올려요 (스레드 댓글 답글 워크플로가 매시간 부름)
- 본문 1개 + 정보 댓글 1개, 링크·해시태그 없음. 첫 줄 세기 규칙(HOOK_COMMON) 그대로
- 승인 없이 바로 올라가요 (링크·상품 없는 짧은 글만). 점검(반말·길이·낚시 문구)에 걸리면 한 번 고치고, 그래도 걸리면 안 올려요
- 기록: status/threads_extra.json

사용:
  python3 engine/threads_extra.py due            올릴 차례면 올리기
  python3 engine/threads_extra.py due --dry-run  만들기만 하고 출력
"""
import re
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT, load_json, load_site, log, now_kst, save_json, secret, site_ids  # noqa: E402
import llm  # noqa: E402
import skills  # noqa: E402

TH = "https://graph.threads.net/v1.0"
STATE = ROOT / "status" / "threads_extra.json"

KINDS = {
    "투덜": "이 분야를 해 본 사람만 아는 짜증·민망 순간 한 장면. 정보 없이 공감만. 마지막 줄은 '너도 그래?' 류가 아니라 구체적으로 고르게 하는 질문.",
    "고백": "흔히 하는 실수를 '나 이거 했었어'가 아니라 '이거 하는 사람 많더라' 시점으로. 지어낸 내 경험 금지.",
    "논쟁": "이 분야에서 사람들이 실제로 갈리는 선택 하나(A vs B). 양쪽 이유 한 줄씩, 마지막에 고르게.",
    "숫자": "확인된 숫자 하나로 놀라게(가격, 시간, 규격). 숫자는 우리 블로그 글이나 공식 자료에 있는 것만.",
    "질문": "팔로워에게 진짜 궁금한 걸 묻는 글. 다음 블로그 글감으로 쓸 수 있게 구체적으로.",
    "사장님 글감": "아래 [사장님 글감]은 사장님이 이 계정에 꼭 올리고 싶다고 직접 적은 주제예요. 그 주제로만 써요. 사장님이 적은 사실은 뜻 그대로 살리고, 적지 않은 경험·숫자·디테일은 지어내지 않아요(모르는 부분은 '이런 경우 많더라' 같은 관찰 시점). 이 계정 분야와 말투에 맞게, 첫 줄은 제일 센 장면, 마지막은 사람들이 한마디 하고 싶어지는 질문. 정보 댓글(posts[1])은 주제와 관련된 확인된 정보 2~3줄.",
    "사장님 썰": "아래 [사장님 실제 이야기] 중 최근에 안 쓴 것 하나를 골라 사장님 1인칭으로. 언제, 어디서, 누구랑, 뭐가 보였는지 한 장면만. 목록에 없는 디테일은 붙이지 않아요(지어내기 금지). 교훈 정리 말고 그때 든 생각 한 줄로 끝.",
}

# 12/12 사장님: 글에 사람 냄새가 안 나요 → 사장님 실제 이야기(topics/experience.md)를 쓰고, 말투를 사람처럼
HUMAN = """[사람이 쓴 것처럼 — 12/12 사장님]
- 정보 정리문이 아니라 사장님이 폰으로 툭 쓴 글처럼: 문장 길이 들쭉날쭉, 말끝 반복 금지(~거든, ~더라 연속 금지), 깔끔한 3단 구성 금지
- 구체적인 것 하나는 꼭: 시간(아침 7시, 퇴근길), 장소(베란다, 현관), 물건 이름, 숫자 중 하나
- 다 아는 척 금지: 헷갈렸던 것, 틀렸던 것, 귀찮은 마음 같은 솔직한 한 마디가 있으면 좋아요
- AI 티 나는 말 금지: '꿀팁', '알아보자', '정리해 봤어', '핵심은', '~하는 것이 중요해', 이모지 남발
- 1인칭 경험은 [사장님 실제 이야기]에 있는 것만. 없으면 '이런 집 많더라', '다들 이러지 않아?' 같은 관찰 시점으로"""


TOPICS = ROOT / "config" / "threads_topics.json"  # 12/17 사장님 스레드 글감 (관리화면 글감 → 스레드 글감)


def pending_topic(sid):
    return next((x for x in (load_json(TOPICS, {}) or {}).get(sid, []) if not x.get("used_at")), None)


def mark_topic(sid, tid, ids):
    d = load_json(TOPICS, {}) or {}
    for x in d.get(sid, []):
        if x.get("id") == tid:
            x["used_at"] = now_kst().isoformat(timespec="minutes")
            x["ids"] = ids
    save_json(TOPICS, d)


def due_slots(site, st):
    cfg = site.get("threads_extra") or {}
    now = now_kst()
    today = now.strftime("%Y-%m-%d")
    done = set((st.get(site["id"]) or {}).get("slots_done", []))
    out = []
    mine_t = cfg.get("mine_times", []) if pending_topic(site["id"]) else []  # 글감이 있을 때만 도는 차례
    import quality
    if mine_t and quality.sns_full(site, now):
        mine_t = []  # 12/30 사장님: SNS 주 2회. 이번 주를 다 썼으면 글감은 남겨 두고 다음 주에
    for t in cfg.get("times", ["21:30"]) + cfg.get("cp_times", []) + mine_t:
        hh, mm = map(int, t.split(":"))
        if (now.hour, now.minute) >= (hh, mm) and f"{today} {t}" not in done and now.hour - hh < 3:
            out.append(f"{today} {t}")
    return out


def make(site, st):
    from generate import THREADS_GUIDE, site_profile, th_problems, threads_hook_block, published_posts
    import quality
    rec = st.get(site["id"]) or {}
    hist = rec.get("history", [])[-12:]
    used = [h.get("kind") for h in hist[-3:]]
    sys.path.insert(0, str(ROOT / "engine"))
    from generate import experiences
    exp = experiences(site) or ""
    kinds = [k for k in KINDS if k not in ("사장님 썰", "사장님 글감") or (k == "사장님 썰" and exp.strip())]
    mine = pending_topic(site["id"])
    if mine:  # 12/17: 사장님이 글감 화면에 적은 스레드 주제가 있으면 그게 먼저
        kind = "사장님 글감"
    elif exp.strip() and "사장님 썰" not in [h.get("kind") for h in hist[-2:]]:
        kind = "사장님 썰"  # 하루 한 번꼴
    else:
        kind = next((k for k in kinds if k not in used), "투덜")
        import random  # 12/12: 순서대로만 돌지 않게 30%는 아무 종류나
        if random.random() < 0.3:
            kind = random.choice(kinds)
    titles = [x["title"] for x in published_posts(site["id"])][-15:]
    prompt = "\n\n".join([
        f"[사이트]\n{site_profile(site)}", f"[지금] {now_kst():%Y-%m-%d %H:%M}",
        *([quality.threads_block(site)] if quality.on(site) else [THREADS_GUIDE, skills.block("threads-kr"), threads_hook_block(site)]),
        f"[이번 글 종류: {kind}]\n{KINDS[kind]}", HUMAN,
        (f"[사장님 글감 — 사장님이 직접 적은 말]\n{mine['text']}" if mine else ""),
        "[사장님 실제 이야기 — 1인칭으로 쓸 수 있는 건 이것뿐]\n" + (exp.strip() or "(없음)"),
        "[최근 사장님 썰 — 같은 이야기 반복 금지]\n" + "\n".join(h.get("first", "") for h in hist if h.get("kind") == "사장님 썰") if hist else "",
        "[이 글은 블로그 링크가 없는 수다 글이에요]\n- posts 는 2개만: 본문(200자 이내), 정보 댓글(반말 2~3줄). 대댓글·링크·{LINK}·해시태그 없음.\n"
        + ("" if mine else "- 우리 블로그 최근 글 주제 안에서 고르되, 글을 요약하지 말고 그 주제를 겪는 사람의 한 장면으로."),
        "[최근 블로그 글 제목]\n" + "\n".join(titles or ["(없음)"]),
        "[최근 일주일 수다 글 — 같은 물건, 같은 고장, 같은 이야기는 첫 줄만 바꿔도 안 돼요. 다른 소재로]\n" + "\n".join(h.get("first", "") for h in rec.get("history", [])[-28:]) if hist else "",
        '출력 JSON: {"hooks": ["첫 줄 후보 3개"], "hook_scores": [8, 7, 9], "posts": ["본문", "정보 댓글"], "topic_tag": "주제 태그 1개"}'])
    model = (site.get("llm") or {}).get("model")
    res = llm.ask_json("너는 이 스레드 계정을 운영하는 사람이야. JSON만 출력해.", prompt, model=model, web_search=False, max_tokens=2000,
                       mock_name="threads_extra")
    posts = [p for p in (res.get("posts") or []) if p][:2]
    probs = th_problems(posts, res.get("topic_tag")) + (["링크 들어감"] if any("http" in p or "{LINK}" in p for p in posts) else [])
    if probs:
        log("  점검 걸림 → 한 번 고치기: " + "; ".join(probs))
        res = llm.ask_json("너는 이 스레드 계정을 운영하는 사람이야. JSON만 출력해.",
                           prompt + "\n\n[고칠 점]\n" + "\n".join(probs), model=model, web_search=False, max_tokens=2000, mock_name="threads_extra")
        posts = [p for p in (res.get("posts") or []) if p][:2]
        probs = th_problems(posts, res.get("topic_tag")) + (["링크 들어감"] if any("http" in p or "{LINK}" in p for p in posts) else [])
    if posts and not probs:
        import judge  # 12/12 독립 채점관
        posts, jrec = judge.judge_hook(site, posts, res.get("hooks"))
        if jrec and jrec.get("changed"):
            probs = th_problems(posts, res.get("topic_tag"))
    return kind, posts, res.get("topic_tag", ""), probs, (mine or {}).get("id")


CP_NOTE = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."


def cp_candidates(site, st, n=40):
    """12/16 사장님: 우드엔조이 주제에 맞는 쿠팡 상품을 먼저 고르고 그 상품에 맞는 수다 글을 하루 1~2개.
    후보 = topics/coupang_links.json 에서 링크가 있고 상품이 검색어와 맞는 것(coupang.relevant), 최근 14일에 안 쓴 것"""
    import coupang
    from generate import coupang_items
    used = {h.get("cp_key") for h in (st.get(site["id"]) or {}).get("history", [])[-28:] if h.get("cp_key")}
    out = []
    for it in coupang_items(site):
        if not it.get("url") or it.get("key") in used or not it.get("picked"):
            continue
        if not coupang.relevant(it["picked"], it.get("search") or it.get("name") or ""):
            continue
        out.append(it)
    return out[-n:]


def make_cp(site, st):
    import quality
    from generate import THREADS_GUIDE, site_profile, th_problems, threads_hook_block
    cands = cp_candidates(site, st)
    if not cands:
        return "쿠팡 수다", [], "", ["고를 쿠팡 상품 없음"], None
    hist = (st.get(site["id"]) or {}).get("history", [])[-12:]
    lst = "\n".join(f"- {c['key']}: {c.get('name')} (실제 상품: {c['picked'][:40]}){' / ' + c['note'] if c.get('note') else ''}" for c in cands)
    prompt = "\n\n".join([
        f"[사이트]\n{site_profile(site)}", f"[지금] {now_kst():%Y-%m-%d %H:%M} (계절, 요즘 날씨에 맞는 상품을 고르세요)",
        *([quality.threads_block(site)] if quality.on(site) else [THREADS_GUIDE, skills.block("threads-kr"), threads_hook_block(site)]), HUMAN,
        "[이번 글 종류: 쿠팡 수다 — 12/16 사장님]\n"
        "1) 아래 상품 목록에서 지금 계절, 우드엔조이 주제(셀프 집수리, 원목, 생활 수리)에 제일 맞는 상품 하나를 고르세요(cp_key).\n"
        "2) 그 상품이 필요해지는 집 안 장면 하나로 수다 글 본문을 써요. 광고 문구, 상품 칭찬, 효과 약속 금지. 상품 종류 이름(예: 틈막이 패드, 탄성줄눈)은 본문에 자연스럽게 한 번.\n"
        "3) 1인칭 사용 경험 지어내기 금지(써 봤어, 샀더니 금지). '이런 집 많더라', '다들 이거 모르고 사더라' 같은 관찰 시점으로.\n"
        + ("4) 본문 마지막 줄은 스하리를 부르는 한 줄 + 질문. 예: '스하리 해 주면 반하리 꼭 갈게, 너네 집은 어느 쪽이야?' 같은 식으로 매번 다르게.\n" if (site.get("threads_shari") or {}).get("enabled") else
           "4) 본문 마지막 줄은 그 장면을 겪는 사람이 답하고 싶은 질문이나 툭 던지는 한마디로 매번 다르게. 스하리, 반하리, 맞팔 얘기는 쓰지 않아요.\n") +
        "5) posts 는 본문 1개만(200자 이내). 링크, 쿠팡, 해시태그는 본문에 쓰지 않아요(링크 댓글은 프로그램이 붙여요).",
        "[쿠팡 상품 목록 — 여기서만 고르기]\n" + lst,
        "[최근 수다 글 첫 줄 — 겹치지 않게]\n" + "\n".join(h.get("first", "") for h in hist) if hist else "",
        '출력 JSON: {"cp_key": "목록의 키", "why_line": "이 상품을 고를 때 볼 것 한 줄(반말, 30자 이내)", "hooks": ["첫 줄 후보 3개"], "hook_scores": [8, 7, 9], "posts": ["본문"], "topic_tag": "주제 태그 1개"}'])
    model = (site.get("llm") or {}).get("model")
    res = llm.ask_json("너는 이 스레드 계정을 운영하는 사람이야. JSON만 출력해.", prompt, model=model, web_search=False, max_tokens=1500,
                       mock_name="threads_extra_cp")
    item = next((c for c in cands if c["key"] == res.get("cp_key")), None)
    posts = [p for p in (res.get("posts") or []) if p][:1]
    probs = th_problems(posts, res.get("topic_tag")) if posts else ["본문 없음"]
    if not item:
        probs.append("목록에 없는 상품")
    if any("http" in p or "쿠팡" in p for p in posts):
        probs.append("본문에 링크나 쿠팡")
    if posts and not probs:
        import judge
        posts, _ = judge.judge_hook(site, posts, res.get("hooks"))
        probs = th_problems(posts, res.get("topic_tag"))
    if item and posts:
        why = (res.get("why_line") or "").strip()
        posts = posts[:1] + [f"{CP_NOTE}\n\n{item.get('name')} 가격, 후기 보기 👉 {item['url']}" + (f"\n\n{why}" if why else "")]
    return "쿠팡 수다", posts, res.get("topic_tag", ""), probs, (item or {}).get("key")


def already_posted(tok, text):
    """올리기 직전 계정의 최근 글을 읽어, 같은 첫 줄이 이미 있으면 그 글 번호를 돌려줘요.
    12/31: 기록 저장(git)이 실패하면 다음 차례에 같은 글을 또 올릴 수 있는 구조였어요 → 계정을 직접 보고 막아요"""
    norm = lambda t: re.sub(r"\W", "", (t or "").split("\n")[0])  # noqa: E731
    try:
        r = requests.get(f"{TH}/me/threads", params={"fields": "id,text", "limit": 25, "access_token": tok}, timeout=30)
        for x in r.json().get("data", []) if r.status_code < 400 else []:
            if norm(text) and norm(x.get("text")) == norm(text):
                return x["id"]
    except Exception as e:  # noqa: BLE001
        log(f"  최근 글 확인 실패(그대로 진행): {str(e)[:80]}")
    return None


def _publish(tok, text, reply_to=None, tag=None, card=None):
    if not reply_to:
        old = already_posted(tok, text)
        if old:
            raise RuntimeError(f"같은 글이 이미 올라가 있어요({old}) → 다시 올리지 않아요")
    data = {"media_type": "TEXT", "text": text, "access_token": tok}
    if card:
        data["link_attachment"] = card
    if reply_to:
        data["reply_to_id"] = reply_to
    if tag:
        data["topic_tag"] = tag
    c = requests.post(f"{TH}/me/threads", data=data, timeout=30)
    if c.status_code >= 400 and (tag or card):
        data.pop("topic_tag", None)
        data.pop("link_attachment", None)
        c = requests.post(f"{TH}/me/threads", data=data, timeout=30)
    if c.status_code >= 400:
        raise RuntimeError(f"{c.status_code} {c.text[:200]}")
    time.sleep(5)
    p = requests.post(f"{TH}/me/threads_publish", data={"creation_id": c.json()["id"], "access_token": tok}, timeout=30)
    if p.status_code >= 400:
        raise RuntimeError(f"{p.status_code} {p.text[:200]}")
    return p.json()["id"]


def due(dry=False):
    st = load_json(STATE, {}) or {}
    for sid in site_ids():
        site = load_site(sid)
        if not site.get("enabled") or not (site.get("threads") or {}).get("enabled") or not (site.get("threads_extra") or {}).get("enabled"):
            continue
        slots = due_slots(site, st)
        if not slots:
            continue
        slot = slots[0]
        log(f"[{sid}] 수다 글 차례: {slot}")
        is_cp = slot.split(" ")[1] in ((site.get("threads_extra") or {}).get("cp_times") or [])
        cp_key = None
        if is_cp:
            kind, posts, tag, probs, cp_key = make_cp(site, st)
            topic_id = None
        else:
            kind, posts, tag, probs, topic_id = make(site, st)
            if not topic_id and slot.split(" ")[1] in ((site.get("threads_extra") or {}).get("mine_times") or []):
                rec0 = st.setdefault(sid, {"slots_done": [], "history": []})
                rec0["slots_done"].append(slot)
                continue
        rec = st.setdefault(sid, {"slots_done": [], "history": []})
        import checks
        week = [h.get("text") or h.get("first", "") for h in rec.get("history", [])[-28:]]  # 일주일쯤
        if posts and not topic_id and any(checks.same_story(posts[0], t, need=6) for t in week):
            probs = list(probs) + ["최근 일주일 글과 같은 이야기"]
        if probs or len(posts) < 1:
            log(f"  점검을 못 넘어서 이번 차례는 건너뛰어요: {probs}")
            rec["slots_done"].append(slot)
            continue
        if dry:
            log(f"  [시험] {kind}\n" + "\n---\n".join(posts))
            continue
        tok = secret(site["threads"]["token_secret"])
        ids = []
        try:
            ids.append(_publish(tok, posts[0], tag=tag.replace("#", "").strip()[:50] or None))
            if len(posts) > 1:
                time.sleep(3)
                card = None
                if cp_key:
                    import re as _re
                    m = _re.search(r"https://link\.coupang\.com\S+", posts[1])
                    card = m.group(0) if m else None
                ids.append(_publish(tok, posts[1], reply_to=ids[0], card=card))
        except Exception as e:  # noqa: BLE001
            log(f"  올리기 실패: {e}")
        rec["slots_done"] = (rec["slots_done"] + [slot])[-60:]
        if ids:
            rec["history"] = (rec["history"] + [{"at": now_kst().isoformat(timespec="minutes"), "kind": kind, "ids": ids,
                                                  "first": posts[0].split("\n")[0][:60], "text": posts[0][:200],
                                                  **({"cp_key": cp_key} if cp_key else {})}])[-60:]
            log(f"  올림: {posts[0].splitlines()[0]}")
            if topic_id:
                mark_topic(sid, topic_id, ids)
    if not dry:
        st["updated"] = now_kst().isoformat(timespec="minutes")
        save_json(STATE, st)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "due":
        due(dry="--dry-run" in sys.argv)
