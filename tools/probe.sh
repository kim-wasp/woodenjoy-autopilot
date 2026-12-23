#!/bin/bash
# 12/23 forsmartlife 건강 계산기 페이지 원본 확인 (읽기만)
curl -s -A "Mozilla/5.0" https://forsmartlife.com/health-calculators/ > /tmp/c.html
echo "SIZE $(wc -c < /tmp/c.html)"
grep -o 'onclick="[^"]*"' /tmp/c.html | head; grep -c "function wnBmi" /tmp/c.html
python3 - <<'PY'
import re
h=open('/tmp/c.html').read()
i=h.find('function wnBmi'); print("SCRIPT", h[max(0,i-200):i+900].replace("\n","⏎"))
print("CSP", re.findall(r'<meta[^>]+Content-Security[^>]+>', h)[:2])
PY
curl -sI -A "Mozilla/5.0" https://forsmartlife.com/health-calculators/ | grep -i "content-security\|cf-\|server" | head
