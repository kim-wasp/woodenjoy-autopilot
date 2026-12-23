#!/bin/bash
# 12/23 forsmartlife 건강 계산기 고치기 (스크립트 & 제거) → 실제 페이지 다시 확인
python3 tools/fsl_pages.py calculators
sleep 5
curl -s -A "Mozilla/5.0" "https://forsmartlife.com/health-calculators/?nocache=$(date +%s)" > /tmp/c.html
python3 - <<'PY'
h=open('/tmp/c.html').read()
s=h[h.find('function wnBmi'):]; s=s[:s.find('</script>')]
open('/tmp/s.js','w').write(s)
print("AMP_LEFT", s.count('&#038;'), s.count('&'))
PY
node --check /tmp/s.js && echo "SCRIPT_OK"
