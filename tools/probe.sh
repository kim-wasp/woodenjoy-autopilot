#!/bin/bash
# 12/10: 구글 검색 성적에 순위 변화·나눠 먹기·클릭 감소 추가 → 한 번 돌려서 결과 저장 (Claude 안 씀, 알림 안 보냄)
pip install -q cryptography && python3 tools/gsc_report.py
python3 - <<'PY'
import json
d = json.load(open("status/gsc_report.json"))
for sid, s in d["sites"].items():
    if s.get("error"):
        print(sid, "실패", s["error"]); continue
    print("==", sid, "fix:", s["fix"])
    print("  나눠먹기:", json.dumps(s["cannibal"][:3], ensure_ascii=False)[:600])
    print("  떨어짐:", json.dumps(s["losers"][:3], ensure_ascii=False)[:400])
    print("  새 검색어:", [x["query"] for x in s["new_queries"][:8]])
    print("  클릭 감소:", json.dumps(s["decay"][:3], ensure_ascii=False)[:300])
    print("  노출 검색어 수:", len(s["all_queries"]))
PY
for i in 1 2 3; do git add status/gsc_report.json; git -c user.name=probe -c user.email=probe@local commit -qm "구글 성적 갱신" || break; git pull -q --rebase && git push -q && break; sleep 5; done
