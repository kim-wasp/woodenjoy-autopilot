#!/bin/bash
# 점검용 (필요할 때 바꿔 써요)
# 12/7: forsmartlife 미세먼지 글 6편 서로 링크로 묶기 (사장님 승인, Claude 안 씀). 이미 넣은 글은 건너뜀
python3 - <<'PY'
import os, json, requests, html
base = "https://forsmartlife.com/wp-json/wp/v2"
auth = ("gracelyun28", os.environ["WP_FORSMARTLIFE_PASS"])
slugs = ["fine-dust-bad-day-outing-kf80-kf94-mask", "yellow-dust-mask-reuse-guide-2026", "fine-dust-health-tips",
         "fine-dust-ventilation-air-purifier-tips", "fine-dust-skin-trouble", "fine-dust-detox-routine"]
posts = {}
for s in slugs:
    r = requests.get(f"{base}/posts", params={"slug": s, "context": "edit", "_fields": "id,link,title,content"}, auth=auth, timeout=30)
    j = r.json()
    if not j: print("없음", s); continue
    p = j[0]; posts[s] = {"id": p["id"], "link": p["link"], "title": html.unescape(p["title"]["raw"]), "raw": p["content"]["raw"]}
print("찾은 글", len(posts))
for s, p in posts.items():
    if "dust-cluster" in p["raw"]:
        print("이미 있음", s); continue
    others = [q for k, q in posts.items() if k != s]
    items = "".join(f'<li><a href="{q["link"]}">{html.escape(q["title"])}</a></li>' for q in others)
    block = ('\n\n<!-- wp:html -->\n<!-- dust-cluster -->\n<div class="related-cluster" style="margin:28px 0;padding:16px 18px;border:1px solid #d9e2e1;border-radius:10px;background:#f6f9f8">'
             '<p style="margin:0 0 8px;font-weight:700">미세먼지·황사, 같이 보면 좋은 글</p><ul style="margin:0;padding-left:20px">' + items + '</ul></div>\n<!-- /wp:html -->\n')
    r = requests.post(f"{base}/posts/{p['id']}", json={"content": p["raw"] + block}, auth=auth, timeout=60)
    print("넣음" if r.ok else f"실패 {r.status_code} {r.text[:120]}", s)
PY
