#!/bin/bash
# 12/20 시시비비 페이지별 노출 (일회성)
pip install -q cryptography 2>/dev/null
python3 - <<'PY'
import sys; sys.path.insert(0, "tools")
from gsc_report import query
from index_check import google_token
tok = google_token()
for r in sorted(query(tok, "sc-domain:sisibibinote.kr", "2026-11-01", "2026-12-19", ["page"]), key=lambda r: -r["impressions"]):
    print("PG", r["keys"][0].replace("https://sisibibinote.kr", ""), round(r["impressions"]), round(r["clicks"]), round(r["position"], 1))
PY
