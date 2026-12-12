#!/bin/bash
# 12/12: 우드엔조이 스레드 썰 소재 첫 수집 (Claude 웹 검색 1번)
python3 engine/threads_sseol.py collect woodenjoy
python3 -c "
import json;d=json.load(open('status/threads_sseol.json'))
for x in d['woodenjoy']['items']: print('-', x['title'], '|', x['source'], '|', x['url'][:80])"
for i in 1 2 3; do git add status/threads_sseol.json; git -c user.name=probe -c user.email=probe@local commit -qm "썰 소재 첫 수집" || break; git pull -q --rebase && git push -q && break; sleep 5; done
