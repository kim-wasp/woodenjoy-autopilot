"""글 점검 (모든 사이트 공통). 문제 목록을 돌려줘요. 빈 목록이면 통과.

- 블로그: 길이, 소제목 수, 표, 출처, 이미지 자리, 남은 작업 메모, 과장 표현, 키워드 반복
- 인스타: 2,200자, 해시태그 5개, 링크 금지, 첫 줄 길이
- 스레드: 각 500자, 링크는 마지막에만
- 공통: 사이트 금지어, AI 티(im-not-ai 점수기, high 면 실패)
"""
import json
import re
import sys

from common import ROOT

sys.path.insert(0, str(ROOT / "tools/humanize"))
try:
    import metrics_v2  # im-not-ai 점수기 (MIT)
except Exception:  # noqa: BLE001
    metrics_v2 = None

TH_BAIT = ["동의하면", "공감하면", "좋아요 눌러", "좋아요 꾹", "댓글 달아", "댓글로 알려", "동의?", "다들 어때", "너희 생각은"]
TH_STOCK = ["걱정 끝", "대방출", "총정리", "알아보자", "알아볼게", "결론부터 말하면", "솔직히 말할게", "핵심은:", "결과는?"]
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")


def split_first_line(text):
    """12/24: '본문 첫 줄 31자' 실패 7건 → 첫 줄이 30자를 넘으면 쉼표, 물음표, 느낌표, 띄어쓰기 중 15~25자 근처에서 줄만 나눠요. 글자는 바꾸지 않아요."""
    if not isinstance(text, str) or not text.strip():
        return text
    lines = text.split("\n")
    first = lines[0]
    if len(first.strip()) <= 30:
        return text
    best = None
    for m in re.finditer(r"[,?!…]\s*|\s+", first):
        i = m.end()
        if 8 <= i <= len(first) - 6:
            score = abs(i - 18) - (4 if m.group().strip() else 0)
            if best is None or score < best[0]:
                best = (score, i)
    if not best:
        return text
    i = best[1]
    return "\n".join([first[:i].rstrip(), first[i:].lstrip()] + lines[1:])


def threads_style(posts, topic_tag=None):
    """스레드 문구 점검 (threads-kr 스킬 규칙): 반응 낚시, AI 티, 이모지, 주제 태그"""
    if isinstance(posts, list) and posts and isinstance(posts[0], str):
        posts[0] = split_first_line(posts[0])  # 12/24: 고칠 수 있는 건 먼저 고치고 점검해요(제자리에서 바뀜)
    out = []
    allt = "\n".join(posts)
    for w in TH_BAIT:
        if w in allt:
            out.append(f"반응 낚시 문구 '{w}' 빼기")
    for w in TH_STOCK:
        if w in allt:
            out.append(f"상투어 '{w}' 빼기")
    if "—" in allt or "–" in allt:
        out.append("대시(—) 대신 쉼표나 줄바꿈")
    if re.search(r"아니라[^\n.?!]{0,30}(야|거야|임)[.!]?(\s|$)", allt):
        out.append("'X가 아니라 Y야' 대구 대신 Y를 바로 말하기")
    if "‍" in allt:
        out.append("조합 이모지(가족·피부색 등) 빼기")
    if len(EMOJI.findall(allt)) > 2:
        out.append(f"이모지 {len(EMOJI.findall(allt))}개 → 2개 이하")
    if posts:
        first = posts[0].strip().split("\n")[0]
        if len(first) > 30:
            out.append(f"본문 첫 줄 {len(first)}자 → 한 줄 15자 안팎으로")
        lines = [x for x in posts[0].split("\n") if x.strip()]
        if len(lines) >= 5 and all(len(x) <= 20 for x in lines):
            out.append("한 문장 한 줄씩 늘어놓기 → 숨 쉴 자리에서만 줄바꿈")
    if topic_tag is not None:
        t = str(topic_tag).strip()
        if not t or len(t) > 20 or re.search(r"[.&#]", t):
            out.append(f"주제 태그 '{t}' → # 없이 20자 이내 1개, 마침표·& 금지")
    return out


IG_BAIT = ["YES 남겨", "댓글에 YES", "공감하면", "동의하면", "좋아요 눌러", "좋아요 꾹", "맞팔", "선팔"]


