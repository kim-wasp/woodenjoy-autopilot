#!/bin/bash
# 12/11 사장님 승인: 우드엔조이 스레드에 원목가구 주문 글 올리기 (본문 → 정보 댓글 → 상담 대댓글). Claude 안 씀
python3 - <<'PY'
import os, json, time, requests
TH = "https://graph.threads.net/v1.0"
tok = os.environ["THREADS_TOKEN"]
f = "content/woodenjoy/_manual/2026-12-11-furniture-order-threads.json"
d = json.load(open(f))
if d.get("published"):
    print("이미 올림", d["published"]); raise SystemExit
ids, parent = [], None
for t in d["posts"]:
    assert len(t) <= 500, len(t)
    data = {"text": t, "media_type": "TEXT", "access_token": tok}
    if parent:
        data["reply_to_id"] = parent
    c = requests.post(f"{TH}/me/threads", data=data, timeout=30).json()
    time.sleep(8)
    p = requests.post(f"{TH}/me/threads_publish", data={"creation_id": c["id"], "access_token": tok}, timeout=30).json()
    print("올림", p)
    parent = p["id"]; ids.append(parent)
    time.sleep(5)
link = requests.get(f"{TH}/{ids[0]}", params={"fields": "permalink", "access_token": tok}, timeout=30).json().get("permalink")
print("주소", link)
d["published"] = {"ids": ids, "permalink": link, "at": time.strftime("%Y-%m-%d %H:%M")}
json.dump(d, open(f, "w"), ensure_ascii=False, indent=2)
PY
for i in 1 2 3; do git add content/woodenjoy/_manual; git -c user.name=probe -c user.email=probe@local commit -qm "원목가구 주문 스레드 기록" || break; git pull -q --rebase && git push -q && break; sleep 5; done
