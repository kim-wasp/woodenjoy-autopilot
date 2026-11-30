#!/bin/bash
# 점검용 (필요할 때 바꿔 써요)
# 11/30: ntfy 시험 알림 (새 주제로 휴대폰에 오는지)
[ -z "$NTFY_TOPIC" ] && { echo "NTFY_TOPIC 없음"; exit 0; }
python3 - <<'PY'
import json, os, urllib.request
body = json.dumps({"topic": os.environ["NTFY_TOPIC"].strip(), "title": "콘텐츠 스튜디오 시험 알림",
                   "message": "이 알림이 보이면 실패 알림이 정상으로 와요.", "tags": ["white_check_mark"]}, ensure_ascii=False).encode()
print("알림", urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/", data=body, headers={"Content-Type": "application/json"}), timeout=20).status)
PY
