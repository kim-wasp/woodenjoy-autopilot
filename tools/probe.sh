#!/bin/bash
# 점검용 (필요할 때 바꿔 써요)
# 12/7: 애드센스 신청 준비 점검 (Claude 안 씀)
python3 - <<'PY'
import requests, re
UA={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131 Safari/537.36"}
def get(u):
    try: return requests.get(u,headers=UA,timeout=30,allow_redirects=True)
    except Exception as e: return None
for host in ["forsmartlife.com","sisibibinote.kr","myinfobay.com"]:
    print("=====",host)
    a=get(f"https://{host}/ads.txt"); print("ads.txt", a.status_code if a else None, (a.text.strip()[:120] if a and a.ok else ""))
    h=get(f"https://{host}/"); t=h.text if h else ""
    print("home", h.status_code if h else None, "adsbygoogle" in t, sorted(set(re.findall(r"ca-pub-\d+",t))))
    links=sorted(set(re.findall(r'href="(/[^"#?]{1,60}|https://'+re.escape(host)+r'/[^"#?]{1,60})"',t)))
    pages=[l for l in links if re.search(r"privacy|about|contact|terms|policy|editorial|개인|소개|문의|약관",l,re.I)]
    print("menu pages", pages[:12])
    for p in pages[:6]:
        u=p if p.startswith("http") else f"https://{host}{p}"
        r=get(u); 
        if r: 
            body=re.sub(r"<script.*?</script>|<style.*?</style>","",r.text,flags=re.S); body=re.sub(r"<[^>]+>"," ",body); body=re.sub(r"\s+"," ",body)
            print("  ",p,r.status_code,len(body))
    for sm in ["sitemap_index.xml","sitemap.xml"]:
        s=get(f"https://{host}/{sm}")
        if s and s.ok and "<" in s.text[:100]:
            locs=re.findall(r"<loc>([^<]+)</loc>",s.text)
            if "<sitemapindex" in s.text:
                n=0
                for l in locs:
                    x=get(l); n+=len(re.findall(r"<loc>",x.text)) if x else 0
                print("sitemap index urls",n); 
            else: print("sitemap urls",len(locs))
            break
PY
