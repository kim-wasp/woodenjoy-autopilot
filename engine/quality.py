"""글 품질 새 규칙 (2026-12-30 사장님 확정, 노션 '최종 규칙 한 장').

site.json "quality": {"plan_from": "2027-01-02", "sns_per_week": 2, "pick_ending_per_month": 2} 가 있는 사이트만 써요
(Wellness Note, 시시비비, 커먼센스, 12/31부터 우드엔조이). itinfobay 는 예전 규칙 그대로예요.

12/31 사장님 승인 '고칠 것 1~9번' (노션 '블로그 고칠 것 승인표')
- 사진과 경험을 사장님께 요구하지 않아요. 글마다 AI 가 잘하는 것(WEAPON) 하나를 넣어요
- 글 모양(SHAPES)을 돌려 써요. 제목은 세 가지만 봐요. 첫 화면에 작은 블로그가 있는 검색어만 써요
- 대표 그림은 AI 현장 사진 대신 표, 순서, 막대 그림(info_image, tools/render_info.js)
- 우드엔조이는 수익 규칙(MONEY)이 함께 들어가요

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


BLOG = """[글 규칙 — 사장님 확정 2026-12-30, 12-31. 다른 지시와 부딪히면 이 규칙이 먼저예요]
쓰기 전에
- 웹 검색으로 사람들이 실제로 묻는 말, 해 본 사람의 후기와 불만, 요즘 이슈를 확인해 reader_research 에 적어요.
- 사장님께 사진이나 경험을 기다리지 않아요. 아래 [이 글의 무기] 중 하나를 골라 이 글에서만 볼 수 있게 만들고 own_thing 에 '무엇을 몇 개 모아 어떻게 정리했는지' 적어요.
[이 글의 무기 — 하나는 반드시]
1) 실패 모음: 공개된 후기와 질문 글을 5개 넘게 읽고, 되풀이되는 실패를 셋 안팎으로 묶어요. 몇 개를 읽었는지, 그중 몇 개가 그랬는지 센 대로 적고 원문을 참고 자료에 남겨요.
2) 비교표: 제품이나 방법의 규격, 가격, 걸리는 시간을 판매 페이지와 제조사, 공공 자료에서 직접 모아 한 표로. 조회한 달을 적어요.
3) 계산표: 크기, 양, 비용을 독자가 자기 숫자로 대입할 수 있게. 계산식과 예를 두세 줄.
4) 고르는 갈림길: '이 조건이면 A, 저 조건이면 B'. 조건은 독자가 눈으로 보거나 잴 수 있는 것으로.
5) 원문 정리: 법 조문, 공공 자료, 우리 투표 결과를 직접 대조한 표.
- 하지 않은 일은 한 척하지 않아요. '써 봤더니', '제가 재 보니', '우리 손님은' 금지(확인된 [운영자 경험] 목록에 있는 것만 예외). 남의 후기는 '후기 7개 중 4개에서'처럼 남의 것으로 써요. 세지 않은 개수를 지어내지 않아요.
본문
- 첫 3~4줄 안에서 질문에 바로 답해요. 같은 답을 뒤에서 되풀이하지 않아요. 답이 끝나면 글도 끝나요.
- 짧은 문장. 비교할 것이 둘 이상이면 표, 순서가 있으면 번호 목록. 표와 칸은 이 글에 필요할 때만 넣어요.
- '자주 묻는 질문', '한눈에 정리', '3줄 요약', '체크리스트', '다음에 할 일'은 습관처럼 넣지 않아요. 앞에서 한 말을 다시 묶는 칸은 넣지 않아요.
- [이번 글의 모양]을 따르고, [최근 글의 구성]과 같은 순서, 같은 끝맺음은 피해요. '~해 보세요' 같은 지시로 습관처럼 끝내지 않아요.
- 값이 바뀌는 정보에는 기준 날짜. 사실의 근거는 법령, 공공기관, 제조사, 조사 원문을 먼저 쓰고, 후기는 후기로만 써요. 업체 홍보 글은 근거로 쓰지 않아요.
- 자료를 못 찾았다는 말은 결론이 달라질 때만 한 번.
- 우리 다른 글은 '층간소음 매트 효과'처럼 짧은 말에 링크를 걸어요. 글 제목을 문장 속에 통째로 넣지 않아요.
- 건강, 법률, 돈, 전기, 가스, 피난시설처럼 다칠 수 있는 자리의 경고는 빼지 않아요. 뻔한 면책 문장 대신 해당되는 자리에 구체적으로.
- 고객이 아는 말로. 어려운 말은 쉬운 말을 먼저 쓰고 괄호로 한 번만."""

SHAPES = {
    "비교표부터": "첫 답 두세 줄 뒤에 바로 비교표가 나와요. 표를 읽는 법과 예외만 짧게 쓰고 끝나요. 질문 칸, 요약 칸 없음.",
    "실패부터": "사람들이 가장 많이 실패한 장면으로 열고, 실패마다 왜 그랬는지와 막는 법을 붙여요. 소제목은 질문이 아니라 실패 장면으로.",
    "순서대로": "준비물 한 줄 뒤에 번호 순서가 글의 뼈대예요. 단계마다 멈춰야 할 신호를 적어요. 소제목은 둘 이하.",
    "갈림길": "독자가 자기 조건을 하나씩 확인하며 내려가요. 조건마다 짧은 소제목, 그 자리에서 답이 끝나요. 전체 표는 만들지 않아요.",
    "계산해 보기": "계산식 하나와 예 두세 개가 중심이에요. 자기 숫자를 넣는 법, 숫자가 달라지는 조건 순서로.",
    "짧은 답": "답, 이유, 예외만. 소제목 셋 이하로 짧게. 표도 목록도 꼭 필요할 때만.",
}


def scores(site):
    """12/31 승인 8번: 12/31 뒤에 올린 글의 모양, 종류별 성적. 네이버 순위 기록(14일째 확인까지 끝난 글)과 쿠팡 클릭으로만 봐요"""
    ranks = (load_json(ROOT / "status/ranks.json", {}) or {}).get("posts") or {}
    clicks = (load_json(ROOT / "status/coupang_report.json", {}) or {}).get("by_post") or {}
    out = {}
    for d in post_dirs(site["id"]):
        p = load_json(d / "post.json", {}) or {}
        seen = [c for c in (ranks.get((p.get("published") or {}).get("blog_url")) or {}).get("checks") or [] if c.get("read")]
        if not p.get("shape") or not any(c.get("day", 0) >= 14 for c in seen):
            continue
        win = any(c.get("rank") or c.get("cited") for c in seen) or (clicks.get(p.get("title")) or {}).get("clicks", 0) > 0
        for k in ("shape:" + p["shape"], "kind:" + (p.get("kind") or "main")):
            r = out.setdefault(k, {"n": 0, "win": 0})
            r["n"] += 1
            r["win"] += bool(win)
    return out


def weak(site, group):
    """네 편 넘게 올렸는데 첫 화면에도 없고 클릭도 없는 것 → 쉬어요"""
    return [k.split(":", 1)[1] for k, r in scores(site).items() if k.startswith(group + ":") and r["n"] >= 4 and r["win"] == 0]


def pick_shape(site):
    """12/31: 최근 네 글에 쓰지 않은 모양 중 하나 (기록은 post.json shape). 성적이 없는 모양은 쉬어요"""
    import random
    used = [(load_json(d / "post.json", {}) or {}).get("shape") for d in post_dirs(site["id"])][-40:]
    used = [x for x in used if x][-4:]
    return random.choice([k for k in SHAPES if k not in used and k not in weak(site, "shape")] or list(SHAPES))


TITLE = """[제목 규칙 — 사장님 확정 2026-12-31. 세 가지만 봐요]
1. 찾는 말이 맨 앞에: 사람들이 검색창에 치는 말을 그대로.
2. 궁금한 점 하나: 진짜 궁금한 질문, 손해, 반전, 비교 중 하나만. 답을 억지로 숨기지 않아요. 답이 보여도 누를 이유가 있으면 좋은 제목이에요.
3. 한 번에 읽히게: 소리 내 한 번 읽고 뜻이 통하는 자연스러운 문장. 사건, 이름, 숫자를 이어 붙이지 않아요(숫자는 많아야 하나).
- 25~40자. 본문이 답하지 않는 것, 과장, 공포, '충격', '총정리', '꿀팁'은 안 돼요.
- 좋은 예: 토마토 익혀 먹기, 기름 없이 볶으면 손해인가요? / 창틀 실리콘 곰팡이, 락스로 안 지워지면 젤은 몇 시간 둬야 하나요?
- 나쁜 예: 업무추진비 뜻 사용 기준, 대법원이 인정한 건 인원 기재, 30배는 기준 연도 변수
- 이 검색어로 웹 검색해서 지금 위에 있는 글 제목 3~5개를 top_titles 에 그대로 적고, 그 사이에 섞어 놓았을 때 누르고 싶은 후보 5개를 서로 다르게 만들어 title_candidates 에, 고른 것을 title 에."""

SERP = """[검색어 고르기 — 사장님 확정 2026-12-31]
- 넓은 말은 상황이 들어간 질문으로 좁혀요. '창틀 곰팡이 제거'(X) → '창틀 실리콘 곰팡이 락스로 안 지워질 때'(O)
- 고른 검색어로 웹 검색해서 개인 블로그나 작은 사이트의 글이 실제로 나오는지 봐요. 그 글 주소를 serp_small 에 2개 넘게 적어요. 기관, 언론, 큰 쇼핑몰만 나오면 그 검색어는 버리고 다시 골라요.
- 그 글들이 빠뜨린 것 하나를 serp_gap 에 적고, 이 글이 그것을 채워요.
- 월 검색 수가 커도 작은 블로그가 보이면 써도 되고, 작아도 같은 뜻으로 묻는 말이 여럿이면 써도 돼요."""

STRONG = """- 이 블로그 제목은 더 세게(사장님 12/20): 말하듯 툭 던지는 말투와 손해 장면을 써도 돼요. 다만 센 말이 찾는 말을 뒤로 밀거나 뜻을 흐리면 안 돼요."""

MONEY = """[수익 규칙 — 사장님 지시 2026-12-31. 애드포스트와 쿠팡 파트너스]
- 쿠팡 수수료는 링크를 누른 뒤 24시간 안에 산 모든 물건에 붙어요. 그래서 비싼 물건을 권하는 것보다, 필요한 사람이 한 번 눌러 보게 만드는 글이 이겨요. 지금까지 우리 글에서 가장 많이 눌린 것은 공구 두 개의 차이를 비교한 글이에요.
- 쿠팡 상품은 이 글의 문제를 푸는 데 필요한 것 1~3개. 규격이 맞는지 표나 조건으로 먼저 알려 주고, 그 바로 아래에 [상품 이름](cp:키)로. 비교표 아래에 한 번, 상황별로 골라 준 문장 뒤에 한 번이면 충분해요. 한 개는 꼭 있어야 하니(사장님 12/1), 살 것이 전혀 없는 주제는 처음부터 고르지 않아요.
- 값이 있는 본품(공구, 도어락, 관리용품)과 같이 쓰는 소모품을 짝지어요. 가격은 조회한 날 기준으로만 적어요(피클 제안 12/31).
- 비교, 비용, 고르는 법처럼 사기 직전에 찾는 주제를 먼저 봐요. 광고도 그런 글에 더 잘 붙는다고 알려져 있어요.
- 누를 이유를 한 줄로: '3mm 안팎 틈이면 이쪽', '지금 가격과 후기는 상품 페이지에서' 처럼 확인할 거리를 줘요. 최저가, 강력 추천, 지금 구매, 써 본 척은 금지.
- 애드포스트는 글 중간과 끝에 광고가 붙어요. 끝까지 읽을 이유가 있게 답의 이유와 예외를 뒤에 두되, 답을 뒤로 미루거나 글을 늘리지 않아요. 광고를 누르라는 말은 어떤 꼴로도 쓰지 않아요.
- 관련된 우리 글 1~2개를 읽는 흐름 안에서 이어 줘요. 살 사람은 비교 글로, 직접 못 고치는 사람은 맞춤 가구 글이나 문의로.
- 대가성 문구는 프로그램이 맨 위에 한 번 넣어요. 본문에 또 쓰지 않아요."""

THREADS = """[스레드 규칙 — 사장님 확정 2026-12-30. 다른 지시와 부딪히면 이 규칙이 먼저예요]
- 모든 문장을 친구에게 말하는 반말로. '~요', '~습니다' 금지. 한 글에 한 생각만.
- posts[0] 본문: 200자 이내, 링크와 해시태그 없음. 첫 줄은 15자 안팎으로 세게. 소식을 옮기지 말고 억울함, 분노, 손해, 부러움, 민망함 중 하나를 바로 건드려요.
  예: '국민연금 202조가 석 달 만에 증발했대' 보다 '내 노후 돈 202조, 석 달 만에 날아갔어'
