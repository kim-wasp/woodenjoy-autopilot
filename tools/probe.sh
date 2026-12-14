#!/bin/bash
# 12/14 forsmartlife 애드센스 신청 전 점검
S=https://forsmartlife.com
echo "== ads.txt"; curl -sL $S/ads.txt | head -5
echo "== 필수 페이지"
for p in about about-us contact privacy-policy privacy terms disclaimer; do echo "$p $(curl -s -o /dev/null -w '%{http_code}' -L $S/$p/)"; done
echo "== 홈 광고 코드/메뉴"; curl -sL $S/ | grep -o -E 'pub-[0-9]+|adsbygoogle|googletagmanager|site-kit' | sort | uniq -c
curl -sL $S/ | grep -o -E 'href="https://forsmartlife.com/[a-z0-9-]+/"' | sort -u | head -40
echo "== 글 수"; curl -sI "$S/wp-json/wp/v2/posts?per_page=1" | grep -i x-wp-total
echo "== 글 목록(최근 100)"
python3 - <<'PY'
import requests, re, html, statistics
S="https://forsmartlife.com"
rows=[]
for page in (1,2):
    r=requests.get(f"{S}/wp-json/wp/v2/posts",params={"per_page":100,"page":page,"_fields":"id,date,link,title,content,categories"},timeout=60)
    if r.status_code!=200: break
    for p in r.json():
        txt=re.sub(r"<[^>]+>"," ",p["content"]["rendered"]); txt=html.unescape(re.sub(r"\s+"," ",txt))
        rows.append((p["date"][:10], len(txt), html.unescape(p["title"]["rendered"])[:40], p["categories"], len(re.findall(r"<img",p["content"]["rendered"]))))
print("총", len(rows))
L=[r[1] for r in rows]
print("글자 수 중앙값", statistics.median(L), "최소", min(L))
print("2000자 미만", sum(1 for x in L if x<2000), "1200자 미만", sum(1 for x in L if x<1200))
print("최근 30일", sum(1 for r in rows if r[0]>="2026-11-14"))
for r in sorted(rows,key=lambda r:r[1])[:8]: print("짧음", r)
import collections; print("카테고리", collections.Counter(c for r in rows for c in r[3]).most_common(10))
print("첫 글", min(r[0] for r in rows), "마지막", max(r[0] for r in rows))
PY
echo "== 카테고리 이름"; curl -s "$S/wp-json/wp/v2/categories?per_page=50&_fields=id,name,count" | head -c 1500
