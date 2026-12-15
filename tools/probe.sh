#!/bin/bash
# 12/15 myinfobay 색인 점검
S=https://myinfobay.com
echo "== robots"; curl -sL $S/robots.txt | head -20
echo "== sitemap"; curl -sL $S/sitemap.xml | grep -o "<loc>[^<]*</loc>" | wc -l; curl -sL $S/sitemap.xml | grep -o "<loc>[^<]*</loc>" | head -8
echo "== 글 하나"; U=$(curl -sL $S/sitemap.xml | grep -o "<loc>[^<]*blog/[^<]*</loc>" | head -1 | sed 's/<[^>]*>//g'); echo $U
curl -sL -A "Mozilla/5.0 (compatible; Googlebot/2.1)" "$U" -o /tmp/p.html -w "status %{http_code} size %{size_download}\n"
grep -o '<link rel="canonical"[^>]*>' /tmp/p.html; grep -o '<meta name="robots"[^>]*>' /tmp/p.html; grep -o '<title>[^<]*' /tmp/p.html
python3 -c "
import re;h=open('/tmp/p.html').read();t=re.sub(r'<script.*?</script>|<style.*?</style>','',h,flags=re.S);t=re.sub(r'<[^>]+>',' ',t);t=re.sub(r'\s+',' ',t);print('본문 글자',len(t));print(t[:400])"
echo "== 홈"; curl -sL $S/ -o /tmp/h.html -w "status %{http_code}\n"; grep -o 'href="/blog/[^"]*"' /tmp/h.html | sort -u | wc -l
echo "== 블로그 목록"; curl -sL $S/blog -w "\nstatus %{http_code}\n" -o /tmp/b.html; grep -o 'href="/blog/[^"]*"' /tmp/b.html | sort -u | wc -l
echo "== www, vercel"; for u in https://www.myinfobay.com/ https://commonsense-one.vercel.app/; do curl -s -o /dev/null -w "$u %{http_code} -> %{redirect_url}\n" $u; done
