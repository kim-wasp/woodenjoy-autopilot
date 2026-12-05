#!/bin/bash
# 점검용 (필요할 때 바꿔 써요)
# 12/5: 네이버 색인 확인(uplika 통합검색) 시험 2건 (Claude 안 씀)
python3 - <<'PY'
import sys; sys.path.insert(0, "tools")
import index_check as ic
items = [("https://blog.naver.com/cafe_peanut/224503544410", "소파꺼짐 셀프 수리, 스펀지만 넣으면 또 꺼져요… 타카로 밴드부터"),
         ("https://sisibibinote.kr/posts/choo-kyung-ho-acquittal-first-trial-reasons-appeal/", "추경호 1심 무죄 이유 3가지, 구형 20년인데 왜? 특검 항소로 2심 간다")]
print("결과", ic.naver_found_batch(items))
PY
