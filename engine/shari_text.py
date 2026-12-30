"""스하리 모집 글과 그 댓글 답글 문구를 조각으로 조합해요 (2026-12-14 사장님: 똑같은 글이 올라가지 않게, 사람처럼).

12/14 스레드 실제 모집 글을 읽고 정리한 것:
- 잘 되는 모집 글은 짧고, 첫 줄이 그 사람 얘기(사진, 하루, 관심사)이고, 끝에 스하리 하면 반하리 갈게가 붙어요
- 주제 태그 '스하리 1000명 프로젝트' 같은 걸 달아서 모집 글끼리 모이는 곳에 노출돼요
- 글쓴이가 댓글마다 짧게 답해요(고마워, 반하리 달려갈게, 자주 보자). 말투와 이모지가 매번 조금씩 달라요

12/27 사장님: 맨날 하던 얘기 또 하지 말고 새로운 얘기를 해 봐 → fresh_post() 가 매번 새 소재로 Claude 에게 짧게 쓰게 해요.
소재는 그날 날짜와 계절, 그 계정의 실제 최근 글 주제, 팔로워 숫자, 갈리는 질문 중 최근 3번과 다른 종류를 골라요.
지난 모집 글과 소재, 첫 줄, 말버릇이 겹치면 다시 쓰고, 그래도 안 되면 아래 조각 조합(post_text)으로 대신해요.
"""
import hashlib
import random

# 계정 성격별 첫 줄(훅). 마지막에 물음이나 감탄이 오게
HOOKS = {
    "woodenjoy": [
        "집 고치는 얘기 좋아하는 사람 모여 봐",
        "셀프 인테리어 하는 친구 찾는 중",
        "주말마다 공구 들고 사는 사람 손",
        "실리콘 쏘다가 바닥까지 칠한 사람 나만 아니지?",
        "원목 가구 만드는 사람이야, 나무 냄새 좋아하는 사람 있어?",
        "살림하다 고장 난 거 혼자 고쳐 본 사람?",
        "벽에 못 하나 박는 것도 일이더라",
        "집 고치다 막히면 같이 머리 맞대자",
    ],
    "infobay": [
        "이거 나만 이상해? 싶은 얘기 같이 할 사람",
        "회사, 결혼식, 층간소음 얘기에 할 말 많은 사람 모여",
        "갈리는 상식 얘기 매일 올리는 중",
        "오늘 하루 제일 어이없던 일 하나씩 적고 가",
        "축의금 얼마 내는지로 싸워 본 사람?",
        "퇴근길에 생각 많아지는 사람 손",
        "다들 이럴 때 어떻게 해? 매일 하나씩 물어보는 계정이야",
        "아는 척하기 좋은 생활 상식 모으는 중",
        "답 없는 고민 같이 떠드는 거 좋아해",
        "오늘도 별거 아닌 걸로 진지해지는 중",
        "사소한데 은근 갈리는 얘기 좋아하는 사람?",
        "출근하자마자 퇴근하고 싶은 사람 여기 모여",
    ],
    "sisibibi": [
        "뉴스 보고 할 말 많은 사람 모여 봐",
        "정치 얘기 싸우지 않고 할 수 있는 사람?",
        "오늘 뉴스 중에 제일 열받은 거 하나 적고 가",
        "판결, 법안, 정책 얘기 매일 정리하는 중",
        "뉴스 제목만 보고 헷갈렸던 사람 손",
        "찬반 갈리는 이슈 짧게 정리해 주는 계정이야",
        "진보든 보수든 얘기 나누는 거 좋아해",
        "오늘 국회에서 뭐 했는지 궁금한 사람?",
        "기사 읽다가 그래서 뭐가 바뀐다는 거지 싶을 때 있지",
        "시사 얘기 편하게 하는 친구 찾는 중",
        "뉴스 보다 혈압 오른 사람 모여",
        "쟁점만 쏙 골라 정리하는 중이야",
    ],
}

