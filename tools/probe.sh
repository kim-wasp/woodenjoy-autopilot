#!/bin/bash
# 12/24 forsmartlife 애드센스 두 번째 거절 점검 (읽기만, 사이트는 고치지 않음)
set -x
O=status/audit/fsl1224; mkdir -p $O
python3 tools/wp_dump_posts.py && cp status/audit/posts-dump.json $O/posts.json
python3 tools/wp_audit.py https://forsmartlife.com $O/public.json
python3 - <<'PY'
import base64, json, os, re, html, requests, sys
sys.path.insert(0, "tools")
O = "status/audit/fsl1224"
B = "https://forsmartlife.com/wp-json/wp/v2"
A = {"Authorization": "Basic " + base64.b64encode(f"gracelyun28:{os.environ['WP']}".encode()).decode(), "User-Agent": "Mozilla/5.0"}
cnt = {}
for st in ["publish", "private", "draft", "pending", "future", "trash"]:
    r = requests.get(B + "/posts", headers=A, params={"per_page": 1, "status": st, "context": "edit"}, timeout=60)
    cnt[st] = r.headers.get("X-WP-Total", r.status_code)
pages = requests.get(B + "/pages", headers=A, params={"per_page": 100, "context": "edit", "status": "publish,private,draft"}, timeout=60).json()
pg = [{"id": p["id"], "slug": p["slug"], "status": p["status"], "title": p["title"]["raw"], "raw": p["content"]["raw"][:6000]} for p in pages]
U = {"User-Agent": "Mozilla/5.0"}
home = requests.get("https://forsmartlife.com/", headers=U, timeout=60).text
posts = json.load(open(f"{O}/posts.json"))["posts"]
sample = sorted(posts, key=lambda p: p["date"])[-1]["link"]
one = requests.get(sample, headers=U, timeout=60).text
open(f"{O}/home.html", "w").write(home); open(f"{O}/sample.html", "w").write(one)
from index_check import google_token
from datetime import date, timedelta
tok = google_token(); g = {}
if tok:
    end = date.today() - timedelta(days=2)
    for d in (90, 28):
        r = requests.post("https://searchconsole.googleapis.com/webmasters/v3/sites/https%3A%2F%2Fforsmartlife.com%2F/searchAnalytics/query",
            headers={"Authorization": "Bearer " + tok}, json={"startDate": str(end - timedelta(days=d)), "endDate": str(end), "dimensions": ["page"], "rowLimit": 1000}, timeout=60)
        g[f"pages{d}"] = r.json().get("rows", [])
json.dump({"counts": cnt, "pages": pg, "sample": sample, "gsc": g}, open(f"{O}/meta.json", "w"), ensure_ascii=False, indent=1)
print("counts", cnt, "pages", [(p["slug"], p["status"]) for p in pg], "gsc90 rows", len(g.get("pages90", [])))
PY
git config user.name "github-actions"; git config user.email "actions@github.com"
git add $O && git commit -qm "점검: forsmartlife 애드센스 거절 점검 자료 12/24" && (git push -q || (git pull -q --rebase && git push -q))
