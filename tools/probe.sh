#!/bin/bash
# 점검용 (필요할 때 바꿔 써요)
# 12/3: 시시비비 글 화면 글자 인코딩(charset) 확인 (Claude 안 씀)
for u in https://sisibibinote.kr/posts/real-estate-bomb-passing-meaning-public-purchase/ https://sisibibinote.kr/ https://myinfobay.com/blog/condolence-money-how-much-2026; do
  echo "== $u"; curl -sI -A "Mozilla/5.0 (compatible; Yeti/1.1; +https://naver.me/spd)" "$u" | grep -iE "^(HTTP|content-type|server|cf-|x-vercel|cache)"
  curl -s -A "Yeti" "$u" | head -c 400 | tr '\n' ' '; echo
done
