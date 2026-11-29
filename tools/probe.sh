#!/bin/bash
# 점검용 (필요할 때 바꿔 써요)
# 11/29: 네이버 데이터랩(검색어 트렌드·쇼핑인사이트) 키가 실제로 되는지 (Claude 안 씀, 무료)
cd engine && python3 - <<'PY'
import naver_datalab as dl
print("키 종류:", "데이터랩 전용" if dl.secret("NAVER_DATALAB_ID", required=False) else "검색 API 와 같은 키")
print("검색어 트렌드 최근 2주 증가율:", dl.search_growth(["결로", "문풍지", "생계급여", "독감", "축의금"]))
print("계절 최고 달(결로):", dl.season_peak("결로"))
print("쇼핑 클릭 증가율:", dl.shop_growth(["문풍지", "단열필름", "실리콘건"]))
print("막힌 API:", {k: v for k, v in dl._OFF.items() if v})
PY
