#!/bin/bash
# 12/24 카드 자동 맞춤 시험: 예전에 '계정명 자리 침범'으로 걸린 카드 8세트를 새 맞춤으로 다시 그려 봐요 (Claude 안 씀, 저장 안 함)
npm i -s playwright@1 >/dev/null 2>&1; npx playwright install --with-deps chromium >/dev/null 2>&1
for d in content/infobay/2026-11-03-condolence-money-how-much-2026 content/infobay/2026-11-08-year-end-party-skip-company-dinner-2026 content/infobay/2026-11-26-wedding-flower-wreath-check-before-order-2026 content/infobay/2026-12-06-average-funeral-cost-estimate-check-2026 content/infobay/2026-12-20-decibel-meter-app-noise-evidence-2026 content/woodenjoy/2026-11-15-silicone-caulking-how-to-types content/woodenjoy/2026-11-22-window-condensation-tape-humidity content/woodenjoy/2026-11-25-window-frame-mold-removal-silicone-bleach-vinegar; do
  t=/tmp/r/$(basename $d); mkdir -p $t; cp -r $d/* $t/
  python3 - "$t" "$d" <<'PY'
import sys, os, json, subprocess
sys.path.insert(0, "engine"); import generate
t, d = sys.argv[1], sys.argv[2]
site = generate.load_site(d.split("/")[1])
from pathlib import Path
iss = generate.render_cards(site, Path(t))
over = [x for x in iss if "계정명" in x or "내려옴" in x]
print("RESULT", d.split("/")[-1][:40], "남은 문제", len(iss), "넘침", len(over), over[:3])
PY
done
