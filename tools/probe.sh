#!/bin/bash
# 12/20 시시비비 기존 글 15편 보강 (사장님 승인, 일회성) → status/sisibibi_upgrade/ 에 저장만
git clone -q --depth 1 "https://x-access-token:${SISIBIBI_TOKEN}@github.com/kim-wasp/sisibibinote.git" /tmp/sb
python3 tools/sisibibi_upgrade.py /tmp/sb \
  2026-11-08-fabricated 2026-11-30-party-membership 2026-12-07-impeachment 2026-11-25-confirmation 2026-11-05-yoon-election \
  2026-11-09-ppp-rally 2026-12-05-hearing 2026-11-26-basic-pension 2026-11-29-jaechohwan 2026-12-08-toheoje \
  2026-12-09-sanggo 2026-12-10-filibuster 2026-12-14-supreme-court 2026-12-18-na-kyung-won 2026-12-19-gihwansong
git config user.name "autopilot"; git config user.email "autopilot@users.noreply.github.com"
git add status/sisibibi_upgrade status/usage* 2>/dev/null; git commit -qm "시시비비 기존 글 보강본 (확인 전)" && git pull -q --rebase && git push -q && echo "저장 완료"
