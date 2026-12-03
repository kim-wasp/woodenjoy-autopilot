#!/bin/bash
# 점검용 (필요할 때 바꿔 써요)
# 12/3: forsmartlife 사이트맵에 최근 글이 빠진 이유 (캐시?) + 플러그인 목록 (Claude 안 씀)
U="https://forsmartlife.com/post-sitemap.xml"
for q in "" "?nocache=$(date +%s)"; do
  echo "== $U$q"; curl -sI "$U$q" | grep -iE "^(HTTP|cache|cf-|age|x-|last-modified|server)"
  curl -s "$U$q" | grep -c "<loc>"; curl -s "$U$q" | grep -oE "insomnia[^<]*|daebong[^<]*|wrist-pain[^<]*|kimjang[^<]*" | head
done
python3 - <<'PY'
import os, requests
auth=(os.environ.get("WP_USER","") or "admin", os.environ.get("WP_FORSMARTLIFE_PASS",""))
for user in [os.environ.get("WP_USER")] if os.environ.get("WP_USER") else []:
    pass
import json
site=json.load(open("sites/forsmartlife/site.json"))
bl=site.get("blog",{})
u=bl.get("user") or bl.get("username")
r=requests.get("https://forsmartlife.com/wp-json/wp/v2/plugins",auth=(u,os.environ["WP_FORSMARTLIFE_PASS"]),timeout=30)
print("plugins",r.status_code)
if r.ok:
    for p in r.json(): print("  ",p["status"],p["name"],p.get("version"))
r=requests.get("https://forsmartlife.com/wp-json/wp/v2/posts",params={"per_page":8,"_fields":"slug,status,date,modified"},auth=(u,os.environ["WP_FORSMARTLIFE_PASS"]),timeout=30)
for p in r.json(): print("  post",p)
PY
