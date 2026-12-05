"""네이버 데이터랩 (NAVER API HUB): 검색어 트렌드 + 쇼핑인사이트 (2026-11-29)

왜 이 둘만 쓰나: 네이버 '검색 API'(블로그·웹문서·뉴스·카페·지식iN 등)는 2026-09-20부터 API HUB 특약으로
검색 결과를 AI에 넣거나, 저장·가공하거나, 광고 수익에 쓰는 것이 금지됐어요(결과를 그대로 보여주는 용도만).
데이터랩(검색어 트렌드·쇼핑인사이트)은 그 특약 대상이 아니라서 글감·검색어 고르기 분석에 써요.

- 키: NAVER_HUB_ID / NAVER_HUB_KEY (같은 Application 에 '검색어 트렌드', '쇼핑 인사이트' 를 켜야 해요)
- 한도: 각 월 50,000건 (HUB 한시 무료 안내 기준). 한 번 실행에 수십 건만 써요
- 값은 검색 수가 아니라 '조회 기간 최댓값 = 100' 인 상대 지수예요. 그래서 '최근 몇 주가 그 전보다 늘었나'(증가율)로만 써요
- 실패하면 조용히 빈 값 (글 만들기는 계속)
"""
import os
from datetime import date, timedelta

import requests

from common import log, secret

HUB = "https://naverapihub.apigw.ntruss.com"
# 네이버쇼핑 1분류 코드 (쇼핑인사이트 category). 우드엔조이는 가구/인테리어 + 생활/건강
SHOP_CATS = {"가구/인테리어": "50000004", "생활/건강": "50000008", "디지털/가전": "50000003", "식품": "50000006"}
_OFF = {"search": False, "shop": False}


def _keys():
    """데이터랩 전용 Application 을 따로 만들었으면 NAVER_DATALAB_ID/KEY, 아니면 검색 API 와 같은 NAVER_HUB_ID/KEY"""
    did, dkey = secret("NAVER_DATALAB_ID", required=False), secret("NAVER_DATALAB_KEY", required=False)
    if did and dkey:
        return did, dkey
    return secret("NAVER_HUB_ID", required=False), secret("NAVER_HUB_KEY", required=False)


def _post(path, body, kind):
    hid, hkey = _keys()
    if not (hid and hkey) or _OFF[kind] or os.environ.get("MOCK_LLM"):
        return None
    try:
        r = requests.post(HUB + path, json=body, timeout=20, headers={
            "X-NCP-APIGW-API-KEY-ID": hid, "X-NCP-APIGW-API-KEY": hkey, "Content-Type": "application/json"})
    except Exception as e:  # noqa: BLE001
        log(f"  데이터랩 연결 실패: {e}")
        return None
    if r.status_code in (401, 403):
        _OFF[kind] = True  # 이 API 를 Application 에 안 켠 경우 → 이번 실행에서는 더 부르지 않아요
        log(f"  데이터랩 {path} 권한 없음({r.status_code}) → NAVER API HUB Application 에 {'검색어 트렌드' if kind == 'search' else '쇼핑 인사이트'} 를 켜 주세요")
        return None
    if not r.ok:
        log(f"  데이터랩 {path} 오류 {r.status_code}: {r.text[:120]}")
        return None
    return r.json()


def _growth(points, recent=14):
    """일 단위 상대 지수 → 최근 N일 평균 vs 그 전 평균의 증가율(%)"""
    vals = [p.get("ratio", 0) for p in points]
    if len(vals) < recent + 7:
        return None
    now, before = vals[-recent:], vals[:-recent]
    b = sum(before) / len(before)
    if b <= 0:
        return None
    return round((sum(now) / len(now) / b - 1) * 100)


def search_growth(keywords, days=56, recent=14):
    """검색어 트렌드: 키워드별 최근 2주가 그 전 6주보다 몇 % 늘었나. {키워드: 증가율 or None}"""
    out = {}
    kws = [k for k in dict.fromkeys(k.strip() for k in keywords if k and k.strip())]
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=days)
    for i in range(0, len(kws), 5):  # 한 번에 5개 그룹까지
        chunk = kws[i:i + 5]
        j = _post("/search-trend/v1/search", {"startDate": start.isoformat(), "endDate": end.isoformat(), "timeUnit": "date",
                                              "keywordGroups": [{"groupName": k, "keywords": [k]} for k in chunk]}, "search")
        for res in (j or {}).get("results", []):
            out[res.get("title")] = _growth(res.get("data", []), recent)
    return out


