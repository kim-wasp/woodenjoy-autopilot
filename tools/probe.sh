#!/bin/bash
# 점검용 (필요할 때 바꿔 써요)
# 11/29: 쿠팡 실적 정리 스크립트 확인 (Claude 안 씀)
python3 tools/coupang_report.py && python3 -c "import json;d=json.load(open('status/coupang_report.json'));print(d['total_30d']);print(d['by_post']);[print(o) for o in d['orders']]"
