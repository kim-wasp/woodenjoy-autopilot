"""독립 채점관 (2026-12-12 사장님: 우리만의 검증 말고 크로스 체크).

글을 쓴 모델과 다른 값싼 모델(Haiku)이 외부 제목 분석 도구들의 기준을 한국어 검색·스레드용으로 바꾼 채점표로
제목 후보와 스레드 첫 줄 후보를 다시 매겨요. 쓴 모델이 스스로 매긴 점수(title_candidates.score)는 믿지 않아요.

- 제목 채점표(10점): 검색어가 앞 15자 안에 원형으로(2) / 구체성: 숫자·물건·상황(2) / 호기심 간극: 답을 다 주지 않음(2)
  / 손해·감정 자극(2) / 본문과 일치·과장 없음(2, 0점이면 탈락)
- 스레드 첫 줄 채점표(10점): 손가락이 멈추는가(3) / 답글을 달고 싶어지는가(3) / 구체적 장면·숫자(2) / 사람 말투, AI 티 없음(2)
- 고쳐 쓰기: 모든 후보가 7점 미만이면 본문에 있는 사실만으로 2개를 새로 쓰고 같은 표로 채점
- 바꾸는 조건: 채점관 최고점이 7점 이상이고 지금 것보다 1점 넘게 높을 때만. 기록은 post.json title_judge
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import log  # noqa: E402
import llm  # noqa: E402

JUDGE_MODEL = os.environ.get("JUDGE_MODEL", "claude-haiku-5-5")

RUBRIC = """[제목 채점표, 10점]
1. 사람들이 검색창에 치는 말이 제목 앞 15자 안에 원형 그대로 있나 (0~2)
2. 이 글만의 구체적 숫자, 물건, 상황이 있나 (0~2)
3. 호기심 간극: 원인이나 숫자는 보여 주되 해결법을 다 말하지 않아 누를 이유가 남나 (0~2). '~하세요/~보세요/~부터'로 답을 다 주면 0
4. 독자가 이미 하고 있는 행동이 손해라는 장면, 다들 믿는 것의 반전, 돈·시간 손해 같은 감정 자극이 있나 (0~2)
5. 본문이 실제로 답하는 내용인가, 과장·낚시·공포 조장이 없나 (0~2). 본문에 없는 약속이면 0점이고 그 후보는 탈락
[스레드 첫 줄 채점표, 10점]
1. 타임라인에서 손가락이 멈추나 (0~3)
2. 읽은 사람이 자기 경험이나 의견을 답글로 달고 싶어지나 (0~3)
3. 구체적 장면, 숫자, 물건이 있나 (0~2)
4. 사람이 폰으로 쓴 말투인가, AI 티(꿀팁, 정리, ~하는 법, 대구 뒤집기)가 없나 (0~2)"""


# 12/30 사장님 확정: 숫자를 많이 넣을수록 점수가 올라 뜻이 안 통하는 제목이 뽑혔어요(12월 7편) → 새 품질 규칙 사이트는 이 표로
_A, _B = RUBRIC.split("[스레드 첫 줄 채점표, 10점]")
RUBRIC_Q = """[제목 채점표, 10점]
먼저: 소리 내 한 번 읽고 무슨 글인지 바로 알 수 있나. 못 알아듣겠으면 다른 점수와 상관없이 0점이고 탈락
1. 사람들이 검색창에 치는 말이 맨 앞에 그대로 있나 (0~3)
2. 궁금한 점이 하나로 또렷한가: 진짜 궁금한 질문, 손해, 반전, 비교 중 하나 (0~4). 사건, 이름, 숫자를 여러 개 이어 붙였으면 0. 답이 보여도 누를 이유가 있으면 깎지 않아요
3. 한 번에 읽히나: 말하듯 자연스러운 문장인가. 조사가 빠지거나 명사만 늘어놓지 않았나 (0~3)
본문에 없는 약속, 과장, 공포 조장이면 0점이고 탈락
[지금 위에 있는 글 제목]이 주어지면 그 사이에 섞어 놓고 어느 것을 누를지 비교해서 점수를 매겨요
숫자는 많아야 하나, 길이는 25~40자. 숫자가 둘 이상이거나 길이를 벗어나면 6점을 넘기지 않아요
[스레드 첫 줄 채점표, 10점]""" + _B


def rubric(site):
    return RUBRIC_Q if site.get("quality") else RUBRIC


def _ask(prompt):
    return llm.ask_json("너는 한국 블로그·스레드 글의 제목만 냉정하게 채점하는 편집장이야. 쓴 사람 편을 들지 마. JSON만 출력해.",
                        prompt, model=JUDGE_MODEL, web_search=False, max_tokens=3000, mock_name="judge")


def judge(site, res):
    """res 의 title / threads.posts[0] 첫 줄을 필요하면 더 나은 것으로 바꾸고 res['title_judge'] 에 기록"""
    if os.environ.get("MOCK_LLM") or not res.get("title"):
        return res
    titles = [res["title"]] + [c.get("title") for c in res.get("title_candidates") or [] if c.get("title") and c.get("title") != res["title"]]
    th = res.get("threads") or {}
    first = ((th.get("posts") or [""])[0] or "").split("\n")[0]
    hooks = ([first] if first else []) + [h for h in th.get("hooks") or [] if h and h != first]
    body = (res.get("article_md") or "")[:2500]
    q2 = bool(site.get("quality"))
    limit = "25~40자" if q2 else "30~40자(네이버 블로그)" if (site.get("blog") or {}).get("platform") == "naver" else "25~45자(웹사이트)"
    prompt = f"""{rubric(site)}