# 12/14 전까지 돌려 쓰던 고정 문구(같은 첫 줄이 바로 또 나오지 않게 피해요)
OLD_TEXTS = {
    "woodenjoy": ["오늘도 경첩이랑 싸운 사람 손\n스하리 해 주면 반하리 꼭 갈게", "셀프 인테리어 하는 친구 찾는 중\n스하리 남기면 반하리 갈게",
                  "살림하다 고장 난 거 혼자 고쳐 본 사람?\n스하리 하면 반하리 갈게", "집 고치는 얘기 좋아하는 사람 모여 봐\n스하리 하면 반하리 바로 갈게"],
    "infobay": ["회사, 결혼식, 층간소음 얘기에 할 말 많은 사람 모여\n스하리 남기면 반하리 꼭 갈게", "갈리는 상식 얘기 매일 올리는 중\n스하리 해 주면 반하리 바로 갈게",
                "오늘 하루 제일 어이없던 일 하나씩 적고 가\n스하리 하면 반하리 갈게", "이거 나만 이상해? 싶은 얘기 같이 할 사람\n스하리 하면 반하리 갈게"],
    "sisibibi": ["정치 얘기 싸우지 않고 할 수 있는 사람?\n스하리 남기면 반하리 꼭 갈게", "오늘 뉴스 중에 제일 열받은 거 하나 적고 가\n스하리 하면 반하리 갈게",
                 "판결, 법안, 정책 얘기 매일 정리하는 중\n스하리 해 주면 반하리 바로 갈게", "뉴스 보고 할 말 많은 사람 모여 봐\n스하리 하면 반하리 갈게"],
}

# 스하리 부탁 줄
ASKS = [
    "스하리 하면 반하리 갈게",
    "스하리 남겨 주면 반하리로 갚을게",
    "스하리 해 주면 반하리 바로 갈게",
    "스하리 하고 가면 반하리 꼭 갈게",
    "스하리 부탁해, 반하리 달려갈게",
    "댓글로 스하리 남겨 줘, 반하리 갈게",
    "스하리 오면 반하리 무조건 간다",
    "스하리 환영, 반하리 약속",
    "같이 스하리 하자, 반하리 갈게",
    "스하리 한 번씩 부탁해, 반하리 하러 갈게",
]

# 끝 줄(없을 때도 있어요)
CLOSERS = {
    "woodenjoy": ["집 고치다 막히면 댓글로 물어봐도 돼", "다음엔 실패담도 같이 나누자", "나무 얘기는 자신 있어",
                  "공구 추천도 받아", "같이 집 예쁘게 만들어 보자", "셀프 수리 얘기 자주 올릴게"],
    "infobay": ["반대 의견도 환영", "같이 떠들자", "소소한 얘기 자주 올릴게", "편하게 놀러 와",
                "댓글 다 읽어", "오래 보자"],
    "sisibibi": ["진보든 보수든 다 환영", "싸움 말고 대화하자", "반대 의견도 환영", "쟁점 정리 자주 올릴게",
                 "편하게 한마디씩 해 줘", "오래 보자"],
}

EMOJI = ["🔥", "🙌", "💛", "🤝", "✨", "😊", "🫶", "👋", ""]

# 12/14 검색에서 모집 글이 많이 달고 있던 주제 태그(무게: 앞쪽을 더 자주)
TOPIC_TAGS = [("스하리 1000명 프로젝트", 5), ("스하리 반하리", 2), ("스레드 1000명 프로젝트", 2), ("맞팔 스하리", 1)]


def _rng(*parts):
    """같은 날 같은 계정이면 같은 결과(다시 돌려도 바뀌지 않게), 날이 바뀌면 달라져요."""
    h = hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()
    return random.Random(int(h[:16], 16))


def post_time(sid, date, start=(19, 0), end=(21, 40)):
    """그날 모집 글을 올릴 시각(시, 분). 매일 조금씩 달라요."""
    r = _rng("shari-time", sid, date)
    a, b = start[0] * 60 + start[1], end[0] * 60 + end[1]
    m = r.randint(a, b)
    return divmod(m, 60)


def post_text(sid, date, used_texts, recent_texts=()):
    """모집 글 한 개. used_texts 에 있는 문구는 다시 안 쓰고, 최근 글에 쓴 첫 줄(훅)과 부탁 줄도 피해요."""
    r = _rng("shari-post", sid, date)
    used = set(used_texts)
    recent = "\n".join(recent_texts)
    hooks = [h for h in HOOKS[sid] if h not in recent] or HOOKS[sid]
    asks = [a for a in ASKS if a not in recent] or ASKS
    for _ in range(200):
        hook, ask = r.choice(hooks), r.choice(asks)
        e1, e2 = r.sample([e for e in EMOJI if e], 2)
        hook += r.choice(["", "", " " + e1])
        ask += r.choice(["", "", " " + e2]) if not hook.endswith(e1) or r.random() < 0.3 else ""
        lines = [ask, hook] if r.random() < 0.25 else [hook, ask]  # 가끔 부탁 줄을 먼저
        if r.random() < 0.6:
            lines.append(r.choice(CLOSERS[sid]))
        text = "\n".join(lines)
        if text not in used:
            return text
    return None


