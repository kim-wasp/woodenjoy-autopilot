#!/bin/bash
# 워크플로가 실패하면 휴대폰(ntfy)으로 바로 알려요. 누르면 실패한 실행 기록이 열려요. (2026-11-29)
# 사용: 워크플로 마지막에  if: failure()  단계로  bash tools/notify_fail.sh "<무엇>"
[ -z "$NTFY_TOPIC" ] && { echo "NTFY_TOPIC 없음"; exit 0; }
what="${1:-$GITHUB_WORKFLOW}"
url="$GITHUB_SERVER_URL/$GITHUB_REPOSITORY/actions/runs/$GITHUB_RUN_ID"
msg="$what 이(가) 실패했어요. 글이 안 만들어졌거나 안 올라갔을 수 있어요. 누르면 기록을 볼 수 있어요. Claude에게 '실패 알림 확인해줘'라고 하시면 돼요."
python3 - "$NTFY_TOPIC" "$what" "$msg" "$url" <<'PY'
import json, sys, urllib.request
topic, what, msg, url = sys.argv[1:5]
body = json.dumps({"topic": topic.strip(), "title": f"⚠ 실패: {what}"[:80], "message": msg, "click": url,
                   "tags": ["warning"], "priority": 4, "actions": [{"action": "view", "label": "기록 보기", "url": url}]}, ensure_ascii=False).encode()
try:
    print("알림", urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/", data=body, headers={"Content-Type": "application/json"}), timeout=20).status)
except Exception as e:  # noqa: BLE001
    print("알림 실패", e)
PY
exit 0
