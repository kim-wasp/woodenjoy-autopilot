# 네이버 키우기 예약 작업 순서 (매일 저녁)

> 2026-12-30 사장님 결정: 서로이웃 신청(1단계)과 후보 뽑기(3단계)는 중단. 2단계(승인된 글에 구매 가이드 링크)와 4단계만 해요. 다시 켜라고 하시기 전에는 이웃 신청을 보내지 않아요.

사장님(김종우)께는 존댓말 한국어로, 짧게. 답장에 별표 강조, 큰따옴표, 가운뎃점, 글머리 기호 점을 쓰지 않아요.
uplika 도구로 하는 일은 모두 한 번에 하나씩, 답을 읽고 다음으로 가요. 토큰·비밀키는 다루거나 출력하지 않아요.

## 0. 준비
1. 저장소 kim-wasp/woodenjoy-autopilot 을 push 권한으로 받아요 (add_repo access push 후 clone, 있으면 git pull).
2. uplika bridge_status 로 네이버 확장이 켜져 있는지 봐요. 꺼져 있으면 1, 2단계는 건너뛰고 3단계(후보 뽑기)만 해요. 후보 뽑기도 이웃 목록을 못 읽으면 relationKnown false 가 나오니 보고에 적어요.

## 1. 서이추 자동 신청 (2026-11-29 사장님 결정: 기준에 맞으면 자동)
- 먼저 3단계 방법으로 오늘 후보를 뽑아요. 걸러낸 뒤 남은 곳은 바로 신청해요. 관리화면에서 사장님이 '신청 대기'로 올린 곳도 같이 보내요.
- 하나씩 uplika follow(blog, mutual true, message 는 sites/woodenjoy/site.json neighbors.message 고정 문구 그대로) 를 보내요.
- 결과를 candidates 항목에 적어요: status 를 '신청함'(pending), '이미 이웃'(already), '거절됨'(naver_follow_blocked) 중 하나로, at 과 result 도. history 에 {blog, name, at, result} 를 붙여요.
- naver_engagement_limited, naver_not_logged_in, naver_wrong_login, bridge_offline, extension_outdated, group_full 이 나오면 거기서 멈추고 남은 것은 '신청 대기'로 둬요. 보고에 이유를 적어요.
- 하루 신청은 neighbors.daily_max(10) 를 넘지 않아요. 거절된 블로그에는 다시 보내지 않아요.

## 2. 예전 글에 구매 가이드 링크 (status/backlinks.json 의 status 가 '승인' 인 것만)
- 먼저 python3 tools/buy_backlinks.py 를 실행해 목록을 갱신해요.
- '승인' 항목을 하루 최대 3개, 하나씩:
  1. uplika update_post(id = from_post_id, content 없이 get_post 먼저) 로 지금 본문 원본(source)과 sourceVersion 을 얻어요. 원본이 안 나오면 update_post 에 content 를 보내지 말고 get_post 결과를 보고 판단해요. 원본 없이 본문을 보내면 사진이 날아가니 절대 하지 않아요.
  2. 원본에 그 항목의 line 이 이미 있으면 '완료'로만 표시해요.
  3. 없으면 원본 맨 끝(마지막 @keep 줄과 태그 앞이 아니라 본문 마지막 문단 뒤)에 빈 줄 하나와 line 을 붙여, 나머지 @keep 줄과 글자는 하나도 바꾸지 않고 update_post(content, sourceVersion, wait true) 로 보내요. openType 은 넣지 않아요.
  4. 성공하면 status '완료', done_at 기록. 실패하면 '실패'와 이유.
- 첫 '완료'가 생기기 전에는 '확인 대기' 항목은 건드리지 않아요 (사장님 확인용).

## 3. 후보 뽑기 (1단계에서 씀)
- sites/woodenjoy/site.json neighbors.queries 를 하나씩 find_naver_neighbor_candidates(query, days 14, mutual true) 로 찾아요 (하루 600회 한도 중 10회 정도).
- 집수리, 인테리어, 목공뿐 아니라 육아, 살림 블로그도 받아요. 이웃 수가 많은 대형 블로그도 받아요.
- 빼는 것 (하나라도 걸리면 뺌):
  - 업체, 시공 광고, 인테리어 회사, 철물점, 쇼핑몰, 체험단이나 협찬 위주로 보이는 블로그 (블로그 이름, 글 제목에 시공 문의, 견적, 상담, 업체, 체험단, 협찬, 제공받아 같은 말)
  - status/neighbors.json 의 history 나 candidates 에 이미 있는 블로그
- 직접 해 본 생활 글이 많은 개인 블로그를 앞에, 하루 10곳.
- candidates 에 {blog, name, url, lastPostDate, posts:[{title,url}] 최대 3, why(고른 이유 한 줄), message(고정 문구), status, added} 로 넣고 updated 를 오늘 시각으로.

## 4. 저장과 보고
- git add status/neighbors.json status/backlinks.json 후 커밋(메시지 '네이버 키우기 YYYY-MM-DD', 끝에 Co-Authored-By 줄), main 에 push. 막히면 git pull --rebase 후 다시.
- 엔진 코드나 다른 파일은 고치지 않아요.
- SendUserMessage 로 보고: 신청 보낸 곳 수와 결과(블로그 이름), 구매 가이드 링크 넣은 글. 확인 대기 링크가 있으면 그것도 한 줄. 할 일이 없었으면 한 줄로 끝내요.

## 네이버 글을 손으로(uplika update_post) 고칠 때 꼭 지킬 모양 (12/5 사장님 지적)
- 쿠팡 대가성 문구는 맨 위 한 번, 반드시 이 모양: `**이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.** {.size=19 .color=#e7000b}`
- 쿠팡 링크 문단 바로 아래에 상품 카드 한 줄: `@card(쿠팡링크)` (목록·표 안 링크는 제외)
- 프로그램 발행(engine/publish.py publish_naver)은 이 모양을 자동으로 넣지만, 손으로 고칠 때는 안 들어가요. 12/4 소파·벽구멍 글에서 빠뜨림
- 고친 뒤 태그에 '220' 같은 엉뚱한 태그가 붙으면 options.naver_blog.tags 로 원래 태그를 다시 넣기