def topic_tag(sid, date):
    r = _rng("shari-tag", sid, date)
    tags = [t for t, w in TOPIC_TAGS for _ in range(w)]
    return r.choice(tags)


# 우리 모집 글에 달린 스하리 댓글 답글. 실제 반하리는 밤 자동 작업이 해요(그래서 '갈게')
R_OPEN = ["고마워", "반가워", "와줘서 고마워", "어서 와", "오 반가워", "고마워요", "와 고마워", "안녕", "환영해"]
R_MAIN = ["반하리 갈게", "반하리 달려갈게", "나도 반하리 갈게", "반하리 바로 갈게", "반하리 꼭 갈게", "반하리 하러 갈게",
          "나도 곧 갈게", "반하리 간다"]
R_TAIL = {
    "woodenjoy": ["자주 보자", "집 고치는 얘기 자주 하자", "막히는 거 있으면 물어봐", "같이 달리자", "소통하자"],
    "infobay": ["자주 보자", "같이 떠들자", "자주 놀러 와", "같이 달리자", "소통하자"],
    "sisibibi": ["자주 보자", "뉴스 얘기 같이 하자", "자주 놀러 와", "같이 달리자", "소통하자"],
}
R_END = ["", "", "!", " ㅎㅎ", " 💛", " 🙌", " 😊", "~", " ✨"]


def reply_text(sid, seed, avoid):
    """스하리 댓글 답글 한 개. avoid(최근 답글들)와 똑같지 않게."""
    r = _rng("shari-reply", sid, seed)
    avoid = set(avoid)
    for _ in range(100):
        parts = []
        if r.random() < 0.85:
            parts.append(r.choice(R_OPEN) + r.choice(["!", ",", "", "~"]))
        parts.append(r.choice(R_MAIN))
        if r.random() < 0.45:
            parts[-1] += ","
            parts.append(r.choice(R_TAIL.get(sid, R_TAIL["infobay"])))
        text = (" ".join(parts) + r.choice(R_END)).replace(",!", "!").replace(", ,", ",").strip()
        text = text.replace("!,", "!").replace("~,", "~")
        if text not in avoid:
            return text
    return text


# ───────── 12/27 새 소재로 매번 새로 쓰기 ─────────
import json as _json
import re as _re

KINDS = {
    "season": "오늘 날짜, 요일, 계절, 연말연시 같은 지금 이 순간에서 출발하는 한 줄 (예: 연말, 한파, 월요일 밤, 새해 계획)",
    "topic": "이 계정이 최근 실제로 올린 글 주제 하나를 골라, 그 주제를 겪는 사람이 공감할 질문이나 한 장면으로 (글 요약 금지, 링크 금지)",
    "milestone": "지금 팔로워 숫자(실제 숫자)를 솔직하게 말하고 다음 목표를 같이 채우자는 말 (목표를 채우면 뭘 해 주겠다는 약속은 붙이지 않아요)",
    "versus": "이 계정 분야에서 사람들이 실제로 갈리는 A vs B 질문 하나를 던지고 댓글로 골라 달라는 말",
}
PERSONA = {
    "woodenjoy": "원목 가구 제작과 셀프 집수리 정보를 올리는 우드엔조이 계정. 공구, 수리, 인테리어, 살림 고장 얘기",
    "infobay": "회사, 결혼식, 축의금, 층간소음 같은 일상 상식과 갈리는 생활 고민을 올리는 인포베이 계정",
    "sisibibi": "판결, 법안, 정책 같은 시사 쟁점을 찬반으로 짧게 정리하는 시시비비 계정. 한쪽 편을 들지 않음",
}
# 12/30 사장님: '300명 채우면 질문 풀어 볼게' 같은 조건부 약속이 자동으로 들어가 지킬 장치가 없었어요 → 약속 문장은 막아요
PROMISE = _re.compile(r"(\d[\d,]*\s*명|천\s*명|백\s*명)[^\n]{0,12}(채우면|되면|넘으면|찍으면|달성하면|모이면)|(채우면|되면|넘으면|찍으면|달성하면|모이면)[^\n]{0,20}(풀어|올려|알려|해 줄|해줄|공개|선물|이벤트|나눔)")
STALE = ["모여", "손 들어", "찾는 중", "자주 올릴게", "오래 보자", "편하게 놀러 와", "같이 달리자", "소통하자", "모으는 중", "정리하는 중"]


