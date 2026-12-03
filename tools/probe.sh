#!/bin/bash
# 점검용 (필요할 때 바꿔 써요)
# 12/3: myinfobay 사이트맵 '일시적인 처리 오류' 원인 + 글로 들어오는 내부 링크 (Claude 안 씀)
GB="Mozilla/5.0 (Linux; Android 6.0.1; Nexus 5X Build/MMB29P) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Mobile Safari/537.36 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
for i in 1 2 3 4 5; do curl -s -o /dev/null -A "$GB" -w "sitemap %{http_code} %{content_type} %{time_total}s %{size_download}B\n" https://myinfobay.com/sitemap.xml; done
curl -sI -A "$GB" https://myinfobay.com/sitemap.xml | grep -iE "^(HTTP|content-type|cache|x-|cf-|vary|location)"
curl -s -A "$GB" https://myinfobay.com/sitemap.xml | head -c 600; echo
echo "== robots"; curl -s https://myinfobay.com/robots.txt
echo "== /blog 에서 글 링크"; curl -s -A "$GB" https://myinfobay.com/blog | grep -oE 'href="/blog/[^"]+"' | sort -u | head -30
echo "== 홈에서 글 링크"; curl -s -A "$GB" https://myinfobay.com/ | grep -oE 'href="/blog/[^"]*"' | sort -u | head -30
echo "== 글 화면 (funeral) 응답"; for i in 1 2 3; do curl -s -o /dev/null -A "$GB" -w "%{http_code} %{time_total}s\n" https://myinfobay.com/blog/funeral-condolence-etiquette-mistakes-2026; done
