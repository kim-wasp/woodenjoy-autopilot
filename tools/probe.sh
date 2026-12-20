#!/bin/bash
# 12/20 시시비비 독자 투표 붙이기 (한 번)
set -e
git clone -q "https://x-access-token:${SISIBIBI_TOKEN}@github.com/kim-wasp/sisibibinote.git" /tmp/sb
python3 tools/sisibibi_polls.py /tmp/sb
cd /tmp/sb && git config user.name "autopilot" && git config user.email "autopilot@users.noreply.github.com"
git add -A static/js posts && git commit -qm "독자 투표 붙이기 (설정, 기존 글 투표 카드)" && git push -q && echo "사이트 반영 완료"
cd - >/dev/null
git config user.name "autopilot"; git config user.email "autopilot@users.noreply.github.com"
git add content/sisibibi status/usage* 2>/dev/null; git commit -qm "시시비비 글 정보에 투표 카드 id" && git pull -q --rebase && git push -q && echo "스튜디오 반영 완료"
