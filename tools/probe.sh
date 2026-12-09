#!/bin/bash
# 12/9: 숫자 출처 대조 시험 2차 (출처 25개까지, 조문 번호·우리 측정치 제외) — Claude 안 씀
python3 - <<'PY'
import sys, json, re, glob
sys.path.insert(0, "engine")
import sources
for d in sorted(glob.glob("content/sisibibi/2026-1*"))[-8:] + sorted(glob.glob("content/forsmartlife/2026-1*"))[-8:] + sorted(glob.glob("content/woodenjoy/2026-1*"))[-4:]:
    try:
        p = json.load(open(d + "/post.json")); md = open(d + "/article.md").read()
    except Exception as e:
        continue
    urls = [s.get("url") for s in p.get("sources") or [] if isinstance(s, dict)] + re.findall(r"\]\((https?://[^)\s]+)\)", md)
    print(d.split("/")[-2], d.split("/")[-1][:40], sources.factcheck(md, urls))
PY