def recent_spike(keywords, days=14, recent=2):
    """시시비비 글감용 '네이버 최근' 지표 (12/5): 최근 2일 검색 지수 평균이 그 전 12일 평균의 몇 배인가.
    검색 API(뉴스 기사 수)는 약관상 못 써서, 네이버 쪽 최신 화제성은 데이터랩 일 단위 검색어 트렌드로 봐요.
    데이터랩은 보통 어제까지 들어와요. {키워드: {"x": 배수, "last": 마지막 날짜}}"""
    out = {}
    kws = [k for k in dict.fromkeys(k.strip() for k in keywords if k and k.strip())]
    end = date.today()
    start = end - timedelta(days=days)
    for i in range(0, len(kws), 5):
        chunk = kws[i:i + 5]
        j = _post("/search-trend/v1/search", {"startDate": start.isoformat(), "endDate": end.isoformat(), "timeUnit": "date",
                                              "keywordGroups": [{"groupName": k, "keywords": [k]} for k in chunk]}, "search")
        for res in (j or {}).get("results", []):
            pts = res.get("data", [])
            vals = [x.get("ratio", 0) for x in pts]
            if len(vals) < recent + 3:
                continue
            now, before = vals[-recent:], vals[:-recent]
            b = sum(before) / len(before)
            n = sum(now) / len(now)
            x = round(n / b, 1) if b > 0 else (99.0 if n > 0 else 0.0)
            out[res.get("title")] = {"x": x, "last": pts[-1].get("period", "")}
    return out


def season_peak(keyword):
    """지난 2년 월별 검색어 트렌드에서 가장 많이 찾는 달 (1~12) 과 지금 달이 최고치의 몇 % 인지"""
    end = date.today().replace(day=1) - timedelta(days=1)
    start = date(end.year - 2, end.month, 1)
    j = _post("/search-trend/v1/search", {"startDate": start.isoformat(), "endDate": end.isoformat(), "timeUnit": "month",
                                          "keywordGroups": [{"groupName": keyword, "keywords": [keyword]}]}, "search")
    data = ((j or {}).get("results") or [{}])[0].get("data", [])
    if not data:
        return None
    by_m = {}
    for p in data:
        m = int(p["period"][5:7])
        by_m.setdefault(m, []).append(p["ratio"])
    avg = {m: sum(v) / len(v) for m, v in by_m.items()}
    peak = max(avg, key=avg.get)
    cur = avg.get(date.today().month, 0)
    nxt = avg.get(date.today().month % 12 + 1, 0)
    return {"peak_month": peak, "now_pct": round(cur / avg[peak] * 100) if avg[peak] else None,
            "next_pct": round(nxt / avg[peak] * 100) if avg[peak] else None}


def shop_growth(keywords, cats=("가구/인테리어", "생활/건강"), days=56, recent=14):
    """쇼핑인사이트: 네이버쇼핑에서 이 키워드를 눌러 본 추이의 증가율(%). 분야별로 재서 더 큰 값을 써요. {키워드: 증가율 or None}"""
    out = {}
    kws = [k for k in dict.fromkeys(k.strip() for k in keywords if k and k.strip())]
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=days)
    for cat in cats:
        cid = SHOP_CATS.get(cat, cat)
        for i in range(0, len(kws), 5):
            chunk = kws[i:i + 5]
            j = _post("/shopping/v1/category/keywords", {"startDate": start.isoformat(), "endDate": end.isoformat(), "timeUnit": "date",
                                                          "category": cid, "keyword": [{"name": k, "param": [k]} for k in chunk]}, "shop")
            for res in (j or {}).get("results", []):
                g = _growth(res.get("data", []), recent)
                k = res.get("title")
                if g is not None and (out.get(k) is None or g > out[k]):
                    out[k] = g
                out.setdefault(k, g)
    return out


def label(g):
    if g is None:
        return ""
    return f"{'+' if g >= 0 else ''}{g}%"
