"""스레드 '썰 + 사장님 한마디' (2026-12-12 사장님 결정).

왜: 사장님 경험을 지어낼 수는 없지만, 남의 화제 썰에 사장님이 진짜 한마디를 얹으면 사람 냄새가 나요.
시시비비(글감 → 사장님 견해 → 글)와 같은 방식이에요.

흐름
1. 수집(collect): 한마디 안 단 소재가 3개 아래로 줄면 화제가 된 가구·원목·인테리어·집수리·이사 썰 8개를 찾아
   제목, 내 말로 쓴 요약 2줄, 원글 링크를 status/threads_sseol.json 에 넣어요 (링크는 열리는 것만)
2. 사장님이 관리화면 네이버 키우기 → 스레드 썰 소재에서 한마디를 적어요
3. 한마디 단 소재는 줄을 서고, 하루 하나씩 다음 수다 글 차례(threads_extra)에 올라가요:
   본문 = 남의 썰이라고 밝힌 요약 + 사장님 한마디(사장님 말 그대로 살림) + 질문, 댓글 = 원글 링크
   원글은 요약만, 그대로 베끼지 않아요. 남의 이야기를 사장님 경험처럼 바꾸지 않아요.

사용:
  python3 engine/threads_sseol.py collect woodenjoy      소재 새로 찾기
"""
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT, load_json, load_site, log, now_kst, save_json  # noqa: E402
import llm  # noqa: E402

STATE = ROOT / "status" / "threads_sseol.json"
KEEP = 20


def load():
    return load_json(STATE, {}) or {}


def pending_take(sid):
    """한마디가 달렸고 아직 안 올린 소재 중 한마디를 먼저 단 것. 하루 한 개만 (12/12 사장님)"""
    rec = load().get(sid) or {}
    today = now_kst().strftime("%Y-%m-%d")
    if any((x.get("used_at") or "").startswith(today) for x in rec.get("items") or []):
        return None
    q = [x for x in rec.get("items") or [] if (x.get("take") or "").strip() and not x.get("used_at") and not x.get("skipped")]
    return sorted(q, key=lambda x: x.get("take_at", ""))[0] if q else None


def mark_used(sid, iid, ids):
    st = load()
    for x in (st.get(sid) or {}).get("items") or []:
        if x.get("id") == iid:
            x["used_at"] = now_kst().isoformat(timespec="minutes")
            x["post_ids"] = ids
    save_json(STATE, st)


def collect(sid, n=8):
    site = load_site(sid)
    st = load()
    rec = st.setdefault(sid, {"items": []})
    seen = [x.get("title", "") for x in rec["items"]][-30:]
    topic = (site.get("threads_sseol") or {}).get("topic") or "가구, 원목가구, 인테리어, 집수리, 이사, 셀프 시공"
    prompt = f"""[할 일] 한국 온라인 커뮤니티(더쿠, 네이트판, 디시, 에펨코리아, 뽐뿌, 오늘의집 커뮤니티, 맘카페 기사화 등)나 뉴스에서
최근 몇 달 안에 화제가 된 '{topic}' 관련 실제 사연 {n}개를 웹 검색으로 찾아요.
- 급한 뉴스보다 시간이 지나도 공감되는 썰 위주(쌓아 뒀다가 하루 하나씩 올려요)
- 사람들이 한마디씩 하고 싶어지는 썰: 하자, 사기, 실수, 황당한 시공, 이웃 갈등, 비싼 수리비, 가구 고르다 생긴 일 등
- 실제로 있었던 글이나 기사만. 원글이나 그 글을 다룬 기사 주소를 url 에. 주소를 확인 못 하면 넣지 않아요
- summary 는 원문을 베끼지 말고 내 말로 2줄(누가, 무슨 일, 왜 화제인지)
- 이미 가져온 것과 겹치지 않게: {seen or '(없음)'}
출력 JSON: {{"items": [{{"title": "15자 안팎 한 줄", "summary": "내 말로 2줄", "url": "원글 또는 기사 주소", "source": "사이트나 언론사 이름", "why": "왜 한마디 하고 싶어지는지 한 줄"}}]}}"""
    res = llm.ask_json("너는 스레드 계정 운영을 돕는 조사원이야. 실제로 있는 글만 찾아. JSON만 출력해.", prompt,
                       model=(site.get("llm") or {}).get("model"), web_search=True, max_tokens=4000, max_searches=8,
                       mock_name="threads_sseol")
    import sources
    added = 0
    for x in res.get("items") or []:
        url = (x.get("url") or "").strip()
        if not url.startswith("http") or not sources.alive(url):
            log(f"  링크가 안 열려서 뺌: {x.get('title')}")
            continue
        iid = hashlib.md5(url.encode()).hexdigest()[:10]
        if any(y.get("id") == iid for y in rec["items"]):
            continue
        rec["items"].append({"id": iid, "title": x.get("title", ""), "summary": x.get("summary", ""), "url": url,
                             "source": x.get("source", ""), "why": x.get("why", ""), "found_at": now_kst().isoformat(timespec="minutes")})
        added += 1
    # 오래된 것 정리: 한마디 없이 7일 지난 것, 쓴 것은 최근 것만
    # 12/12 사장님: 시간 다툴 일이 아니라 쌓아 두고 하루 하나씩 → 날짜로 버리지 않고, 올린 것·뺀 것만 오래된 순으로 정리
    live = [y for y in rec["items"] if not y.get("used_at") and not y.get("skipped")]
    done = [y for y in rec["items"] if y.get("used_at") or y.get("skipped")][-10:]
    rec["items"] = done + live[-KEEP:]
    rec["collected"] = now_kst().strftime("%Y-%m-%d")
    st["updated"] = now_kst().isoformat(timespec="minutes")
    save_json(STATE, st)
    log(f"[{sid}] 썰 소재 {added}개 추가")
    return added


def due_collect(sid):
    """12/12: 한마디 안 단 소재가 3개 아래로 줄면 8개를 새로 찾아 둬요 (하루 최대 한 번, 아침 8시 이후)"""
    rec = load().get(sid) or {}
    now = now_kst()
    if now.hour < 8 or rec.get("collected") == now.strftime("%Y-%m-%d"):
        return
    waiting = [x for x in rec.get("items") or [] if not x.get("take") and not x.get("used_at") and not x.get("skipped")]
    if len(waiting) >= 3:
        return
    try:
        collect(sid)
    except Exception as e:  # noqa: BLE001
        log(f"  썰 소재 찾기 실패: {str(e)[:150]}")


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "collect":
        collect(sys.argv[2])
