#!/bin/bash
# 12/24 SEO/AEO/GEO 점검 (읽기만)
python3 tools/seo_audit.py
git config user.name "github-actions"; git config user.email "actions@github.com"
git add status/audit/seo1224.json && git commit -qm "점검: SEO/AEO/GEO 12/24" && (git push -q || (git pull -q --rebase && git push -q))
