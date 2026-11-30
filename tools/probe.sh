#!/bin/bash
# 점검용 (필요할 때 바꿔 써요)
# 11/30: 카드 자동 맞춤 시험 — 예전에 '계정명 자리 침범/빈 공간'으로 떨어진 글 카드를 다시 그려 보기 (Claude 안 씀)
sudo apt-get install -y -qq fonts-noto-cjk >/dev/null 2>&1
npm install --silent >/dev/null 2>&1; npx playwright install --with-deps chromium >/dev/null 2>&1
cd engine
for d in infobay/2026-11-03-condolence-money-how-much-2026 infobay/2026-11-08-year-end-party-skip-company-dinner-2026 infobay/2026-11-26-wedding-flower-wreath-check-before-order-2026 woodenjoy/2026-11-15-silicone-caulking-how-to-types woodenjoy/2026-11-22-window-condensation-tape-humidity woodenjoy/2026-11-25-window-frame-mold-removal-silicone-bleach-vinegar; do
  echo "== $d"
  python3 -c "
import sys; sys.path.insert(0,'.')
from generate import render_cards
from common import load_site, ROOT
site=load_site('${d%%/*}'); print('결과:', render_cards(site, ROOT/'content/$d') or '통과')
" 2>&1 | grep -E "결과|점검" | head -8
done
