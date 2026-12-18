#!/bin/bash
# 12/18 시시비비 제목 변경 효과 비교 (일회성)
pip install -q cryptography PyJWT 2>/dev/null
python3 - <<'PY'
import sys; sys.path.insert(0, "tools")
from gsc_report import query
from index_check import google_token
tok = google_token(); P = "sc-domain:sisibibinote.kr"
pages = {"특검법": "https://sisibibinote.kr/posts/fabricated-indictment-special-counsel-passed-next-/",
         "추경호": "https://sisibibinote.kr/posts/choo-kyung-ho-acquittal-first-trial-reasons-appeal/"}
for nm, u in pages.items():
    for a, b in [("2026-11-04", "2026-12-01"), ("2026-12-02", "2026-12-04"), ("2026-12-05", "2026-12-16"), ("2026-12-17", "2026-12-17")]:
        r = requests_rows = None
        import requests
        from urllib.parse import quote
        x = requests.post(f"https://searchconsole.googleapis.com/webmasters/v3/sites/{quote(P, safe='')}/searchAnalytics/query",
            headers={"Authorization": f"Bearer {tok}"}, timeout=60,
            json={"startDate": a, "endDate": b, "dimensions": ["page"], "dimensionFilterGroups": [{"filters": [{"dimension": "page", "operator": "equals", "expression": u}]}]}).json().get("rows", [])
        print("PERIOD", nm, a, b, [(round(r["impressions"]), round(r["clicks"]), round(r["position"], 1)) for r in x])
        q = requests.post(f"https://searchconsole.googleapis.com/webmasters/v3/sites/{quote(P, safe='')}/searchAnalytics/query",
            headers={"Authorization": f"Bearer {tok}"}, timeout=60,
            json={"startDate": a, "endDate": b, "dimensions": ["query"], "rowLimit": 8, "dimensionFilterGroups": [{"filters": [{"dimension": "page", "operator": "equals", "expression": u}]}]}).json().get("rows", [])
        print("  Q", [(r["keys"][0][:30], round(r["impressions"]), round(r["clicks"]), round(r["position"], 1)) for r in q])
    d = requests.post(f"https://searchconsole.googleapis.com/webmasters/v3/sites/{quote(P, safe='')}/searchAnalytics/query",
        headers={"Authorization": f"Bearer {tok}"}, timeout=60,
        json={"startDate": "2026-11-04", "endDate": "2026-12-17", "dimensions": ["date"], "dimensionFilterGroups": [{"filters": [{"dimension": "page", "operator": "equals", "expression": u}]}]}).json().get("rows", [])
    print("  DAILY", [(r["keys"][0][5:], round(r["impressions"]), round(r["clicks"])) for r in d])
PY
