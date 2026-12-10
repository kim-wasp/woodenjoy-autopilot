#!/bin/bash
# 12/10: 시시비비 ads.txt 확인 (조회만)
for u in https://sisibibinote.kr/ads.txt http://sisibibinote.kr/ads.txt https://www.sisibibinote.kr/ads.txt http://www.sisibibinote.kr/ads.txt https://sisibibinote.kr/robots.txt; do
  echo "== $u"; curl -s -o /tmp/b -D - -A "Mozilla/5.0 (compatible; Mediapartners-Google)" --max-time 20 "$u" | grep -iE "^HTTP|^location|^content-type|^cf-|^server"; head -c 300 /tmp/b; echo
done
dig +short sisibibinote.kr; dig +short www.sisibibinote.kr
