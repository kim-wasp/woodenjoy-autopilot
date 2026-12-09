#!/bin/bash
# 12/9 사장님 승인: 우드엔조이 샤시 틈막이 글 스레드 링크 대댓글을 쿠팡 제시 대가성 문구로 다시 달기 (새로 달고 → 옛 대댓글 지우기). Claude 안 씀
python3 - <<'PY'
import os, sys, json, glob, re, time, requests
from pathlib import Path
sys.path.insert(0, "engine")
import importlib.util as u
sp = u.spec_from_file_location("ep", "engine/publish.py"); m = u.module_from_spec(sp); sp.loader.exec_module(m)
TH = "https://graph.threads.net/v1.0"
tok = os.environ["THREADS_TOKEN"]
site = json.load(open("sites/woodenjoy/site.json"))
d = Path(glob.glob("content/woodenjoy/2026-12-07-sash*")[0]); post = json.load(open(d / "post.json"))
ids = post["published"]["threads"]
OLD, PARENT = ids[2], ids[1]
if post["published"].get("threads_cp_fixed"):
    print("이미 고침", post["published"]["threads_cp_fixed"]); sys.exit()
old = requests.get(f"{TH}/{OLD}", params={"fields": "id,text,permalink", "access_token": tok}, timeout=30).json()
print("옛 대댓글:", json.dumps(old, ensure_ascii=False)[:600])
links = [x for x in re.findall(r"https?://\S+", old.get("text", "")) if "coupang" not in x]
if not links:
    print("블로그 링크를 못 찾아서 멈춤"); sys.exit(1)
blog = links[-1]
text = m.threads_coupang(site, d, post, list(post["threads"]["posts"]))[-1].replace("{LINK}", blog)
assert text.startswith(m.THREADS_CP_NOTE) and len(text) <= 500, len(text)
c = requests.post(f"{TH}/me/threads", data={"text": text, "media_type": "TEXT", "reply_to_id": PARENT, "access_token": tok}, timeout=30).json()
print("컨테이너", c)
time.sleep(8)
p = requests.post(f"{TH}/me/threads_publish", data={"creation_id": c["id"], "access_token": tok}, timeout=30).json()
print("새 대댓글", p)
if not p.get("id"):
    sys.exit(1)
new = requests.get(f"{TH}/{p['id']}", params={"fields": "id,text,permalink", "access_token": tok}, timeout=30).json()
print("확인:", json.dumps(new, ensure_ascii=False)[:700])
r = requests.delete(f"{TH}/{OLD}", params={"access_token": tok}, timeout=30)
print("옛 대댓글 지우기", r.status_code, r.text[:200])
post["published"]["threads"] = [ids[0], ids[1], p["id"]]
post["published"]["threads_cp_fixed"] = {"old": OLD, "new": p["id"], "deleted": r.ok, "at": time.strftime("%Y-%m-%d %H:%M")}
json.dump(post, open(d / "post.json", "w"), ensure_ascii=False, indent=2)
PY
git add content/woodenjoy && git -c user.name=probe -c user.email=probe@local commit -qm "샤시 틈막이 스레드 대댓글 다시 달기 기록" && git pull -q --rebase && git push -q || true
