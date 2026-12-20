#!/bin/bash
# 12/20 시시비비 보강 2편 다시 (재초환: 핵심이 너무 김 / 토허제: 너무 짧음)
git clone -q --depth 1 "https://x-access-token:${SISIBIBI_TOKEN}@github.com/kim-wasp/sisibibinote.git" /tmp/sb
UPGRADE_NOTE="[이번 글 특히] 핵심(## 더 자세히 위쪽)은 소제목 3개, 합계 600~1,000자를 꼭 지켜요(넘치는 내용은 더 자세히로). 더 자세히는 1,800~2,600자를 꼭 채워요. 전체 2,600~4,500자." \
python3 tools/sisibibi_upgrade.py /tmp/sb 2026-11-29-jaechohwan 2026-12-08-toheoje
git config user.name "autopilot"; git config user.email "autopilot@users.noreply.github.com"
git add status/sisibibi_upgrade status/usage* 2>/dev/null; git commit -qm "시시비비 보강본 2편 다시" && git pull -q --rebase && git push -q && echo "저장 완료"
