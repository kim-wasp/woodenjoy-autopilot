#!/bin/bash
# 점검용 (필요할 때 바꿔 써요)
# 12/3: forsmartlife 네이버 수집 점검 (Claude 안 씀)
Y="Mozilla/5.0 (compatible; Yeti/1.1; +https://naver.me/spd)"
echo "== robots"; curl -s -A "$Y" https://forsmartlife.com/robots.txt
for u in https://forsmartlife.com/ https://forsmartlife.com/insomnia-symptoms-10-minute-rule-when-to-see-docto/ https://forsmartlife.com/flu-vaccine-november-2026-free-eligibility-timing/ https://forsmartlife.com/feed/ https://forsmartlife.com/sitemap_index.xml; do
  curl -s -o /tmp/p -A "$Y" -w "== $u %{http_code} %{content_type} %{time_total}s %{size_download}B\n" "$u"
  grep -oE '<meta name="robots"[^>]*>|<meta name="naver-site-verification"[^>]*>|<link rel="canonical"[^>]*>' /tmp/p | head -3
  grep -ciE "captcha|cf-chl|challenge-platform|wordfence|access denied" /tmp/p
done
curl -s -A "$Y" https://forsmartlife.com/feed/ | grep -c "<item>"
