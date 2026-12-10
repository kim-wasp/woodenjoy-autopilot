#!/bin/bash
# 12/10 사장님 승인: myinfobay 글 본문의 옛 주소(commonsense-one.vercel.app) 내부 링크를 myinfobay.com 으로 (Supabase posts 표, 링크 주소만)
python3 - <<'PY'
import os, sys, requests
sys.path.insert(0, "engine")
from common import supabase_base
base = supabase_base(os.environ["SUPABASE_URL"]); key = os.environ["SUPABASE_SERVICE_KEY"]
h = {"apikey": key, **({} if key.startswith("sb_") else {"Authorization": f"Bearer {key}"})}
OLD, NEW = "https://commonsense-one.vercel.app", "https://myinfobay.com"
rows = requests.get(f"{base}/rest/v1/posts", headers=h, params={"select": "slug,content_html,content_md"}, timeout=60).json()
print("글", len(rows))
n = 0
for r in rows:
    blob = (r.get("content_html") or "") + (r.get("content_md") or "")
    if OLD not in blob:
        continue
    patch = {"content_html": (r.get("content_html") or "").replace(OLD, NEW), "content_md": (r.get("content_md") or "").replace(OLD, NEW)}
    x = requests.patch(f"{base}/rest/v1/posts", headers={**h, "Content-Type": "application/json"}, params={"slug": f"eq.{r['slug']}"}, json=patch, timeout=60)
    print(" 고침", r["slug"], x.status_code, blob.count(OLD), "곳")
    n += 1
print("고친 글", n)
rows = requests.get(f"{base}/rest/v1/posts", headers=h, params={"select": "slug,content_html,content_md"}, timeout=60).json()
print("남은 글", [r["slug"] for r in rows if OLD in (r.get("content_html") or "") + (r.get("content_md") or "")])
PY
sleep 20
for u in wedding-gift-money-how-much-2026 funeral-condolence-etiquette-mistakes-2026; do echo "$u 옛주소 $(curl -s https://myinfobay.com/blog/$u | grep -c 'commonsense-one') 새주소링크 $(curl -s https://myinfobay.com/blog/$u | grep -o 'myinfobay.com/blog/[a-z0-9-]*' | sort -u | wc -l)"; done
echo 끝
