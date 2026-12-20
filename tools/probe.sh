#!/bin/bash
# 12/20 시시비비 보강본 출처 링크 확인 (열리는지)
python3 - <<'PY'
import json, glob, requests
from concurrent.futures import ThreadPoolExecutor
urls = sorted({s["url"] for f in glob.glob("status/sisibibi_upgrade/*.json") for s in json.load(open(f)).get("sources", [])})
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36"}
def chk(u):
    try:
        r = requests.get(u, headers=H, timeout=20, allow_redirects=True)
        return u, r.status_code
    except Exception as e:
        return u, str(e)[:40]
with ThreadPoolExecutor(12) as ex:
    for u, c in ex.map(chk, urls):
        if c != 200:
            print("BAD", c, u)
print("TOTAL", len(urls))
PY
