#!/bin/bash
# 점검용 (필요할 때 바꿔 써요)
# 12/7: 사이트별 애드센스 게시자 ID 확인 (Claude 안 씀)
python3 - <<'PY'
import requests, re, time
UA={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131 Safari/537.36"}
pages={"forsmartlife.com":["/","/insomnia-symptoms-10-minute-rule-when-to-see-docto/","/about/"],
       "sisibibinote.kr":["/","/posts/choo-kyung-ho-acquittal-first-trial-reasons-appeal/","/terms/"],
       "myinfobay.com":["/","/blog","/blog/condolence-money-how-much-2026"]}
for host,ps in pages.items():
    a=requests.get(f"https://{host}/ads.txt?x={time.time()}",headers=UA,timeout=30)
    print("==",host,"ads.txt:",a.status_code,re.findall(r"pub-\d{16}",a.text))
    for p in ps:
        r=requests.get(f"https://{host}{p}",headers=UA,timeout=30)
        print("  ",p,r.status_code,sorted(set(re.findall(r"pub-\d{16}",r.text))))
PY
