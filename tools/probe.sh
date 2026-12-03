#!/bin/bash
# 점검용 (필요할 때 바꿔 써요)
# 12/3: forsmartlife 사이트맵 저장 후 확인 (Claude 안 씀)
for u in https://forsmartlife.com/sitemap_index.xml https://forsmartlife.com/post-sitemap.xml "https://forsmartlife.com/post-sitemap.xml?x=$(date +%s)"; do
  echo "== $u"; curl -sI "$u" | grep -iE "^(HTTP|x-cache|x-litespeed|x-proxy|x-srcache|cf-|age|server|x-kinsta|x-powered)"
  curl -s "$u" | grep -c "<loc>"; curl -s "$u" | grep -oE "<lastmod>[^<]*" | head -3
  curl -s "$u" | grep -oE "insomnia[^<]*|daebong[^<]*|wrist-pain[^<]*|kimjang[^<]*|standing-up[^<]*" | head
done
curl -s https://forsmartlife.com/insomnia-symptoms-10-minute-rule-when-to-see-docto/ | grep -oE '<meta name="robots"[^>]*>'
