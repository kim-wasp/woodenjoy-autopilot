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
    "썰+한마디": "아래 [소재]는 남이 겪은 실제 사연이고 [사장님 한마디]는 사장님이 직접 쓴 말이에요. 본문: 첫 줄은 소재에서 제일 센 장면(남의 일이라는 게 드러나게, 예: '원목 식탁 샀는데 한 달 만에 쩍 갈라졌대'), 다음 1~2줄은 '이런 글 봤어' 식으로 내 말로 요약(원문 베끼기 금지, 남의 이야기를 사장님 경험처럼 바꾸기 금지), 그다음 사장님 한마디를 살려서(뜻은 그대로, 말투만 반말로 다듬고 내용 덧붙이기 금지), 마지막은 사람들이 한마디 하고 싶어지는 질문. 정보 댓글(posts[1])은 '원글은 여기 👉 {URL}' 한 줄만.",
    "사장님 썰": "아래 [사장님 실제 이야기] 중 최근에 안 쓴 것 하나를 골라 사장님 1인칭으로. 언제, 어디서, 누구랑, 뭐가 보였는지 한 장면만. 목록에 없는 디테일은 붙이지 않아요(지어내기 금지). 교훈 정리 말고 그때 든 생각 한 줄로 끝.",
}

# 12/12 사장님: 글에 사람 냄새가 안 나요 → 사장님 실제 이야기(topics/experience.md)를 쓰고, 말투를 사람처럼
HUMAN = """[사람이 쓴 것처럼 — 12/12 사장님]
- 정보 정리문이 아니라 사장님이 폰으로 툭 쓴 글처럼: 문장 길이 들쭉날쭉, 말끝 반복 금지(~거든, ~더라 연속 금지), 깔끔한 3단 구성 금지
- 구체적인 것 하나는 꼭: 시간(아침 7시, 퇴근길), 장소(베란다, 현관), 물건 이름, 숫자 중 하나
- 다 아는 척 금지: 헷갈렸던 것, 틀렸던 것, 귀찮은 마음 같은 솔직한 한 마디가 있으면 좋아요
- AI 티 나는 말 금지: '꿀팁', '알아보자', '정리해 봤어', '핵심은', '~하는 것이 중요해', 이모지 남발
- 1인칭 경험은 [사장님 실제 이야기]에 있는 것만. 없으면 '이런 집 많더라', '다들 이러지 않아?' 같은 관찰 시점으로"""


def due_slots(site, st):
    cfg = site.get("threads_extra") or {}
    now = now_kst()
    today = now.strftime("%Y-%m-%d")
    done = set((st.get(site["id"]) or {}).get("slots_done", []))
    out = []
    for t in cfg.get("times", ["21:30"]):
        hh, mm = map(int, t.split(":"))
        if (now.hour, now.minute) >= (hh, mm) and f"{today} {t}" not in done and now.hour - hh < 3:
            out.append(f"{today} {t}")
    return out


