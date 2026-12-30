"""글 품질 새 규칙 (2026-12-30 사장님 확정, 노션 '최종 규칙 한 장').

site.json "quality": {"plan_from": "2027-01-02", "sns_per_week": 2, "pick_ending_per_month": 2} 가 있는 사이트만 써요
(Wellness Note, 시시비비, 커먼센스). 우드엔조이와 다른 사이트는 예전 규칙 그대로예요.

바뀐 점
- 글, 제목, 스레드 지시문을 겹치거나 부딪히는 것 없이 한 벌로 (예전: 여덟 묶음이 서로 다른 말을 했어요)
- 정해진 칸(자주 묻는 질문, 한눈에 정리, 다음에 할 일)과 표, 최소 글자 수를 강제하지 않아요
- 이미 답한 질문은 새로 쓰지 않아요 (메인 검색어가 같으면 점검 실패)
- 제목 채점에 '한 번 읽고 뜻이 통하나'를 넣고, 안 통하면 탈락
- 글을 쓰지 않은 다른 모델이 처음 읽는 사람으로 여섯 가지를 봐요 (reader_check)
- plan_from 뒤에는 사장님이 고른 주제(ideas.json 의 mine)가 있을 때만 정기 글을 만들어요
"""
import json
import os
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import KST, ROOT, load_json, load_site, log, now_kst, post_dirs  # noqa: E402

READER_MODEL = os.environ.get("READER_MODEL", "claude-opus-5-5")


def cfg(site):
    return site.get("quality") or {}


def on(site):
    return bool(cfg(site))


def plan_only(site):
    """사장님이 고른 주제로만 쓰는 때인지"""
    d = cfg(site).get("plan_from")
    return bool(d) and f"{now_kst():%Y-%m-%d}" >= d


BLOG = """[글 규칙 — 사장님 확정 2026-12-30. 다른 지시와 부딪히면 이 규칙이 먼저예요]
쓰기 전에
- 웹 검색으로 사람들이 실제로 묻는 말, 해 본 사람의 후기와 불만, 요즘 이슈를 확인해 reader_research 에 적어요. 후기에서 나온 실패를 글이 미리 막아 줘요.
- 이 글에만 있는 것을 하나 정해 own_thing 에 적어요: 직접 잰 값, 사진, 우리 투표 결과 / 법 조문이나 공공 자료 원문을 직접 정리하거나 계산한 표 / 사장님 견해. 받은 자료에 없는 측정이나 투표를 지어내지 않아요.
본문
- 첫 3~4줄 안에서 질문에 바로 답해요. 같은 답을 뒤에서 되풀이하지 않고, 뒤에는 이유, 예외, 하는 방법만 써요.
- 답이 끝나면 글도 끝나요. 글자 수를 채우려고 늘리지 않아요. 긴 서술 문단 대신 짧은 문장, 비교할 것이 둘 이상이면 표, 순서가 있으면 번호 목록.
- '자주 묻는 질문', '한눈에 정리', '다음에 할 일' 같은 칸은 이 글에 정말 필요할 때만 넣어요. 앞에서 한 말을 다시 묶는 칸은 넣지 않아요.
- 글마다 구성과 끝맺음이 달라야 해요. [최근 글의 구성]과 같은 순서, 같은 끝맺음은 피해요. '오늘 할 일은', '~해 보세요' 같은 지시로 습관처럼 끝내지 않아요.
- 값이 바뀌는 정보에는 기준 날짜를 적어요. 출처는 법령, 정부, 공공기관, 학회, 조사 원문을 먼저 쓰고, 같은 내용의 기사를 여러 개 늘어놓지 않아요. 법무법인 홍보 글, 질문 게시판, 개인 블로그는 출처로 쓰지 않아요.
- 자료를 못 찾았다는 말은 그것 때문에 결론이 달라질 때만 한 번 써요. '한계도 있어요', '확인하지 못해' 같은 조사 메모는 독자에게 필요 없어요.
- 우리 다른 글은 '층간소음 매트 효과'처럼 짧은 말에 링크를 걸어요. 글 제목을 문장 속에 통째로 넣지 않아요.
- 건강, 법률, 돈 이야기에서 전문가에게 가야 하는 경계는 빼지 않아요. 다만 뻔한 면책 문장을 끝에 덧붙이지 말고, 해당되는 자리에 구체적으로 써요.
- 고객이 아는 말로 써요. 어려운 말은 쉬운 말을 먼저 쓰고 괄호로 한 번만."""

