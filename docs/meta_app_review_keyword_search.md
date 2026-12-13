# 메타 앱 검수: threads_keyword_search (스레드 키워드 검색) — 2026-12-12 준비

## 왜
- 팔로워를 늘리는 가장 강한 방법은 우리 주제(집수리, 원목가구, 생활 정보)의 인기 글에 도움 되는 댓글을 다는 것
- 지금 우리 앱은 이 권한이 없어 검색이 '권한 없음(code 10)'으로 막힘 (12/12 세 계정 모두 확인)
- 승인 전에는 검색해도 우리 글만 나오고, 승인 후에 다른 사람 공개 글이 검색됨

## 사장님이 하실 순서 (메타 개발자 화면, developers.facebook.com → 내 앱 → 스레드 앱)
1. 사용 사례(Use cases) → Access the Threads API → 맞춤 설정(Customize) → 권한 목록에서 threads_keyword_search 추가
2. 세 계정 토큰 다시 받기 (권한이 새로 들어가야 해요). 받은 토큰은 GitHub Secrets 의 THREADS_TOKEN, THREADS_TOKEN_INFOBAY, THREADS_TOKEN_SISIBIBI 에 넣기 (채팅에 붙여 넣지 않기)
3. Claude 에게 '토큰 바꿨어' → Claude 가 검색 API 를 한 번 성공시켜요 (검수 신청 버튼은 성공한 호출이 기록돼야 켜져요, 30일 안)
4. 앱 검수(App Review) → 권한 및 기능 → threads_keyword_search 의 '고급 액세스 요청' → 아래 설명과 화면 녹화 제출
5. 개인정보 처리방침 주소: https://sisibibinote.kr/privacy/ (앱 기본 설정에 없으면 넣기)
6. 결과 메일은 개발자 계정 이메일로 와요. 보통 몇 주

## 사용 목적 설명 (영어로 제출)
Our app is used only by the owner of three Threads accounts (@woodenjoy00, @infobay_kr, @sisibibi.note) to manage his own content.
We use threads_keyword_search to find recent public posts about home repair, wooden furniture and everyday-life topics that people are asking about.
The app shows the owner a short list of these posts in a private dashboard, together with a draft reply he can edit.
Nothing is posted automatically: the owner reads each post and clicks "post reply" himself for the ones he wants to answer.
We do not store search results beyond 7 days, do not build profiles of users, and do not use the data for advertising.

## Threads Trending Topics 설명 (12/13 사장님이 추가한 항목, 영어로 제출)
The owner writes daily posts on his three Threads accounts about home repair, wooden furniture and current everyday issues.
We use Trending Topics only to show the owner, in his private dashboard, which topics people on Threads are talking about today, so he can decide what to write next.
The app never posts on its own based on a trend; the owner writes or approves every post himself.
We keep only the topic names for up to 7 days and do not collect any user data from them.
(녹화: 관리화면에서 오늘의 인기 주제 목록을 보고, 그중 하나로 사장님이 글을 쓰는 장면. 이 화면은 승인 전엔 비어 있어서, 검수에서 빼고 키워드 검색만 내는 게 더 안전해요)

## 화면 녹화 순서 (1~2분)
1. 스레드 로그인과 권한 동의 화면 (threads_basic, threads_keyword_search 가 보이게)
2. 관리화면 '스레드 댓글 후보' 카드: 검색어(예: 원목 식탁), 찾은 공개 글 목록, 댓글 초안
3. 사장님이 초안을 고치고 '이 댓글 달기'를 누르는 장면 → 스레드 앱에서 그 글에 댓글이 달린 것
4. '건너뛰기'를 누르면 아무것도 안 달리는 장면

## 12/13 만들어 둔 것
- engine/threads_engage.py 와 관리화면 키우기의 '스레드 댓글 후보' 카드 (우드엔조이만 켬, 하루 6개, 7일 지난 후보 삭제)
- 지금은 권한이 없어 카드에 '검색이 안 됐어요 (code 10)' 가 보여요. 승인 + 새 토큰 뒤 다음 날 10시부터 후보가 채워져요
- 녹화는 후보가 채워진 뒤에 해야 해서, 실제 순서는 검수 신청 전에 개발 모드(앱 역할의 테스터 계정)로 권한이 열리는지 먼저 확인

## 승인 뒤 만들 것 (Claude, 처음 계획)
- engine/threads_engage.py: 하루 1번 계정별 검색어 5개로 인기 글(TOP) 검색 → 우리 주제와 맞고 최근 3일 안 글 10개 → 도움 되는 댓글 초안(반말, 광고·링크 없음)
- 관리화면 카드에서 고치고 '달기' 누른 것만 API 로 댓글 (자동으로 달지 않음, 하루 계정당 10개까지)
- 화면 녹화용으로 관리화면 카드는 검수 신청 전에 먼저 만들어 둠