- 실제로 있었던 일(기사, 공공 자료, 우리 투표 결과)이나 사장님이 준 말로만 써요. 사장님이 하지 않은 생각, 취향, 경험을 '난 ~ 쪽이야', '나도 떨려' 처럼 사장님 말로 지어내지 않아요.
- 득 보는 쪽과 손해 보는 쪽을 세우는 갈등 구도는 괜찮아요. 특정인 조롱, 욕설, 성별과 지역과 세대 비하, 정당 편들기, 확인 안 된 의혹 단정은 안 돼요.
- 끝맺음은 매번 달라요. 겪은 일을 묻기, 한마디 툭 던지고 끝내기, 사실 하나로 끝내기를 섞어요. '댓글 달아줘', '공감하면', '어떻게 생각해?' 금지.
- 블로그 글을 요약하지 않아요(사장님 12/31). 스레드만 읽어도 끝나는 다른 이야기예요. 이번 주에 실제로 화제가 된 일이나, 사람들이 후기와 질문 글에서 되풀이해 겪는 한 장면으로 써요. 블로그 내용은 댓글과 대댓글에만.
- posts[1] 댓글: 덧붙이고 싶은 말 한두 줄. 번호를 붙인 요약, 기사 정리 금지.
- posts[2] 대댓글: 한 줄 + {LINK}.
- AI 티 금지: 'X가 아니라 Y야' 대구, 혼자 묻고 답하기, 결산하는 마무리, 대시, 줄마다 이모지, '꿀팁', '댓글에 적어둘게'.
- hooks 에 서로 다른 첫 줄 후보 3개. topic_tag 는 사람들이 실제로 찾는 넓은 주제 1개(# 없이, 20자 이내, 마침표 금지)."""

ACCOUNT = {  # 2027-01-01 사장님 승인 '스레드 계정별 규칙' (노션). 공통 규칙 위에 계정마다 하나씩 더해요
    "woodenjoy": """[이 계정의 규칙 — 우드엔조이. 목적은 쿠팡 클릭과 가구 문의. 사장님 확정 2027-01-01]
- 읽는 사람은 집을 직접 고치려는 사람. 도구와 부자재를 잘못 사서 겪는 장면만 써요. 건드릴 마음은 헛돈 쓴 억울함.
- 한 글에 물건 하나, 실패 장면 하나. 공개된 후기에서 되풀이되는 실패를 남의 일로 써요('이런 집 많더라'). 직접 겪은 것처럼 쓰지 않아요.
- 사장님 이야기는 적어 준 기록에 있는 것만. 가구 이야기일 때만 맞춤 주문을 받는다는 말을 한 줄.
- 끝맺음은 그런 일을 겪었는지 묻기. 사실만 묻는 퀴즈('답은 물 1리터?')로 쓰지 않아요.
- 첫 줄 예: 문풍지 두껍다고 좋은 거 아니야 / 베어툴 싸다고 담았지? 배터리 없어""",
    "sisibibi": """[이 계정의 규칙 — 시시비비. 목적은 사이트 방문. 사장님 확정 2027-01-01]
- 읽는 사람은 내 돈과 권리가 궁금한 20~50대. 첫 줄에 내 돈, 내 동네, 내 권리가 어떻게 달라지는지 써요. 건드릴 마음은 손해와 분노.
- 기사나 공공 자료에서 확인한 사실만. 득 보는 쪽과 손해 보는 쪽을 세우되 정당 편은 들지 않아요.
- 끝맺음은 사실 하나로. '이거 맞아?', '이래도 돼?' 로 끝내지 않아요(답글이 거의 없었어요).
- 첫 줄 예: 174곳 중 우리 동네는 6곳 / 올해 코인에서 깨진 돈, 공제 0원이야""",
    "infobay": """[이 계정의 규칙 — 커먼센스. 목적은 투표 참여. 사장님 확정 2027-01-01]
- 읽는 사람은 경조사와 회사생활이 헷갈리는 20~40대. 나만 이상한가 싶은 상황만 써요. 건드릴 마음은 민망함과 서운함.
- 정답이 없고 양쪽 다 할 말이 있는 상황. 누가, 어디서, 무엇 때문에를 두 문장 안에. 지어낸 내 경험담으로 쓰지 않아요.
- 우리 투표 결과를 쓸 때는 참여 인원을 함께 적어요.
- 이 글은 '둘 중 하나 고르기'로 끝내지 않아요(고르기는 매일 투표가 맡아요).""",
}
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
    acc = ("\n\n" + ACCOUNT[site["id"]]) if site["id"] in ACCOUNT else ""
    return THREADS + acc + ("\n- 이번 글은 '둘 중 하나 고르기'로 끝내지 않아요(한 달 두 번을 다 썼어요)." if left == 0 else
                      f"\n- '둘 중 하나 고르기'로 끝내는 글은 한 달에 두 번까지예요(이번 달 {left}번 남음). 꼭 어울릴 때만 써요.")


def recent_shapes(site, n=3, skip=None):
    rows = []
    for d in reversed(post_dirs(site["id"])):
        if skip and d.name == str(skip).split("/")[-1]:
            continue  # 1/1: 방금 쓴 글을 자기 자신과 비교해 "똑같다"고 떨어뜨렸어요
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
    shape = site.get("_shape") or pick_shape(site)
    site["_shape"] = shape
    stage = (site.get("monetization") or {}).get("stage", "pre_adsense")
    return "\n\n".join(x for x in [
        BLOG, f"[이번 글의 모양: {shape}]\n{SHAPES[shape]}", SERP,
        TITLE + ("\n" + STRONG if site.get("title_edge") == "strong" else ""),
        "제휴 링크와 광고 문구는 넣지 않아요(애드센스 승인 전)." if stage == "pre_adsense" else MONEY,
        ("[이미 답한 질문 — 같은 검색어나 같은 뜻의 질문으로 새 글을 쓰지 않아요. 같으면 점검에서 떨어져요]\n" + "\n".join(f"- {k}: {t}" for k, t in a[-80:])) if a else "",
        ("[최근 글의 구성 — 이것과 다르게]\n" + "\n".join(s)) if s else ""] if x)


def drop_shari(rules):
    """스하리 품앗이 글의 성적에서 나온 규칙은 글쓰기에 쓰지 않아요 (글이 좋아서 나온 숫자가 아니라서)"""
    return [r for r in rules or [] if not SHARI.search(r) and not re.search(r"1인칭|내 경험|두 번째 줄", r)]


NUM = re.compile(r"\d[\d,.]*(?:\s*[~\-]\s*\d[\d,.]*)?")
FAKE = re.compile(r"(제가|저는|저희가|직접) ?(써|재|해|붙여|발라|설치해|사용해) ?(보니|봤더니|봤는데|본 결과)|내돈내산")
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
    if md and post.get("shape"):  # 12/31 뒤에 만든 글부터
        if not (post.get("own_thing") or "").strip():
            out.append("블로그: 이 글의 무기(own_thing)가 비었어요 → 실패 모음, 비교표, 계산표, 갈림길, 원문 정리 중 하나를 본문에 만들고 적기")
        if not load_site(site["id"]).get("experience_file") and FAKE.search(re.sub(r"[‘'“\"「][^\n]{1,80}?[’'”\"」]", "", md)):
            out.append(f"블로그: 해 본 척하는 말이 있어요 '{FAKE.search(md).group(0)}' → 남의 후기는 남의 것으로 쓰기")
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


MINOR = "(작은 것) "  # 한 번은 고쳐 보되, 남아도 점검 실패로 치지 않아요 (1/1)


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
{chr(10).join(recent_shapes(site, skip=res.get("_id"))) or '(없음)'}

[이미 답한 질문]
{chr(10).join(f'- {k}: {t}' for k, t in answered(site, skip=res.get('_id'))[-80:]) or '(없음)'}

처음 읽는 사람으로서 아래를 봐요. 분명히 걸리는 것만 적고, 취향은 적지 않아요.
1. 제목만 한 번 읽고 무슨 답을 얻을지 알 수 있나. 본문이 그 답을 주나
2. 첫 3~4줄(한 줄 결론 칸 포함)에 답이 있나
3. 이 글에만 있는 것이 본문에 실제로 있나 (여러 후기를 세어 묶은 실패 모음 / 규격과 가격 비교표 / 계산표 / 조건별 갈림길 / 원문 대조 / 투표 / 편집자 견해). 실제 사진이나 직접 경험이 없는 것은 문제로 적지 않아요
4. 최근 글과 소제목 순서나 끝맺음이 거의 같지 않나
5. 빼도 뜻이 그대로인 문장, 같은 답을 되풀이한 문장, 사람이 쓰지 않을 문장이 있나 (가장 심한 것 3개까지, 원문 그대로 인용)
6. 깨진 글자, 문장 속에 통째로 박힌 다른 글 제목이 있나
7. 이미 답한 질문과 같은 뜻의 글인가
8. 스레드가 운영자가 하지 않은 생각이나 경험을 지어내 말하나
'편집자 생각' 칸은 사장님 견해라 말투와 주장은 건드리지 않아요.

must 는 그대로 올리면 안 되는 것에만 true: 제목의 질문에 본문이 답하지 않음, 답이 첫머리에 없음, 사실이 틀리거나 서로 어긋남, 근거 없이 단정, 지어낸 경험, 깨진 글자, 이미 답한 글과 같은 글. 군더더기 문장, 되풀이, 말투, 끝맺음은 false.

출력 JSON: {{"issues": [{{"must": true, "where": "제목|블로그|스레드|겹침", "problem": "무엇이 문제인지 한 줄", "fix": "어떻게 고칠지 한 줄"}}]}} 문제가 없으면 {{"issues": []}}"""
    for i in range(2):
        try:
            r = llm.ask_json("너는 이 글을 쓰지 않은 까다로운 독자야. 한국어로, JSON만 출력해.", prompt, model=READER_MODEL,
                             web_search=False, max_tokens=4000, mock_name="reader_check")
            break
        except Exception as e:  # noqa: BLE001
            log(f"  ::warning::처음 읽는 사람 점검 실패 {i + 1}번째: {str(e)[:120]}")
    else:
        return [MINOR + "블로그: 처음 읽는 사람 점검을 못 했어요"]  # 1/1: 점검 도구의 오류로 글을 떨어뜨리지 않아요
    out = []
    for x in (r.get("issues") or [])[:8]:
        w = x.get("where") if x.get("where") in ("제목", "블로그", "스레드", "겹침") else "블로그"
        out.append(("" if x.get("must") else MINOR) + f"{w}: {x.get('problem', '')} → {x.get('fix', '')}")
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
    for s in ("woodenjoy", "forsmartlife", "sisibibi", "infobay"):
        st = load_site(s)
        print(s, json.dumps({"성적": scores(st), "on": on(st), "plan_only": plan_only(st), "이번 주 스레드": sns_week_count(s, now_kst()), "고르기 남음": picks_left(st)}, ensure_ascii=False))
