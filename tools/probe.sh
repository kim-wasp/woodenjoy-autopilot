#!/bin/bash
curl -s -A "Mozilla/5.0" https://forsmartlife.com/health-calculators/ > /tmp/c.html
python3 - <<'PY'
import re
h=open('/tmp/c.html').read()
s=h[h.find('function wnBmi')-10:]; s=s[:s.find('</script>')]
print("AMP", s.count('&#038;'), s.count('&amp;'), s.count('&&'), "P_TAGS", s.count('<p>'), s.count('</p>'), "BR", s.count('<br'))
print("TAIL", s[-400:].replace('{','(L)').replace('}','(R)').replace("\n","⏎"))
for i in ['h','w','sx','wc','bmiOut','age','mo','pg','fluOut']:
    print("ID", i, len(re.findall(r'id="%s"'%i, h)))
print("SCRIPTS", len(re.findall(r'<script', h)), "rocket" in h, "litespeed" in h.lower(), "data-cfasync" in h, "autoptimize" in h.lower(), "type=\"rocketlazyloadscript\"" in h)
i=h.find('<script>\nfunction wnBmi'); print("OPEN", repr(h[i-80:i+20]))
PY
