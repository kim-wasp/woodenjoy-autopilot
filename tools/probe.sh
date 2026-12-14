#!/bin/bash
# 12/14 우드엔조이 스레드 링크 대댓글 확인
for id in 18439004779146278 18094442468699637 17899647975614231 18175908130463592 18108725855149813 17919983781519756 18126284140941524 18034536413879447 18154391908549357 18091842776309413 18125426338987827; do
  t=$(curl -s "https://graph.threads.net/v1.0/$id?fields=text,timestamp&access_token=$THREADS_TOKEN" | jq -r '(.timestamp // "") + " | " + ((.text // .error.message) | gsub("\n";" / ") | .[0:160])')
  v=$(curl -s "https://graph.threads.net/v1.0/$id/insights?metric=views,clicks&access_token=$THREADS_TOKEN" | jq -c '[.data[]? | {(.name): (.values[0].value // .total_value.value)}] | add // .error.message')
  echo "R $id | $t | $v"
done
