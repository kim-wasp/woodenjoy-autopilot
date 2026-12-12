#!/bin/bash
# 12/12: 주간 성적표 다시 (제목 모르는 글 빼고) → status/winning_patterns.json
python3 tools/weekly_learn.py --force
python3 -c "
import json;d=json.load(open('status/winning_patterns.json'))
for k,v in d.get('sites',{}).items(): print('==',k,v.get('summary'),'| 스레드',v.get('threads_n'),'구글',v.get('gsc_n')); [print('  T',r) for r in v.get('threads_rules',[])]; [print('  G',r) for r in v.get('title_rules',[])]"
for i in 1 2 3; do git add status/winning_patterns.json; git -c user.name=probe -c user.email=probe@local commit -qm "첫 주간 성적표" || break; git pull -q --rebase && git push -q && break; sleep 5; done
