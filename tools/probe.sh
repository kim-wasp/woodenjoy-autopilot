#!/bin/bash
# 12/24 사장님 승인: forsmartlife 옛 글 65편 휴지통, 남은 글 정리, 작성자 wellnote0707
python3 tools/fsl_reset.py --apply
git config user.name "github-actions"; git config user.email "actions@github.com"
git add status/audit/fsl_reset.json sites/forsmartlife/rewrite_topics.json && git commit -qm "forsmartlife 정리 적용 12/24 (옛 글 휴지통, 주제 목록)" && (git push -q || (git pull -q --rebase && git push -q))