def _grams(t):
    t = _re.sub(r"[\s\W]+", "", t or "")
    return {t[i:i + 3] for i in range(len(t) - 2)}


def too_similar(text, history, limit=0.32):
    """지난 모집 글과 글자 조각(3글자)이 limit 넘게 겹치거나, 첫 줄 앞 6글자가 같으면 True"""
    g = _grams(text)
    first = (text.split("\n")[0] or "")[:6]
    for h in history:
        hg = _grams(h)
        if g and hg and len(g & hg) / len(g | hg) > limit:
            return True
        if first and h.split("\n")[0][:6] == first:
            return True
    return False


def pick_kind(sid, date, recent_kinds):
    r = _rng("shari-kind", sid, date)
    ks = [k for k in KINDS if k not in recent_kinds[-3:]] or list(KINDS)
    return r.choice(ks)


def fresh_post(sid, date, history, recent_kinds, followers=None, titles=(), model=None):
    """새 모집 글 하나와 소재 종류를 돌려줘요. 실패하면 (None, kind)."""
    import llm  # 늦게 불러요(조각 조합만 쓸 때는 필요 없게)
    kind = pick_kind(sid, date, recent_kinds)
    if kind == "milestone" and not followers:
        kind = "season"
    base = "\n".join([
        f"[계정] {PERSONA.get(sid, sid)}",
        f"[오늘] {date} ({'월화수목금토일'[__import__('datetime').date.fromisoformat(date).weekday()]}요일)",
        f"[이번 소재 종류] {KINDS[kind]}",
        f"[지금 팔로워] {followers}명" if followers else "",
        "[이 계정 최근 실제 글 주제]\n" + "\n".join(titles[:6]) if titles else "",
        "[지난 모집 글 — 소재, 첫 줄, 말버릇 모두 겹치지 않게]\n" + "\n---\n".join(history[-30:]),
        "[쓰는 법]",
        "- 스레드 스하리 모집 글. 친근한 반말, 2~3줄, 120자 이내. 이모지는 0~1개",
        "- 첫 줄이 이번 소재 종류로 새로 시작해야 해요. 지난 글의 소재(공구 들고 사는 사람, 갈리는 상식, 뉴스 열받은 거 등)를 다시 쓰지 않아요",
        "- 어딘가에 스하리와 반하리가 자연스럽게 들어가요 (예: 스하리 남기면 반하리 갈게). 문장은 매번 새로",
        "- 없는 경험을 지어내지 않아요: 오늘 뭘 고쳤다, 어디 다녀왔다 같은 1인칭 사건 금지. 질문, 관찰, 실제 숫자로만",
        "- 이런 말버릇은 쓰지 않아요: " + ", ".join(STALE),
        "- 몇 명 채우면, 목표 넘으면 뭘 해 주겠다는 약속(질문 풀어 줄게, 이벤트, 선물, 공개 등)은 절대 쓰지 않아요. 지킬 수 없는 약속이 돼요",
        "- 해시태그, 링크 없음. 시시비비는 특정 정당이나 인물 편을 들지 않아요",
        '출력 JSON: {"text": "모집 글 전체(줄바꿈은 \\n)"}',
    ])
    for attempt in range(3):
        try:
            res = llm.ask_json("너는 이 스레드 계정을 운영하는 사람이야. JSON만 출력해.", base + (f"\n\n[다시 쓰기 {attempt}] 지난 글과 너무 비슷했어요. 소재와 첫 줄을 완전히 바꿔요." if attempt else ""),
                               model=model, web_search=False, max_tokens=600, mock_name="shari_fresh")
        except Exception as e:  # noqa: BLE001
            print(f"  모집 글 새로 쓰기 실패: {e}", flush=True)
            return None, kind
        t = (res.get("text") or "").strip().replace("\\n", "\n")
        ok = t and "스하리" in t and "반하리" in t and len(t) <= 160 and "http" not in t and "#" not in t \
            and not any(w in t for w in STALE) and not PROMISE.search(t) and not too_similar(t, history)
        if ok:
            return t, kind
    return None, kind
