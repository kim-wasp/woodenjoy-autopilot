#!/bin/bash
# 점검용 (필요할 때 바꿔 써요)
# 12/3: 네이버 검색로봇(Yeti)이 받는 글 화면 점검 (Claude 안 씀)
python3 - <<'PY'
import requests, re
UA={"User-Agent":"Mozilla/5.0 (compatible; Yeti/1.1; +https://naver.me/spd)"}
for u in ["https://sisibibinote.kr/posts/real-estate-bomb-passing-meaning-public-purchase/",
          "https://myinfobay.com/blog/condolence-money-how-much-2026",
          "https://forsmartlife.com/insomnia-symptoms-10-minute-rule-when-to-see-docto/"]:
    r=requests.get(u,headers=UA,timeout=30,allow_redirects=False)
    h=r.text
    body=re.sub(r"<script.*?</script>|<style.*?</style>","",h,flags=re.S)
    txt=re.sub(r"<[^>]+>"," ",body); txt=re.sub(r"\s+"," ",txt)
    print("==",u, r.status_code, r.headers.get("location",""), "x-robots:", r.headers.get("x-robots-tag"))
    print("  title:", (re.search(r"<title>(.*?)</title>",h,re.S) or [None,""])[1][:80])
    for pat in [r'<meta[^>]+name="robots"[^>]*>', r'<link[^>]+rel="canonical"[^>]*>', r'<meta[^>]+naver-site-verification[^>]*>', r'<meta[^>]+property="og:title"[^>]*>', r'<meta[^>]+name="description"[^>]*>']:
        m=re.search(pat,h,re.I); print("  ", (m.group(0)[:160] if m else "없음: "+pat[:40]))
    print("  본문 글자 수(스크립트 제외):", len(txt), "| 앞부분:", txt[:200])
PY