def caption_style(ig, post=None):
    """인스타 캡션 점검 (instagram-kr 스킬 규칙): 반응 낚시, AI 티, 이모지, 표지 반복"""
    out = []
    for w in IG_BAIT:
        if w in ig:
            out.append(f"반응 낚시 문구 '{w}' 빼기")
    for w in TH_STOCK:
        if w in ig:
            out.append(f"상투어 '{w}' 빼기")
    if "—" in ig or "–" in ig:
        out.append("대시(—) 대신 쉼표나 줄바꿈")
    if re.search(r"아니라[^\n.?!]{0,30}(예요|이에요|입니다)[.!]?(\s|$)", ig):
        out.append("'X가 아니라 Y예요' 대구 대신 Y를 바로 말하기")
    n = len(EMOJI.findall(ig))
    if n > 3:
        out.append(f"이모지 {n}개 → 3개 이하")
    cover = ((post or {}).get("instagram") or {}).get("cover_hooks") or []
    first = ig.strip().split("\n")[0].replace(" ", "")
    if first and any(first == str(c).replace("*", "").replace("\n", "").replace(" ", "") for c in cover[:1]):
        out.append("캡션 첫 줄이 표지 문구와 똑같아요 (다른 각도로)")
    return out


HYPE = ["무조건", "100%", "완벽 정리", "완벽하게", "최고의", "BEST", "베스트", "가장 쉬운", "누구나 쉽게", "보장합니다",
        "상위노출", "상위 노출", "기적", "단 하나의 비밀"]
MEMO = ["[확인 필요]", "TODO", "검토 메모", "실습 예시", "(예시)", "XXX", "{LINK}"]
URL = re.compile(r"https?://\S+")


def ai_tell(text, genre="blog"):
    if not metrics_v2 or len(text) < 200:
        return None
    try:
        return metrics_v2.compute_all_v2(text, genre=genre)["risk_band"]
    except Exception:  # noqa: BLE001
        return None


# 앞 글자가 한글이 아닐 때만(문제가, 경제가 같은 말은 빼려고)
FIRST_PERSON = re.compile(r"(?<![가-힣])(저는|제가|저도|저희|제 경험|제 주변)|(해보니|써보니|먹어보니|겪어보니|마셔보니)")


SCORE_TAIL = re.compile(r"[ \t]*\((?:[^()\n]{0,20},[ \t]*)?\d{1,2}(?:\.\d)?점\)[ \t]*$")


def drop_score(text):
    """12/31: 첫 줄 후보에 적은 채점 표시 '(8점)', '(장면, 8점)'이 스레드 본문에 그대로 들어간 글이 3편 → 첫 줄 끝의 표시만 떼요"""
    if not isinstance(text, str) or not text:
        return text
    first, *rest = text.split("\n")
    return "\n".join([SCORE_TAIL.sub("", first)] + rest)


def _stems(text):
    """겹침 비교용: 낱말 앞 두 글자(조사, 어미 무시)"""
    skip = {"있어", "있는", "그냥", "진짜", "너네", "너는", "우리", "나는", "이거", "그래", "하는", "많더", "많아", "어느", "쪽이", "집은", "집이", "근데", "그게", "이런", "오면", "먼저"}
    return {w[:2] for w in re.findall(r"[가-힣]{2,}|\d+", text or "")} - skip


def same_story(a, b, need=4, ratio=0.4):
    """12/31: '새해 첫날 체감 영하 20도' 속보가 밤과 아침에 두 번 만들어졌어요 → 낱말이 많이 겹치면 같은 이야기로 봐요"""
    x, y = _stems(a), _stems(b)
    both = x & y
    return len(both) >= need and len(both) / max(1, min(len(x), len(y))) >= ratio


def readable(md):
    """글자 수를 셀 때 쓰는 글: 독자가 읽는 글자만 남겨요.
    12/31: 링크 주소까지 세는 바람에(쿠팡 주소 하나가 250자쯤, 한글 출처 주소는 300자 넘음) 읽는 글은 1,700자인데
    3,804자로 나와 '점검 실패'가 이어졌고, 고치기 단계가 멀쩡한 본문을 두 번씩 깎았어요."""
    t = re.split(r"^## (?:참고 자료|참고|출처|같이 보면)[^\n]*$", md or "", maxsplit=1, flags=re.M)[0]
    t = re.sub(r"\]\(\s*(?:https?://|cp:)[^)]*\)", "]", t)
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"^이 포스팅은 쿠팡 파트너스[^\n]*$", "", t, flags=re.M)
    t = re.sub(r"^\[(?:구분선|표 서식)[^\]]*\]$", "", t, flags=re.M)
    return plain(t)