[사이트] {site.get('name')} / 제목 길이 기준 {limit}
[본문 앞부분 — 사실은 여기 있는 것만]
{body}

{("[지금 위에 있는 글 제목]" + chr(10) + chr(10).join("- " + str(x) for x in (res.get("top_titles") or [])[:5]) + chr(10)) if q2 and res.get("top_titles") else ""}
[제목 후보] (0번이 지금 쓰기로 한 것)
""" + "\n".join(f"{i}. {t}" for i, t in enumerate(titles)) + ("\n\n[스레드 첫 줄 후보] (0번이 지금 것)\n" + "\n".join(f"{i}. {h}" for i, h in enumerate(hooks)) if hooks else "") + """

할 일: 후보마다 채점표대로 점수를 매겨요. 제목 후보가 모두 7점 미만이면 본문에 있는 사실만으로 제목 2개를 새로 써서(rewrites) 같은 표로 채점해요.
스레드 첫 줄도 모두 7점 미만이면 2개를 새로 써요(15자 안팎 반말, 본문 사실만).
출력 JSON: {"titles": [{"i": 0, "score": 6, "why": "한 줄"}], "title_rewrites": [{"title": "", "score": 8}],
 "hooks": [{"i": 0, "score": 5, "why": "한 줄"}], "hook_rewrites": [{"hook": "", "score": 8}]}"""
    try:
        j = _ask(prompt)
    except Exception as e:  # noqa: BLE001
        log(f"  채점관 실패(그대로 둬요): {str(e)[:120]}")
        return res
    rec = {"model": JUDGE_MODEL}
    # 제목
    pool = [(titles[x["i"]], x.get("score", 0)) for x in j.get("titles") or [] if isinstance(x.get("i"), int) and 0 <= x["i"] < len(titles)]
    pool += [(x["title"], x.get("score", 0)) for x in j.get("title_rewrites") or [] if x.get("title")]
    cur = next((s for t, s in pool if t == res["title"]), 0)
    if q2 and pool:  # 코드로 잴 수 있는 기준(길이, 숫자, 찾는 말)을 어긴 후보로는 바꾸지 않아요
        import quality
        ok = [x for x in pool if not [i for i in quality.rule_issues(site, {"title": x[0], "keywords": res.get("keywords")}, None) if i.startswith("제목")]]
        pool = ok or pool
    best = max(pool, key=lambda x: x[1]) if pool else (res["title"], cur)
    rec["title"] = {"before": res["title"], "before_score": cur, "best": best[0], "best_score": best[1],
                    "scores": [{"title": t, "score": s} for t, s in pool]}
    if (site.get("_experiment") or {}).get("title") and not (q2 and cur < 5):
        log(f"  채점관: 실험 글이라 제목은 그대로 둬요 ({cur}점)")  # 실험을 채점관이 지우면 비교가 안 돼요
    elif best[1] >= 7 and best[1] > cur + 1 and best[0] != res["title"]:
        log(f"  채점관: 제목 바꿈 ({cur}점 → {best[1]}점) {res['title']} → {best[0]}")
        res["title"] = best[0]
        rec["title"]["changed"] = True
    else:
        log(f"  채점관: 제목 {cur}점, 그대로")
    # 스레드 첫 줄
    if hooks:
        hp = [(hooks[x["i"]], x.get("score", 0)) for x in j.get("hooks") or [] if isinstance(x.get("i"), int) and 0 <= x["i"] < len(hooks)]
        hp += [(x["hook"], x.get("score", 0)) for x in j.get("hook_rewrites") or [] if x.get("hook")]
        hc = next((s for h, s in hp if h == first), 0)
        hb = max(hp, key=lambda x: x[1]) if hp else (first, hc)
        rec["hook"] = {"before": first, "before_score": hc, "best": hb[0], "best_score": hb[1]}
        if hb[1] >= 7 and hb[1] > hc + 1 and hb[0] != first and not (site.get("_experiment") or {}).get("threads"):
            p0 = th["posts"][0].split("\n")
            th["posts"][0] = "\n".join([hb[0]] + p0[1:])
            rec["hook"]["changed"] = True
            log(f"  채점관: 스레드 첫 줄 바꿈 ({hc}점 → {hb[1]}점) {first} → {hb[0]}")
    res["title_judge"] = rec
    return res


def judge_hook(site, posts, hooks, context=""):
    """수다 글(threads_extra)용: 본문 첫 줄만 채점해서 필요하면 바꿔요. (posts, 기록)"""
    if os.environ.get("MOCK_LLM") or not posts:
        return posts, None
    import checks
    posts = [checks.drop_score(posts[0])] + list(posts[1:])
    hooks = [checks.drop_score(h) for h in hooks or [] if h]
    first = posts[0].split("\n")[0]
    cands = [first] + [h for h in hooks or [] if h and h != first]
    prompt = f"""{rubric(site)}