def make(site, st):
    from generate import THREADS_GUIDE, site_profile, th_problems, threads_hook_block, published_posts
    rec = st.get(site["id"]) or {}
    hist = rec.get("history", [])[-12:]
    used = [h.get("kind") for h in hist[-3:]]
    sys.path.insert(0, str(ROOT / "engine"))
    from generate import experiences
    import threads_sseol
    exp = experiences(site) or ""
    kinds = [k for k in KINDS if k not in ("사장님 썰", "썰+한마디") or (k == "사장님 썰" and exp.strip())]
    sseol = threads_sseol.pending_take(site["id"])
    if sseol:  # 12/12: 사장님이 한마디 단 소재가 있으면 그게 먼저
        kind = "썰+한마디"
    elif exp.strip() and "사장님 썰" not in [h.get("kind") for h in hist[-2:]]:
        kind = "사장님 썰"  # 하루 한 번꼴
    else:
        kind = next((k for k in kinds if k not in used), "투덜")
        import random  # 12/12: 순서대로만 돌지 않게 30%는 아무 종류나
        if random.random() < 0.3:
            kind = random.choice([k for k in kinds if k != "썰+한마디"])
    titles = [x["title"] for x in published_posts(site["id"])][-15:]
    prompt = "\n\n".join([
        f"[사이트]\n{site_profile(site)}", f"[지금] {now_kst():%Y-%m-%d %H:%M}",
        THREADS_GUIDE, skills.block("threads-kr"), threads_hook_block(site),
        f"[이번 글 종류: {kind}]\n{KINDS[kind]}", HUMAN,
        (f"[소재 — 남의 실제 사연, 출처 {sseol.get('source', '')}]\n{sseol['title']}\n{sseol['summary']}\n[사장님 한마디 — 사장님이 직접 쓴 말]\n{sseol['take']}" if sseol else ""),
        "[사장님 실제 이야기 — 1인칭으로 쓸 수 있는 건 이것뿐]\n" + (exp.strip() or "(없음)"),
        "[최근 사장님 썰 — 같은 이야기 반복 금지]\n" + "\n".join(h.get("first", "") for h in hist if h.get("kind") == "사장님 썰") if hist else "",
        "[이 글은 블로그 링크가 없는 수다 글이에요]\n- posts 는 2개만: 본문(200자 이내), 정보 댓글(반말 2~3줄). 대댓글·링크·{LINK}·해시태그 없음.\n"
        "- 우리 블로그 최근 글 주제 안에서 고르되, 글을 요약하지 말고 그 주제를 겪는 사람의 한 장면으로.",
        "[최근 블로그 글 제목]\n" + "\n".join(titles or ["(없음)"]),
        "[최근 수다 글 첫 줄 — 겹치지 않게]\n" + "\n".join(h.get("first", "") for h in hist) if hist else "",
        '출력 JSON: {"hooks": ["첫 줄 후보 3개"], "hook_scores": [8, 7, 9], "posts": ["본문", "정보 댓글"], "topic_tag": "주제 태그 1개"}'])
    model = (site.get("llm") or {}).get("model")
    res = llm.ask_json("너는 이 스레드 계정을 운영하는 사람이야. JSON만 출력해.", prompt, model=model, web_search=False, max_tokens=2000,
                       mock_name="threads_extra")
    posts = [p for p in (res.get("posts") or []) if p][:2]
    probs = th_problems(posts, res.get("topic_tag")) + (["링크 들어감"] if any("http" in p or "{LINK}" in p for p in (posts[:1] if sseol else posts)) else [])
    if probs:
        log("  점검 걸림 → 한 번 고치기: " + "; ".join(probs))
        res = llm.ask_json("너는 이 스레드 계정을 운영하는 사람이야. JSON만 출력해.",
                           prompt + "\n\n[고칠 점]\n" + "\n".join(probs), model=model, web_search=False, max_tokens=2000, mock_name="threads_extra")
        posts = [p for p in (res.get("posts") or []) if p][:2]
        probs = th_problems(posts, res.get("topic_tag")) + (["링크 들어감"] if any("http" in p or "{LINK}" in p for p in (posts[:1] if sseol else posts)) else [])
    if posts and not probs:
        import judge  # 12/12 독립 채점관
        posts, jrec = judge.judge_hook(site, posts, res.get("hooks"))
        if jrec and jrec.get("changed"):
            probs = th_problems(posts, res.get("topic_tag"))
    if sseol and posts:
        posts = posts[:1] + [f"원글은 여기 👉 {sseol['url']}"]  # 링크는 우리가 확인한 주소로만
        probs = [p for p in probs if p != "링크 들어감"]
    return kind, posts, res.get("topic_tag", ""), probs, (sseol or {}).get("id")


def _publish(tok, text, reply_to=None, tag=None):
    data = {"media_type": "TEXT", "text": text, "access_token": tok}
    if reply_to:
        data["reply_to_id"] = reply_to
    if tag:
        data["topic_tag"] = tag
    c = requests.post(f"{TH}/me/threads", data=data, timeout=30)
    if c.status_code >= 400 and tag:
        data.pop("topic_tag")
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
        if (site.get("threads_sseol") or {}).get("enabled") and not dry:
            import threads_sseol
            threads_sseol.due_collect(sid)
        slots = due_slots(site, st)
        if not slots:
            continue
        slot = slots[0]
        log(f"[{sid}] 수다 글 차례: {slot}")
        kind, posts, tag, probs, sseol_id = make(site, st)
        rec = st.setdefault(sid, {"slots_done": [], "history": []})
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
                ids.append(_publish(tok, posts[1], reply_to=ids[0]))
        except Exception as e:  # noqa: BLE001
            log(f"  올리기 실패: {e}")
        rec["slots_done"] = (rec["slots_done"] + [slot])[-60:]
        if ids:
            rec["history"] = (rec["history"] + [{"at": now_kst().isoformat(timespec="minutes"), "kind": kind, "ids": ids,
                                                  "first": posts[0].split("\n")[0][:60], "text": posts[0][:200]}])[-60:]
            log(f"  올림: {posts[0].splitlines()[0]}")
            if sseol_id:
                import threads_sseol
                threads_sseol.mark_used(sid, sseol_id, ids)
    if not dry:
        st["updated"] = now_kst().isoformat(timespec="minutes")
        save_json(STATE, st)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "due":
        due(dry="--dry-run" in sys.argv)