TITLE = """[제목 규칙 — 사장님 확정 2026-12-30]
- 순서는 '찾는 말 + 궁금한 말'. 사람들이 검색창에 치는 말을 맨 앞에 그대로 두고, 뒤에는 긴장감 하나(손해, 반전, 갈등, 진짜 궁금한 질문 중 하나)만 붙여요.
- 소리 내 한 번 읽고 뜻이 바로 통해야 해요. 사건, 이름, 숫자를 여러 개 이어 붙이지 않아요. 숫자는 많아야 하나.
- 25~40자. 날짜, 회차, 사이트 이름, '총정리', '알아보기', '모든 것', '꿀팁' 은 넣지 않아요.
- 본문이 실제로 답하는 것만 약속해요. 과장, 공포, '충격', '역대급' 금지. 날카롭게 쓰되 본문은 차분하게.
- 좋은 예: 토마토 익혀 먹기, 기름 없이 볶으면 손해인가요? / 일몰법 뜻, 기한 지나면 저절로 사라지나요?
- 나쁜 예: 업무추진비 뜻 사용 기준, 대법원이 인정한 건 인원 기재, 30배는 기준 연도 변수 (뜻이 안 통해요)
- 상위 글 제목 3~5개를 웹 검색으로 보고 title_research 에 우리가 다르게 갈 점을 한 줄로. 후보 5개를 서로 다르게 만들어 title_candidates 에, 가장 누르고 싶은 것을 title 에."""

THREADS = """[스레드 규칙 — 사장님 확정 2026-12-30. 다른 지시와 부딪히면 이 규칙이 먼저예요]
- 모든 문장을 친구에게 말하는 반말로. '~요', '~습니다' 금지. 한 글에 한 생각만.
- posts[0] 본문: 200자 이내, 링크와 해시태그 없음. 첫 줄은 15자 안팎으로 세게. 소식을 옮기지 말고 억울함, 분노, 손해, 부러움, 민망함 중 하나를 바로 건드려요.
  예: '국민연금 202조가 석 달 만에 증발했대' 보다 '내 노후 돈 202조, 석 달 만에 날아갔어'
- 실제로 있었던 일(기사, 공공 자료, 우리 투표 결과)이나 사장님이 준 말로만 써요. 사장님이 하지 않은 생각, 취향, 경험을 '난 ~ 쪽이야', '나도 떨려' 처럼 사장님 말로 지어내지 않아요.
- 득 보는 쪽과 손해 보는 쪽을 세우는 갈등 구도는 괜찮아요. 특정인 조롱, 욕설, 성별과 지역과 세대 비하, 정당 편들기, 확인 안 된 의혹 단정은 안 돼요.
- 끝맺음은 매번 달라요. 겪은 일을 묻기, 한마디 툭 던지고 끝내기, 사실 하나로 끝내기를 섞어요. '댓글 달아줘', '공감하면', '어떻게 생각해?' 금지.
- posts[1] 댓글: 덧붙이고 싶은 말 한두 줄. 번호를 붙인 요약, 기사 정리 금지.
- posts[2] 대댓글: 한 줄 + {LINK}.
- AI 티 금지: 'X가 아니라 Y야' 대구, 혼자 묻고 답하기, 결산하는 마무리, 대시, 줄마다 이모지, '꿀팁', '댓글에 적어둘게'.
- hooks 에 서로 다른 첫 줄 후보 3개. topic_tag 는 사람들이 실제로 찾는 넓은 주제 1개(# 없이, 20자 이내, 마침표 금지)."""

PICK_END = re.compile(r"\bvs\b|어느 쪽|어느 편|둘 중|아니면|골라", re.I)
SHARI = re.compile(r"스하리|반하리|맞팔|갚을게|갚기|리포스트")


def last_lines(text, n=2):
    return " ".join([x for x in (text or "").strip().split("\n") if x.strip()][-n:])


def picks_left(site):
    """둘 중 하나 고르기로 끝낸 글: 최근 30일에 몇 번 더 쓸 수 있나 (매일 투표는 세지 않아요)"""
    cap = cfg(site).get("pick_ending_per_month", 2)
    since = now_kst() - timedelta(days=30)
    start = cfg(site).get("since", "2026-12-30")
    n = 0
    for d in post_dirs(site["id"]):
        p = load_json(d / "post.json", {}) or {}
        at = (p.get("published") or {}).get("threads_at") or ""
        if at[:10] >= start and at and datetime.fromisoformat(at).astimezone(KST) > since \
                and PICK_END.search(last_lines(((p.get("threads") or {}).get("posts") or [""])[0])):
            n += 1
    return max(0, cap - n)


def threads_block(site):
    left = picks_left(site)
    return THREADS + ("\n- 이번 글은 '둘 중 하나 고르기'로 끝내지 않아요(한 달 두 번을 다 썼어요)." if left == 0 else
                      f"\n- '둘 중 하나 고르기'로 끝내는 글은 한 달에 두 번까지예요(이번 달 {left}번 남음). 꼭 어울릴 때만 써요.")