[사이트] {site.get('name')}
[글 전체]
{posts[0]}
{context}

[스레드 첫 줄 후보] (0번이 지금 것)
""" + "\n".join(f"{i}. {h}" for i, h in enumerate(cands)) + """

후보마다 스레드 첫 줄 채점표로 점수. 모두 7점 미만이면 글에 있는 사실만으로 2개를 새로 써서 채점.
출력 JSON: {"hooks": [{"i": 0, "score": 5, "why": "한 줄"}], "hook_rewrites": [{"hook": "", "score": 8}]}"""
    try:
        j = _ask(prompt)
    except Exception as e:  # noqa: BLE001
        log(f"  채점관 실패(그대로 둬요): {str(e)[:120]}")
        return posts, None
    hp = [(cands[x["i"]], x.get("score", 0)) for x in j.get("hooks") or [] if isinstance(x.get("i"), int) and 0 <= x["i"] < len(cands)]
    hp += [(x["hook"], x.get("score", 0)) for x in j.get("hook_rewrites") or [] if x.get("hook")]
    hc = next((s for h, s in hp if h == first), 0)
    hb = max(hp, key=lambda x: x[1]) if hp else (first, hc)
    rec = {"before": first, "before_score": hc, "best": hb[0], "best_score": hb[1]}
    if hb[1] >= 7 and hb[1] > hc + 1 and hb[0] != first:
        posts = ["\n".join([hb[0]] + posts[0].split("\n")[1:])] + posts[1:]
        rec["changed"] = True
        log(f"  채점관: 첫 줄 바꿈 ({hc}점 → {hb[1]}점) {first} → {hb[0]}")
    return posts, rec
