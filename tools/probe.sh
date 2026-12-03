#!/bin/bash
# 점검용 (필요할 때 바꿔 써요)
# 12/3: 네이버 웹문서 검색에 우리 사이트 글이 들어가 있는지 (site: 검색 화면, Claude 안 씀)
python3 - <<'PY'
import requests, re
UA={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36","Accept-Language":"ko-KR"}
for host in ["sisibibinote.kr","myinfobay.com","forsmartlife.com"]:
    for where in ["web","nexearch"]:
        r=requests.get("https://search.naver.com/search.naver",params={"where":where,"query":f"site:{host}"},headers=UA,timeout=30)
        links=sorted(set(re.findall(r'https?://(?:www\.)?'+re.escape(host)+r'/[^"\'<>\s]*',r.text)))
        print(host, where, r.status_code, "주소", len(links))
        for l in links[:8]: print("   ", l[:110])
        if host=="forsmartlife.com" and where=="web":
            for u in ['https://forsmartlife.com/norovirus-symptoms-prevention-disinfection/', 'https://forsmartlife.com/flu-vaccine-november-2026-free-eligibility-timing/', 'https://forsmartlife.com/kimjang-back-pain-rest-posture-warning-signs/', 'https://forsmartlife.com/daebong-persimmon-sugar-portion-diabetes-stomach/', 'https://forsmartlife.com/postmeal-bloating-indigestion-eating-habits-warnin/', 'https://forsmartlife.com/standing-up-dizziness-orthostatic-hypotension-warn/', 'https://forsmartlife.com/wrist-pain-numbness-after-housework-warning-signs/', 'https://forsmartlife.com/insomnia-symptoms-10-minute-rule-when-to-see-docto/']: print("  최근글", "있음" if u.rstrip("/") in [x.rstrip("/") for x in links] else "없음", u)
PY