def recent_shapes(site, n=3):
    rows = []
    for d in reversed(post_dirs(site["id"])):
        f = d / "article.md"
        if not f.exists():
            continue
        md = re.split(r"^## 참고 자료", f.read_text(encoding="utf-8"), flags=re.M)[0]
        hs = re.findall(r"^## (.+)$", md, flags=re.M)
        if not hs:
            continue
        body = [x for x in re.sub(r"<[^>]+>", "", md).split("\n") if x.strip()]
        rows.append(f"- 소제목: {' / '.join(hs)}\n  끝 문장: {body[-1][-90:] if body else ''}")
        if len(rows) >= n:
            break
    return rows


def _norm(s):
    return re.sub(r"[\s,.?!'\"]", "", s or "").lower()


def answered(site, skip=None):
    """이미 답한 질문 (메인 검색어 → 제목)"""
    out = []
    for d in post_dirs(site["id"]):
        p = load_json(d / "post.json", {}) or {}
        if p.get("rush") or p.get("kind") == "issue" or (skip and p.get("id") == skip):
            continue
        k = (p.get("keywords") or {}).get("main")
        if k:
            out.append((k, p.get("title", "")))
    return out


def blog_block(site):
    """build_prompt 에서 예전 묶음(STAGE, READER, SEARCH, TITLE, EDGE) 대신 들어가요"""
    a = answered(site)
    s = recent_shapes(site)
    return "\n\n".join(x for x in [
        BLOG, TITLE,
        "제휴 링크와 광고 문구는 넣지 않아요(애드센스 승인 전)." if (site.get("monetization") or {}).get("stage", "pre_adsense") == "pre_adsense" else "",
        ("[이미 답한 질문 — 같은 검색어나 같은 뜻의 질문으로 새 글을 쓰지 않아요. 같으면 점검에서 떨어져요]\n" + "\n".join(f"- {k}: {t}" for k, t in a[-80:])) if a else "",
        ("[최근 글의 구성 — 이것과 다르게]\n" + "\n".join(s)) if s else ""] if x)


def drop_shari(rules):
    """스하리 품앗이 글의 성적에서 나온 규칙은 글쓰기에 쓰지 않아요 (글이 좋아서 나온 숫자가 아니라서)"""
    return [r for r in rules or [] if not SHARI.search(r) and not re.search(r"1인칭|내 경험|두 번째 줄", r)]


NUM = re.compile(r"\d[\d,.]*(?:\s*[~\-]\s*\d[\d,.]*)?")
NOTFOUND = re.compile(r"(찾지|확인하지|확인을) 못")


def rule_issues(site, post, md):
    """코드로 잴 수 있는 것 (LLM 안 써요)"""
    out = []
    t = post.get("title", "")
    if not 18 <= len(t) <= 42:
        out.append(f"제목: {len(t)}자 (25~40자로)")
    if len(NUM.findall(t)) > 1:
        out.append(f"제목: 숫자가 {len(NUM.findall(t))}개 (하나만 남기기)")
    k = _norm((post.get("keywords") or {}).get("main"))
    if k and k not in _norm(t)[:len(k) + 6]:
        out.append(f"제목: 찾는 말 '{(post.get('keywords') or {}).get('main')}' 이 맨 앞에 없어요")
    if k and md:
        dup = next((x for x in answered(site, skip=post.get("id")) if _norm(x[0]) == k), None)
        if dup and not (post.get("published") or {}).get("blog"):
            out.append(f"겹침: 이미 답한 검색어예요 ('{dup[0]}': {dup[1]}) → 새 글 대신 그 글을 고치기")
    if md:
        n = len(NOTFOUND.findall(md))
        if n > 1:
            out.append(f"블로그: 자료를 못 찾았다는 말이 {n}번 (결론이 달라지는 것 하나만 남기고 빼기)")
        body = re.split(r"^## 참고 자료", md, flags=re.M)[0]
        for line in body.split("\n"):
            if re.match(r"\s*([-*]|\d+\.)\s*\[", line):
                continue  # 목록으로 따로 건 링크는 제목 그대로여도 돼요
            for a in re.findall(r"(?<!!)\[([^\]\[]+)\]\(https?://", line):
                if len(a) > 24:
                    out.append(f"블로그: 문장 속 링크 글자가 너무 길어요 '{a[:30]}…' → 짧은 말로")
    th = (post.get("threads") or {}).get("posts") or []
    if len(th) > 1 and len(re.findall(r"^\s*(\d+[.)]|[①-⑨])", th[1], flags=re.M)) >= 2:
        out.append("스레드: 댓글이 번호 붙인 요약이에요 → 덧붙이고 싶은 말 한두 줄로")
    if th and not (post.get("published") or {}).get("threads") and PICK_END.search(last_lines(th[0])) and picks_left(site) == 0:
        out.append("스레드: '둘 중 하나 고르기' 끝맺음은 이번 달에 다 썼어요 → 다른 끝맺음으로")
    return out