def plain(md):
    t = re.sub(r"\[\[[^\]]+\]\]", "", md)
    t = re.sub(r'^<div class="sig-[^\n]*$', "", t, flags=re.M)  # 고정 형식 블록은 글자 수에서 빼요
    t = re.sub(r"^\|.*\|$", "", t, flags=re.M)
    return re.sub(r"[#>*\-|]", "", t)


def check(site, post, article_md=None):
    issues = []
    rules = site.get("rules", {})
    banned = rules.get("banned_words", [])
    texts = {"제목": post.get("title", "")}
    # 웹 검색 인용 태그가 글에 그대로 남으면 화면에 코드가 보여요 (2026-11-30 실제로 올라감)
    if re.search(r"</?cite\b|antml:", (article_md or "") + json.dumps({k: post.get(k) for k in ("title", "instagram", "threads", "meta_description")}, ensure_ascii=False)):
        issues.append("공통: 인용 코드(cite 태그)가 글에 남아 있어요 → 태그만 지우기")

    if site.get("blog", {}).get("platform") and site["blog"]["platform"] != "none":
        md = article_md or ""
        body = plain(md)
        n = len(re.sub(r"\s+", " ", readable(md)).strip())  # 주소, 참고 자료는 빼고 세요
        lo, hi = rules.get("min_chars", 2500), rules.get("max_chars", 6000)
        # 12/24: 실패의 1위가 3,503자처럼 기준을 몇 자 넘긴 것(14건) → 3% 여유는 통과, 넘으면 줄일 양까지 알려 줘요
        if not lo * 0.97 <= n <= hi * 1.03:
            tgt = f"{n - hi + 150:,}자 줄여서 {hi - 150:,}자 안팎으로" if n > hi else f"{lo - n + 150:,}자 늘려서 {lo + 150:,}자 안팎으로"
            issues.append(f"블로그: 글자 수 {n}자 (기준 {lo:,}~{hi:,}자) → {tgt}. 표와 목록은 그대로 두고 문단 문장만 고치기")
        h2 = len(re.findall(r"^## ", md, re.M))
        need_h2 = rules.get("min_h2", 3)  # 12/30: 품질 규칙(quality) 사이트는 1개만 있으면 돼요
        if h2 < need_h2:
            issues.append(f"블로그: 소제목(##)이 {h2}개 ({need_h2}개 이상)")
        if rules.get("require_table", True) and not re.search(r"^\|.*\|$", md, re.M):
            issues.append("블로그: 표가 없어요")
        static = site["blog"]["platform"] == "static"
        if static:
            # 짧은 글 형식: 한 줄 결론, 핵심은 짧게, 나머지는 '더 자세히'로
            if not post.get("conclusion"):
                issues.append("블로그: 한 줄 결론(conclusion)이 없어요")
            if rules.get("require_detail", True) and not re.search(r"^## 더 자세히", md, re.M):
                issues.append("블로그: '## 더 자세히' 칸이 없어요")
            core = readable(re.split(r"^## (?:편집자 생각|더 자세히)", md, maxsplit=1, flags=re.M)[0])
            core_n = len(re.sub(r"\s+", " ", core).strip())
            if core_n > rules.get("core_max_chars", 1200):
                issues.append(f"블로그: 핵심 부분이 {core_n}자 (짧고 쉽게 {rules.get('core_max_chars', 1200)}자 이내로)")
            if rules.get("require_sources", True) and not post.get("sources"):
                issues.append("블로그: 출처(sources)가 없어요")
        elif rules.get("require_sources", True) and not re.search(r"^## (참고|출처)", md, re.M):
            issues.append("블로그: '## 참고 자료' 출처 목록이 없어요")
        if not static and "[[hero]]" not in md and not re.search(r"\[\[(card|photo):\d+\]\]", md):
            issues.append("블로그: 본문 이미지 자리([[hero]]·[[card:N]]·[[photo:N]])가 없어요")
        if re.search(r"광고(를)? (클릭|눌러)", md):
            issues.append("블로그: 광고 클릭 유도 문구 (애드센스·애드포스트 정책 위반)")
        if "link.coupang.com" in md and "쿠팡 파트너스 활동" not in md:
            issues.append("블로그: 쿠팡 링크가 있는데 대가성 문구가 없어요")
        # 12/1 사장님: 우드엔조이는 네이버·쿠팡만 수익원 → 글마다 쿠팡 링크가 있어야 해요 (site.json monetization.coupang.require)
        if ((site.get("monetization") or {}).get("coupang") or {}).get("require") and md.strip() and post.get("kind") != "issue" and "link.coupang.com" not in md:
            # 12/4: coupang_wish 만 있고 실제 링크가 못 들어간 채 올라간 사고 → 요청만으로는 통과 안 시켜요
            issues.append("블로그: 쿠팡 링크가 없어요 → 이 글에 쓴 준비물 칸에 상품 1~2개 (coupang_wish 로 요청하면 프로그램이 링크를 넣어요)")
        kw = (post.get("keywords") or {}).get("main", "").replace(" ", "")
        if kw:
            cnt = body.replace(" ", "").count(kw)
            if cnt > n // 250 + 3:
                issues.append(f"블로그: 핵심 키워드 '{kw}' {cnt}번 반복 (줄이기)")
        texts["블로그"] = md
        band = ai_tell(body)
        if band == "high":
            issues.append("블로그: AI 티가 강해요 (번역투·AI 관용구·같은 끝맺음 반복 줄이기)")

    ig = (post.get("instagram") or {}).get("caption")
    if ig is not None:
        if len(ig) > 2200:
            issues.append(f"인스타: 캡션 {len(ig)}자 (2,200자 이하)")
        tags = re.findall(r"#\S+", ig)
        if len(tags) > 5:
            issues.append(f"인스타: 해시태그 {len(tags)}개 (5개 이하)")
        if URL.search(ig):
            issues.append("인스타: 캡션 링크는 눌리지 않아요 (프로필 링크로 안내)")
        if len(ig.split("\n")[0]) > 60:
            issues.append("인스타: 첫 줄이 60자 넘어요")
        issues += [f"인스타: {x}" for x in caption_style(ig, post)]
        texts["인스타"] = ig

    th = (post.get("threads") or {}).get("posts")
    if th is not None:
        if not 1 <= len(th) <= 5:
            issues.append(f"스레드: 글이 {len(th)}개 (1~5개)")
        for i, t in enumerate(th):
            body = t.replace("{LINK}", "https://x.kr/xxxxxxxxxxxx")
            if len(body) > 500:
                issues.append(f"스레드 {i + 1}: {len(body)}자 (500자 이하)")
            if i < len(th) - 1 and ("{LINK}" in t or URL.search(t)):
                issues.append(f"스레드 {i + 1}: 링크는 마지막 글에만")
        if th and len(th[0]) > 250:
            issues.append(f"스레드 본문: {len(th[0])}자 (짧게, 250자 이하)")
        jon = sum(len(re.findall(r"(요|니다|세요)[.!?]?(\s|$)", t)) for t in th)
        if jon > 1:
            issues.append(f"스레드: 존댓말 문장 {jon}개 (친근한 반말로)")
        issues += [f"스레드: {x}" for x in threads_style(th, (post.get("threads") or {}).get("topic_tag"))]
        texts["스레드"] = "\n".join(th)

    # 출처(기사 제목 등)에 그대로 있는 말이면 인용이라 과장으로 보지 않아요 (예: 장관 발언 '100% 못 잡아')
    cited = " ".join(str(x.get("title", "")) for x in post.get("sources") or [] if isinstance(x, dict)).lower()
    for label, text in texts.items():
        # HTML 꾸밈 코드(style="width:100%" 등)는 글이 아니라서 빼고 봐요 (12/5: 표 너비 100% 를 과장으로 잘못 잡던 문제)
        # '흔히 듣는 말'(틀린 통념) 칸과 따옴표 안 인용은 우리 주장이 아니라서 빼요 (예: 통념 '무조건 KF94가 낫다', 발언 '100% 못 잡아')
        bare = re.sub(r"<td[^>]*#9a3b2f[^>]*>.*?</td>", " ", text, flags=re.S)
        bare = re.sub(r"<[^>]+>", " ", bare)
        bare = re.sub(r"[‘'“\"「『][^‘'“\"」』’”\n]{1,60}[’'”\"」』]", " ", bare)
        for w in HYPE:
            if w.lower() in bare.lower() and w.lower() not in cited:
                issues.append(f"{label}: 근거 없는 과장 표현 '{w}'")
        for w in MEMO:
            if w in text and not (w == "{LINK}" and label == "스레드"):
                issues.append(f"{label}: 작업 메모 '{w}'가 남아 있어요")
        for w in banned:
            if w in text:
                issues.append(f"{label}: 금지어 '{w}'")
        if rules.get("no_first_person"):
            for m in FIRST_PERSON.finditer(text):
                issues.append(f"{label}: 1인칭 체험담 표현 '{m.group(0)}' (편집팀이 자료를 정리한 글이라 경험담 금지)")
                break
    return issues
