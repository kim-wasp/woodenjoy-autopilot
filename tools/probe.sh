#!/bin/bash
# 12/13 계정별 토큰: 누구 토큰인지, 키워드 검색 되는지
for v in THREADS_TOKEN THREADS_TOKEN_INFOBAY THREADS_TOKEN_SISIBIBI THREADS_TOKEN_FORSMARTLIFE; do
  t="${!v}"; [ -z "$t" ] && { echo "$v 없음"; continue; }
  who=$(curl -s "https://graph.threads.net/v1.0/me?fields=username&access_token=$t" | jq -r '.username // .error.message')
  ks=$(curl -s "https://graph.threads.net/v1.0/keyword_search?q=%EC%9B%90%EB%AA%A9&search_type=RECENT&access_token=$t" | jq -c 'if .data then "검색 OK \(.data|length)개" else .error.code end')
  echo "$v @$who 키워드검색=$ks"
done