def reader_check(site, res, md):
    """글을 쓰지 않은 다른 모델이 처음 읽는 사람으로 여섯 가지를 봐요. 고칠 것만 돌려줘요"""
    if not md or os.environ.get("MOCK_LLM"):
        return []
    import llm
    th = (res.get("threads") or {}).get("posts") or []
    prompt = f"""[제목] {res.get('title')}
[이 글에만 있다고 한 것] {res.get('own_thing') or '(적지 않음)'}
[한 줄 결론 칸] {res.get('conclusion') or '(없음)'}
[본문]
{md[:14000]}

[스레드]
{chr(10).join('--- ' + x for x in th) or '(없음)'}

[최근 글 세 편의 구성]
{chr(10).join(recent_shapes(site)) or '(없음)'}

[이미 답한 질문]
{chr(10).join(f'- {k}: {t}' for k, t in answered(site, skip=res.get('_id'))[-80:]) or '(없음)'}

처음 읽는 사람으로서 아래를 봐요. 분명히 걸리는 것만 적고, 취향은 적지 않아요.
1. 제목만 한 번 읽고 무슨 답을 얻을지 알 수 있나. 본문이 그 답을 주나
2. 첫 3~4줄(한 줄 결론 칸 포함)에 답이 있나
3. 이 글에만 있는 것이 본문에 실제로 있나 (직접 잰 값, 사진, 투표 / 원문을 직접 정리하거나 계산한 표 / 편집자 견해)
4. 최근 글과 소제목 순서나 끝맺음이 거의 같지 않나
5. 빼도 뜻이 그대로인 문장, 같은 답을 되풀이한 문장, 사람이 쓰지 않을 문장이 있나 (가장 심한 것 3개까지, 원문 그대로 인용)
6. 깨진 글자, 문장 속에 통째로 박힌 다른 글 제목이 있나
7. 이미 답한 질문과 같은 뜻의 글인가
8. 스레드가 운영자가 하지 않은 생각이나 경험을 지어내 말하나
'편집자 생각' 칸은 사장님 견해라 말투와 주장은 건드리지 않아요.

출력 JSON: {{"issues": [{{"where": "제목|블로그|스레드|겹침", "problem": "무엇이 문제인지 한 줄", "fix": "어떻게 고칠지 한 줄"}}]}} 문제가 없으면 {{"issues": []}}"""
    try:
        r = llm.ask_json("너는 이 글을 쓰지 않은 까다로운 독자야. 한국어로, JSON만 출력해.", prompt, model=READER_MODEL,
                         web_search=False, max_tokens=2500, mock_name="reader_check")
    except Exception as e:  # noqa: BLE001
        log(f"  처음 읽는 사람 점검 실패: {str(e)[:120]}")
        return ["블로그: 처음 읽는 사람 점검을 못 했어요 (다시 만들기로 한 번 더)"]
    out = []
    for x in (r.get("issues") or [])[:8]:
        w = x.get("where") if x.get("where") in ("제목", "블로그", "스레드", "겹침") else "블로그"
        out.append(f"{w}: {x.get('problem', '')} → {x.get('fix', '')}")
    return out


def sns_week_count(site_id, now, days=6.5):
    """최근 일주일 스레드에 올린 글 수 (블로그 연결, 사장님 글감). 매일 투표와 스하리는 세지 않아요"""
    start = datetime.fromisoformat((cfg(load_site(site_id)).get("since") or "2026-12-30") + "T00:00").replace(tzinfo=KST)
    since, n = max(start, now - timedelta(days=days)), 0  # 새 횟수를 정한 날부터 세요
    for d in post_dirs(site_id):
        p = load_json(d / "post.json", {}) or {}
        at = (p.get("published") or {}).get("threads_at")
        if at and not p.get("rush") and datetime.fromisoformat(at).astimezone(KST) > since:
            n += 1
    for h in ((load_json(ROOT / "status/threads_extra.json", {}) or {}).get(site_id) or {}).get("history", []):
        if h.get("at") and datetime.fromisoformat(h["at"]).astimezone(KST) > since:
            n += 1
    return n


def sns_full(site, now):
    cap = cfg(site).get("sns_per_week")
    return bool(cap) and sns_week_count(site["id"], now) >= cap


if __name__ == "__main__":  # 확인용: 사이트별 지금 상태
    for s in ("forsmartlife", "sisibibi", "infobay"):
        st = load_site(s)
        print(s, json.dumps({"on": on(st), "plan_only": plan_only(st), "이번 주 스레드": sns_week_count(s, now_kst()), "고르기 남음": picks_left(st)}, ensure_ascii=False))
