#!/bin/bash
# 12/10: myinfobay '중복 페이지, Google에서 사용자와 다른 표준을 선택함' 원인 확인 (조회만, Claude 안 씀)
pip install -q cryptography
python3 - <<'PY'
import sys, json, re, requests
sys.path.insert(0, "tools")
from index_check import google_token
tok = google_token()
for u in ["https://myinfobay.com/blog/interview-marriage-childbirth-question-law"]:
    for prop in ["sc-domain:myinfobay.com"]:
        r = requests.post("https://searchconsole.googleapis.com/v1/urlInspection/index:inspect", headers={"Authorization": f"Bearer {tok}"},
                          json={"inspectionUrl": u, "siteUrl": prop, "languageCode": "ko"}, timeout=60).json()
        print(json.dumps(r.get("inspectionResult", r).get("indexStatusResult", r), ensure_ascii=False, indent=1)[:2000])
    for v in [u, u + "/", u.replace("https://", "https://www."), u.replace("myinfobay.com", "commonsense-one.vercel.app")]:
        try:
            x = requests.get(v, timeout=20, allow_redirects=False, headers={"User-Agent": "Mozilla/5.0 (compatible; Googlebot/2.1)"})
            can = re.findall(r'<link[^>]+rel="canonical"[^>]*>', x.text)
            t = re.findall(r"<title>(.*?)</title>", x.text)
            print("GET", v, x.status_code, x.headers.get("location"), can[:2], t[:1])
        except Exception as e:
            print("GET", v, "ERR", e)
PY
