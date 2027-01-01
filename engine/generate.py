"""글 한 편 만들기: 제목(검색 기반) → 블로그 글 → 사진·카드 → 인스타·스레드 → 점검 → AI 티 다듬기.

사용:
  python3 engine/generate.py <사이트id> [--topic "주제나 제목"] [--notes "고칠 점"] [--out 폴더]
  python3 engine/generate.py <사이트id> --ideas        # 글감 10개 추천 → sites/<id>/ideas.json
결과: content/<사이트id>/<날짜>-<슬러그>/ 에 post.json, article.md, article.html, hero.jpg, photo*.jpg, cards/*.jpg

사이트 설정에서 고르는 것
- 기본 채널 blog.platform: naver | wordpress | none(커먼센스처럼 앱·사이트로 보내는 SNS 전용)
- SNS: instagram.enabled / threads.enabled (기본 채널에 더해 선택)
- 수익화 monetization: stage(pre_adsense|adsense|adpost), coupang, internal_links, humanize
- 이미지 images: hero(대표 사진), blog_inline(cards|photos|mixed|none), photo_style, instagram(cards|photo_cards)
"""
import argparse
import difflib
import json
import os
import re
import subprocess
import sys
import tempfile
import random
import time
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import skills  # noqa: E402
from common import CONTENT, ROOT, SITES, load_json, load_site, log, now_kst, post_dirs, save_json, slugify  # noqa: E402
import checks  # noqa: E402
import imagegen  # noqa: E402
import llm  # noqa: E402
import mdhtml  # noqa: E402
import quality  # noqa: E402

SYSTEM = """당신은 한국어 블로그·SNS 콘텐츠로 수익을 내는 편집장입니다. 목표는 검색 유입·클릭·체류시간, 그리고 '거짓말 안 하는 곳'이라는 신뢰입니다.

반드시 지킬 것
1. 사실만 씁니다. 숫자·규격·제도·가격·통계는 웹 검색으로 확인한 것만 쓰고, 확인한 출처를 sources 에 남깁니다. 확인 못 한 내용은 빼세요. 통계 숫자(%·명·건·억/조 원·징역 N년 등)는 sources 에 넣은 출처 페이지에 그대로 적힌 숫자만 쓰세요. 프로그램이 출처 페이지를 열어 숫자를 대조하고, 없으면 점검 실패예요.
2. 후킹은 강하게, 내용은 사실로. 첫 줄·카드 표지·제목은 손해 회피("모르고 하면 손해"), 흔한 실수 지적, 반전, 본문 근거가 있는 구체적 숫자로 강하게 씁니다. 근거 없는 '100%·무조건·누구나·최고'는 쓰지 않습니다. 제목이 약속한 답은 본문에 반드시 있어야 합니다.
3. 사람들이 실제로 쓰는 말을 씁니다(쇼핑몰 상품명·포털 검색어에서 쓰는 소비자 용어). 업계 용어는 괄호로 한 번만.
4. 경험담·후기·사연을 지어내지 않습니다. 운영자의 경험은 [운영자 경험] 에 있는 것만 씁니다.
5. AI 티를 내지 않습니다: "~를 통해·~에 있어서·~에 의해" 같은 번역투, "결론적으로·시사하는 바가 크다·다음과 같다·~할 때입니다" 같은 관용구, 같은 대구의 반복, 연결어미 뒤 쉼표("~고,"), 같은 끝맺음 4번 이상 연속을 피하세요. 문장 길이를 섞으세요.
6. 의학·법률·금융 정보는 단정하지 말고 전문가 상담이 필요한 경계를 분명히 씁니다. 정치 글은 한쪽을 편들지 않고 사실과 각 입장의 근거를 나란히 씁니다.
7. 광고 클릭을 유도하는 문구("광고 눌러 주세요" 등)는 절대 쓰지 않습니다. 제휴 링크는 독자에게 실제로 필요한 자리에만, 대가성 문구와 함께.
8. 출력은 설명 없이 JSON 한 덩어리입니다."""

STAGE_GUIDE = {
    "pre_adsense": "[수익화 단계: 애드센스 승인 전]\n- 승인 기준(독창성·충분한 정보·신뢰)이 최우선. 다른 글을 짜깁기한 듯한 일반론 금지, 이 글만의 판단 기준·비교표·체크리스트를 넣으세요.\n"
                   "- 작성 기준과 확인 날짜를 본문 끝에 한 줄로(예: '2026년 11월 기준, 공식 자료 확인'). 제휴 링크는 넣지 마세요.\n- 소제목마다 충분한 문단(얇은 단락 나열 금지).",
    "adsense": "[수익화 단계: 애드센스 운영 중]\n- 검색 클릭률(CTR)이 높은 제목, 첫 화면에서 답을 주되 더 읽을 이유(비교표·FAQ·체크리스트)를 남겨 체류시간을 늘리세요.\n"
               "- 소제목 5~7개, 각 소제목 아래 2~4문단(광고가 자연스럽게 들어갈 자리). 관련 글 내부 링크 2~3개.",
    "adpost": "[수익화 단계: 네이버 애드포스트]\n- 첫 3줄 훅, 결론 먼저, 질문형 소제목, 표와 이미지가 많은 글(모바일에서 끝까지 스크롤하게). 체류시간과 공감·저장을 노리세요.",
}

THREADS_GUIDE = """스레드 규칙 (사장님 지시):
- 말투: 친구한테 말하듯 친근한 반말. 본문·댓글·대댓글 모든 문장을 반말로 끝내요(~야, ~지?, ~거든, ~더라, ~해, ~임).
  '~요', '~습니다', '~세요' 로 끝나는 문장 금지. 예) "축의금 5만원 내면 욕먹을까?" "이거 나만 몰랐어?" "생각보다 많더라"
- 짧게. 후킹이 가장 중요.
- posts[0] 본문: 2~5줄, 200자 이내. 첫 줄에서 바로 멈추게(반전·도발 질문·"이거 나만 그래?"). 재미있는 에피소드나 상황 한 장면으로 시작해요.
  에피소드는 사실만: 기사·커뮤니티에서 실제 화제가 된 사연, 또는 "~하면 어떡할래?" 같은 가정 상황. 내가 겪은 척 지어낸 경험담 금지(운영자 경험 목록에 있는 것만 가능).
  본문에는 링크·해시태그·숫자 나열·정보 정리 금지. 이미지 없이 글만 올라가요.
  첫 줄은 15자 안팎 한 줄. 아래 패턴 중 이 글에 가장 센 것으로, 반드시 구체적 사실·숫자·물건·장면으로 채워요:
  반전(다들 믿는 상식 뒤집기) / 실수 장면(흔히 하는 실수) / 숫자(돈·시간·개수) / 장면(바로 그려지는 상황) / 진짜 궁금한 질문 / 둘 중 뭐가 나은지 비교.
  먼저 첫 줄 후보 3개를 서로 다른 패턴으로 만들어 hooks 에 넣고, 그중 가장 센 것을 본문 첫 줄로 써요.
  에피소드 2~4줄에는 숫자나 구체적인 물건 하나를 꼭 넣어요. 마지막 줄은 이번 형식에 맞게 댓글을 열어 보고 싶게 끝내요('댓글에 적어둘게' 같은 고정 문장 금지, 최근 글 끝 줄과 다른 말).
  줄바꿈은 숨 쉴 자리에서만. 한 문장 한 줄씩 끝까지 늘어놓지 말아요.
- posts[1] 댓글(본문에 다는 첫 댓글): 반말, 바로 써먹을 핵심 정보 2~4줄. 순서가 있으면 번호. 수치·규격·방법은 확인된 사실만.
- posts[2] 대댓글: 반말 1~2줄 + {LINK} (더 자세한 건 여기).
- topic_tag: 주제 태그 1개(# 없이, 20자 이내, 마침표·& 금지). 사람들이 실제로 찾는 넓은 주제(예: 셀프인테리어, 목공, 생활꿀팁). 매번 새로 지어낸 긴 태그 금지.
- 반응 낚시 금지: "동의하면 댓글", "공감하면 좋아요", "동의?", "다들 어때?" 같은 말(메타가 걸러내요). 끝은 사람들이 진짜 한마디 하고 싶어지는 구체적 질문이나 핵심 한 줄로.
- 답글 받기 (12/12, 스레드는 답글 가중치가 제일 커요): 본문 끝 줄은 읽은 사람이 자기 이야기로 한 줄 답할 수 있게.
  좋은 끝: 둘 중 하나 고르기("실리콘 다시 쏴 vs 업체 불러?"), 자기 집 상황 묻기("너네 집 창틀은 몇 년 됐어?"), 내 선택 밝히고 반대 의견 묻기.
  나쁜 끝: 예/아니오로 끝나는 질문, 막연한 "어떻게 생각해?", 정답이 댓글에 있는 퀴즈.
- 사람 냄새 (12/12 사장님): 정보 정리문 말고 폰으로 툭 쓴 글처럼. 문장 길이 들쭉날쭉, 시간·장소·물건 중 하나는 구체적으로,
  헷갈렸던 것·귀찮았던 마음 같은 솔직한 한 마디. 운영자 경험 목록에 맞는 이야기가 있으면 그걸로 1인칭 장면을 열어요(목록 밖 디테일은 붙이지 않음).
- AI 티 금지: "X가 아니라 Y야" 식 대구 뒤집기, "~도 없고 ~도 없고" 부정 나열, "결과는? ~" "핵심은: ~" 같은 혼자 묻고 답하기,
  "이제 걱정 끝!" "꿀팁 대방출" 같은 상투어, 결산하는 마무리 문장, 대시(—, –), 줄마다 이모지, 근거 없는 감정 연출("솔직히 말할게, 진짜 무서웠어").
  이모지는 쓰더라도 1~2개, 가족·피부색 조합 이모지 금지.
"""

# 2026-11-17 성과 분석: 우드엔조이 스레드 10개 중 조회 230을 찍은 1개만 첫 줄이 '겪어 본 짜증 장면'(서랍레일 새로 달았는데 끝까지 안 닫혀?),
# 나머지 정보형 첫 줄은 15~52. 다른 사람 답글은 거의 0. → 본문은 정보가 아니라 '한마디 하고 싶어지는 장면·입장'으로.
THREADS_REACT = """[스레드 반응 받는 법 — 성과 분석 결과, 위 규칙보다 우선]
- 본문은 정보를 주는 글이 아니라 사람이 멈추고 한마디 하고 싶어지는 글이에요. 정보·방법·정답은 전부 댓글로.
- 첫 줄은 둘 중 하나:
  1) 겪어 본 사람이 '어 나 이거' 하는 짜증·민망·억울 장면 한 줄 (예: 새로 산 서랍레일 달았는데 끝까지 안 닫혀?)
  2) 오늘 기사·커뮤니티에서 실제로 터진 일의 가장 센 한 줄 (누가, 무엇을, 얼마)
  설명형 첫 줄(○○ 고르는 법, ○○ 알아두면 좋아) 금지.
- 둘째~셋째 줄: 사람들이 갈리는 지점이나 흔한 착각을 찔러요. 한쪽 편을 가볍게 들어도 돼요(정치 계정은 양쪽 가장 센 말만).
- 마지막 줄: 답하기 쉬운 질문 하나. 둘 중 하나 고르기, 숫자 하나, 겪은 일 한 줄로 답할 수 있게. 넓은 질문(어떻게 생각해?) 금지.
- 가정 상황(~하면 어떡할래?)보다 실제로 있었던 일에 붙이는 게 반응이 커요. 최근 기사·화제가 있으면 그걸로 시작.
- 반응 낚시 문구(댓글 달아줘, 공감하면 좋아요) 금지는 그대로."""

# 스레드 첫 줄 세기 (2026-11-28 사장님 지시: 첫 줄이 점점 약해짐 → 더 자극적으로. 시시비비·커먼센스는 갈등 구도까지, 아니면 감정을 건드리게)
HOOK_COMMON = """[스레드 첫 줄 세기 — 사장님 지시, 위 규칙보다 우선]
- 최근 첫 줄이 '○○했대', '○○래' 같은 기사 전달로 약해졌어요. 소식을 옮기지 말고 읽는 사람 감정을 바로 건드려요: 억울함, 분노, 배신감, 손해 본 느낌, 부러움, 민망함, '말도 안 돼'.
- 약한 예 → 센 예 (사실은 그대로, 각도만 바꿈):
  '국민연금 202조가 석 달 만에 증발했대' → '내 노후 돈 202조, 석 달 만에 날아갔어'
  '금요일 밤 10시에 회장이 불렀대' → '금요일 밤 10시 호출, 너 같으면 가?'
  '건전지 갈았는데 또 삐리리?' → '새 건전지 넣었는데 또 삐삐, 돈 버린 거야'
- 첫 줄 후보 3개(hooks)를 만든 뒤 '타임라인에서 손가락이 멈추는가'로 스스로 1~10점을 매기고, 8점 미만이면 더 세게 다시 써요. 가장 센 것을 첫 줄로.
- 둘째 줄은 첫 줄의 감정에 기름을 붓는 사실 하나(숫자, 누가 득 보고 누가 손해 보는지).
- 지켜야 할 선(이건 세기와 상관없이 그대로): 사실만(숫자·인용은 기사 그대로), 지어낸 경험 금지, 특정 개인 조롱·욕설 금지, 성별·지역·출신·장애 비하 금지, 확인 안 된 의혹 단정 금지, 건강은 공포 조장 금지.
- 고객이 아는 말로: 사람들이 실제로 검색하고 말하는 단어를 써요. 업계 말은 쉬운 말 뒤 괄호로 한 번만. 요즘 이 주제로 사람들이 궁금해하는 것·불만을 건드리면 더 세져요."""
HOOK_CONFLICT = """[갈등 구도 허용 — 시시비비·커먼센스]
- 사람들이 실제로 갈리는 두 편을 첫 줄에 정면으로 세워도 돼요: 세입자 vs 집주인, 신입 vs 부장, 며느리 vs 시어머니, 하객 vs 혼주, 청년 vs 은퇴 세대, 세금 내는 쪽 vs 받는 쪽, 회사 vs 직원.
  구도 예시(문장을 그대로 쓰지 말고, 숫자·사실은 그날 기사로 채워요): '축의금 5만원 낸 친구, 손절해도 돼?' / '더 내는 건 우리, 더 받는 건 누구?' / '안 판 집에 세금 고지서, 이게 맞아?'
- 읽는 사람이 어느 한쪽에 서서 댓글로 싸우고 싶어지게 끝내요. 마지막 줄은 둘 중 하나 고르게.
- 정치(시시비비): 정당·정치인 이름으로 편을 가르지 말고, 정책 때문에 득 보는 사람과 손해 보는 사람으로 가르세요. 여야 어느 한쪽 응원·비방 금지, 양쪽 지지자가 다 찔리게."""


def threads_hook_block(site):
    """사이트별 스레드 첫 줄 세기: site.json threads.hook_level = conflict(갈등 구도까지) / strong(기본)"""
    lvl = (site.get("threads") or {}).get("hook_level", "strong")
    return HOOK_COMMON + ("\n" + HOOK_CONFLICT if lvl == "conflict" else "") + learned_block(site, "threads_rules")


def learned_block(site, key):
    """12/12 매주 성적표(tools/weekly_learn.py)에서 나온 이 사이트의 이긴 패턴 → 다음 글 규칙"""
    w = ((load_json(ROOT / "status/winning_patterns.json", {}) or {}).get("sites") or {}).get(site.get("id")) or {}
    rules = w.get(key) or []
    if quality.on(site):
        rules = quality.drop_shari(rules)
        w = {**w, "wins": quality.drop_shari(w.get("wins")), "loses": quality.drop_shari(w.get("loses"))}
    if not rules or (key == "title_rules" and (w.get("gsc_n") or 0) < 4) or (key == "threads_rules" and (w.get("threads_n") or 0) < 4):
        return ""  # 표본이 없으면 규칙도 안 넣어요
    ex = ("\n이긴 예: " + " / ".join(w.get("wins", [])[:3]) + "\n진 예: " + " / ".join(w.get("loses", [])[:3])) if key == "threads_rules" else ""
    return f"\n[지난주 우리 성적에서 배운 것 ({w.get('updated', '')[:10]}, {w.get('sample', '')})]\n" + "\n".join("- " + r for r in rules[:5]) + ex


CARD_GUIDE = """카드(인스타 캐러셀, 1080x1350) 규칙:
- slides 6~8장. 1장째는 표지(가장 강한 후킹, "big": true), 마지막 장은 저장·유입 안내.
- 장마다 새 정보 하나. 같은 문장 반복 금지.
- 한 장에 들어가는 양이 정해져 있어요: 제목 3줄이면 sub 1줄 + 항목 2개까지, 제목 2줄이면 sub 2줄 + 항목 3개까지. 넘치면 계정명 자리를 침범해 점검에서 떨어져요.
  가장 많이 걸리는 실수(지금까지 30번 넘게): 본문이 계정명 자리까지 내려오는 것. 장마다 제목 줄 수 + sub 줄 수 + 항목 수 합계를 6 이하로, 항목의 d·s 는 정해진 글자 수 안에서 한 줄로, tip 은 꼭 필요할 때만.
  badge 는 8자 이내 한 단어(예: 실수 1)로만, 표지와 마지막 장에는 badge 를 쓰지 않아요(계정명 자리와 겹쳐요).
- title: 2~3줄(\\n), 한 줄 10자 이내, 강조할 말은 *별표*로. sub: 1~2줄, 한 줄 18자 이내. badge(선택): 16자 이내.
- body 종류(다른 종류를 섞어 쓰세요):
  {"kind":"steps","items":[{"d":"한 줄 14자 이내","s":"보충 20자 이내(선택)"}] 2~4개,"tip":"선택, 40자 이내"}
  {"kind":"chips","label":"예시 설명","example":["표기1","표기2","표기3"],"legend":[["표기1","뜻 16자 이내"],...]}  (3~4개)
  {"kind":"grid","items":[{"label":"8자 이내","value":"그 칸의 기준이나 할 일 20자 이내(이름만 있는 빈 칸은 점검에서 떨어져요)"}] 4개}
  {"kind":"image","src":"hero.jpg","height":560}  ← 대표 사진을 카드 안에 넣을 때(표지에만)
- 같은 body 종류는 최대 2번, 연달아 쓰지 마세요(비슷한 장은 점검에서 떨어져요). image 를 쓰는 표지는 title 2줄.
- 숫자·단계·비교처럼 정확해야 하는 정보는 카드 글자로 씁니다.
- 숫자만 덩그러니 두지 마세요. 무엇의 수치인지 같은 칸에 적어요(✕ "2023년 2.95%" → ○ "100만원 이상 송금 2.95%→3.17%").
- 표지·마지막 장 제목은 읽다 멈추게: 반전(평균은 A인데 1위는 B), 손해·오해 지적(이거 모르면 ○○), 질문형 도발. 단, 사실 그대로.
- 구성(instagram-kr 스킬): 아래 'SNS 글 다양성'에서 정해 준 이번 구성을 우선으로 따르고 instagram.framework 에 적어요. 참고용 구성 설명:
  모음형(목록: 표지에 정확한 개수와 얻는 것, 한 장에 하나) / 실수 바로잡기형(표지 반전 → 왜 틀렸는지 → 방법마다 이름 붙여 ✕/○ 한 장씩 → 한 줄 정리) /
  순서형(표지에 완성 결과 → 문제 → 전체 단계 수·시간 먼저 → 단계마다 한 장 → 결과) / 비교형(표지 질문 → 기준마다 한 장 → '이런 집은 A, 이런 집은 B' 결론) /
  논쟁형(사회 통념: 표지 논쟁 질문 → 양쪽 입장 → 확인된 데이터 → 투표 안내, 한쪽 조롱 금지).
- 표지는 혼자서도 피드에서 멈추게, 표지만 보고 주제가 보이게. 답은 안에 있다는 열린 고리를 남겨 넘기게 해요.
  표지 후보 3개를 서로 다른 패턴(반전/실수/숫자/장면/질문/비교)으로 instagram.cover_hooks 에 넣고 가장 센 것을 표지 title 로 써요.
- 크기는 1080x1350(4:5, Meta 게시 API가 받는 가장 긴 세로). 프로필 그리드는 표지를 3:4로 좌우 조금 잘라 보여주니 표지 핵심 글자는 가운데에.
- 표지에 개수를 약속했으면 안쪽 장에서 정확히 그 개수만큼 채워요(부풀리려고 빈 장 넣기 금지).
- 마지막 장은 행동 하나만(이번 마무리 지시를 따라요). 여러 행동을 한꺼번에 요구하지 않아요. 행동 안내(저장, 보내기, 블로그 보기 중 하나)는 꼭 있어야 해요.
- 지난 점검에서 자주 떨어진 것 (2026-11-30 정리, 쓰기 전에 장마다 확인):
  1) 개수 약속: 표지·제목이 'N가지/N개/예문 N개'라고 했으면 실제 장 수·칸 수가 정확히 N. 제목 '두 글자'인데 항목은 '두세 글자' 같은 어긋남도 안 돼요.
  2) 제목과 항목의 범위: 제목이 '달 때'면 항목도 다는 단계만, '방향'이면 방향만. 다른 단계·다른 주제 항목을 섞지 않아요.
  3) 한 장 안 반복: chips 의 example 칩과 아래 legend 줄에 같은 말을 두 번 쓰지 않아요. example 은 실제 표기(예: 상품명 일부), legend 는 그 표기의 뜻.
  4) 장끼리 반복: 같은 문구·같은 칸 묶음을 두 장에 쓰지 않아요.
  5) 글과 일치: 카드 숫자·조건은 블로그 글과 똑같이. 글이 '최대 5배까지 나올 수 있어요'면 카드도 '최대 5배'(단정 금지). '자세한 건 블로그에'라고 한 내용은 글에 실제로 있어야 하고, 단계 수·표/목록 여부도 글과 같게.
  6) 낯선 말은 같은 장에서 풀어요(예: 단자 = 봉투 안 속지). 풀 자리가 없으면 쉬운 말로 바꿔요.
  7) 띄어쓰기: 숫자와 단위 사이 등 맞춤법대로(밤 10시, 2만 원).
  8) 분류가 맞는 칸에만: '막는 재료' 칸에 습도 요령처럼 다른 분류를 넣지 않아요."""

def series_block(site):
    """인스타 연재 번호 (2026-11-29 팔로워 늘리기): '#12' 처럼 번호가 붙으면 다음 편을 보려고 팔로우해요.
    번호 = 이 사이트에서 인스타에 올라간 글 수 + 1. 설정: site.json instagram.series"""
    name = (site.get("instagram") or {}).get("series")
    if not name:
        return ""
    n = sum(1 for d in post_dirs(site["id"]) if ((load_json(d / "post.json", {}) or {}).get("published") or {}).get("instagram")) + 1
    return (f"[인스타 연재 — 팔로우하면 다음 편을 보게]\n이 카드는 '{name}' #{n} 이에요.\n"
            f"- 표지 sub 첫 줄을 정확히 '{name} #{n}' 으로 (표지 badge 는 여전히 쓰지 않아요).\n"
            f"- 마지막 장 sub 한 줄에 '팔로우하면 #{n + 1} 이어서 봐요' 같은 다음 편 안내를 넣어요(문장은 매번 다르게, 다음 편 주제는 지어내지 않기).\n"
            f"- 캡션 마지막 줄 바로 위에 '{name} #{n}' 한 줄.")


PHOTO_CARD_GUIDE = """[인스타 사진 카드 모드] 카드 중 2~4장은 사진 배경 카드로 만드세요: {"title":"…","sub":"…","photo":"photo1.jpg"} (body 없이, 흰 글자가 사진 위에 올라가요).
표지는 반드시 사진 배경 카드(photo1.jpg). 사진 파일 이름은 photo_prompts 의 번호와 맞추세요(photo1.jpg = id 1)."""


# ---------- 재료 ----------
def blog_kind(site):
    return (site.get("blog") or {}).get("platform", "none")


def img_cfg(site):
    i = site.get("images") or {}
    return {
        "hero": i.get("hero", {"provider": "openai"}),
        "blog_inline": i.get("blog_inline", "cards"),          # cards | photos | mixed | none
        "photo_style": i.get("photo_style", ""),
        "instagram": i.get("instagram", "cards"),              # cards | photo_cards
        "photos": int(i.get("photos", 3)),
    }


def needs_cards(site):
    """카드뉴스가 필요한지: 인스타를 켜거나 블로그 본문에 카드를 넣을 때만"""
    ic = img_cfg(site)
    return bool(site.get("instagram", {}).get("enabled")) or (blog_kind(site) != "none" and ic["blog_inline"] in ("cards", "mixed"))


INFO_IMAGE = ('"info_image": 대표 그림 하나 (사진 대신 글의 핵심을 보여 주는 표, 순서, 막대). 본문에 있는 사실과 숫자만. 셋 중 이 글에 맞는 것: '
              '{"kind": "table", "title": "그림 제목 2줄(\\n), 줄마다 12자 이내", "cols": ["", "A", "B"], "rows": [["기준", "값", "값"]] 2~4줄, 칸마다 9자 이내} / '
              '{"kind": "steps", "title": "…", "items": ["한 단계 16자 이내"] 3~4개} / '
              '{"kind": "bars", "title": "…", "unit": "단위", "items": [{"label": "8자 이내", "value": 숫자}] 2~5개}')


def schema(site):
    blog = blog_kind(site) != "none"
    ic = img_cfg(site)
    need_photos = (blog and ic["blog_inline"] in ("photos", "mixed")) or ic["instagram"] == "photo_cards"
    parts = ['"title": "제목 (제목 정하기 기준으로 고른 것)"', '"title_research": "상위 제목 공통점 / 우리가 다르게 갈 점 한 줄"', '"title_candidates": [{"title": "후보", "pattern": "결론 먼저|숫자·기준|실수·손해|짜증 장면|반전|대상·상황|비교", "score": 8}]',
             '"slug": "영문-소문자-하이픈"',
             '"keywords": {"main": "핵심 키워드", "sub": ["연관 키워드"...]}',
             '"brief": {"reader": "누가 어떤 상황에서", "question": "답할 질문 1개", "answer": "핵심 답 한 문장", "out_of_scope": "다루지 않을 것", "next_action": "읽고 할 행동"}',
             '"why_this_topic": "이 주제를 고른 근거 (검색량·시기·검색 결과)"',
             '"reader_research": {"questions": ["사람들이 실제로 묻는 질문 3개"], "reviews": ["실제 후기·불만 2개 (출처 이름)"], "issue": "요즘 이슈 1개 또는 없음"}']
    if blog:
        r = site.get("rules", {})
        inline = {"cards": "소제목 아래 적절한 곳에 [[card:번호]] 2~3개(카드 번호는 slides 순서)",
                  "photos": "소제목 아래 적절한 곳에 [[photo:번호]] 2~3개(photo_prompts 번호)",
                  "mixed": "[[card:번호]] 1~2개와 [[photo:번호]] 1~2개를 섞어서",
                  "none": "본문 이미지는 [[hero]] 하나만"}[ic["blog_inline"]]
        cats = ((site.get("blog") or {}).get("app") or {}).get("categories") or ((site.get("blog") or {}).get("static") or {}).get("categories") or (site.get("blog") or {}).get("categories")
        if cats:
            parts.append(f'"category": "글 분류 — 다음 중 하나만: {" / ".join(cats)}"')
        if quality.on(site):
            parts.append('"own_thing": "이 글의 무기 한 줄 (무엇을 몇 개 모아 어떻게 정리했고 본문 어디에 있는지)"')
            parts.append('"top_titles": ["이 검색어로 지금 위에 있는 글 제목 3~5개 그대로"]')
            parts.append('"serp_small": ["이 검색어로 나온 개인 블로그나 작은 사이트 글 주소 2개 이상"], "serp_gap": "그 글들이 빠뜨린 것 한 줄"')
            if ic["hero"].get("provider") == "info":
                parts.append(INFO_IMAGE)
        if blog_kind(site) == "static":
            if site.get("poll"):
                parts.append('"poll_statement": "독자 찬반 투표에 올릴 한 문장 주장 25~45자 (12/20 사장님: 더 세게). 이 글의 핵심 쟁점에서 사람들이 실제로 반반으로 확 갈리는 것을, 밋밋한 절차 문장 말고 단정적인 주장으로. 득 보는 쪽과 손해 보는 쪽이 보이게, \'…해야 한다\' \'…는 잘못이다\' \'…가 맞다\' 꼴. 양쪽 다 할 말이 있는 것만(정답이 정해진 사실 문장 금지), 특정인 비방·혐오 금지, 찬성/반대로 바로 답할 수 있게"')
            if r.get("detail_guide"):
                parts.append('"term_def": "이 글이 설명하는 중심 용어(제목의 OO 뜻, OO 절차)의 일반 정의 한 줄 60~100자. 이번 뉴스 얘기 없이 사전처럼, 해요체. 법·제도 기준이 확실한 것만. 중심 용어가 없으면 빈 문자열 (사이트 정치 용어 사전에 올라가요)"')
            if quality.on(site):
                parts += ['"meta_description": "검색 결과 설명 80~110자. 앞 40자 안에 결론. 제목 반복 금지"',
                          f'"article_md": "글 마크다운, {r.get("max_chars", 4000):,}자 이내(짧아도 돼요). 첫 줄부터 ## 소제목으로 시작하고, 첫 소제목은 제목이 던진 질문에 답해요. '
                          '한 줄 결론은 conclusion 칸에 따로 있으니 본문에서 같은 문장을 되풀이하지 않아요. 소제목 수와 순서는 내용에 맞게 정해요. '
                          '(편집자 견해가 주어졌을 때만) ## 편집자 생각. 몇 달 뒤에 와도 쓸모 있는 참고 자료(절차표, 과거 사례, 조문 풀이)가 있을 때만 맨 뒤에 ## 더 자세히(접혀 보여요). '
                          '[[hero]] 와 참고 자료 목록은 쓰지 않아요(프로그램이 넣어요)"']
            else:
              parts += ['"meta_description": "검색 결과 설명 80~110자. 앞 40자 안에 결론과 숫자(표결 수, 날짜, 금액, 기한 중 하나)를 넣어 검색 결과만 봐도 답의 절반이 보이고 나머지가 궁금하게. 제목 반복 금지, 정리했어요 같은 말로 끝내지 않기"',
                      '"article_md": "짧고 쉬운 글 마크다운. 구조: ## 소제목(질문형, 아주 짧게) 3~4개, 각 2~4문장(쉬운 말, 중학생도 알게, 문장 짧게) → '
                      '(편집자 견해가 주어졌을 때만) ## 편집자 생각 → ## 더 자세히. 더 자세히는 서술형 문단 없이 자료 나열식으로 ' + (r.get("detail_guide") or '1,000~1,600자: 표 1~2개(숫자 비교·쟁점 비교), ### 작은 제목 아래 짧은 항목 목록(핵심 사실, 쟁점별 양쪽 근거, 관련 법·제도, 일정, 용어 풀이 중 이슈에 맞는 것), 항목마다 한 줄. ') +
                      '## 더 자세히 위쪽(핵심) 합계 600~1000자 (1,200자를 넘으면 점검 실패 — 자주 넘쳐요. 쓰고 나서 세어 보고, 넘치면 숫자·표·배경은 더 자세히로 옮기세요). 첫 소제목 앞 도입 문단 없이 바로 시작. 대표 사진은 프로그램이 넣으니 [[hero]] 쓰지 말 것. 참고 자료 목록은 쓰지 말고 sources 에만"']
        elif quality.on(site):
            parts += ['"meta_description": "검색 결과 설명 80~150자. 앞부분에 결론. 제목 반복 금지"',
                      f'"article_md": "글 마크다운, {r.get("max_chars", 3000):,}자 이내(짧아도 돼요). 첫 줄부터 결론 문단으로 시작해 3~4줄 안에서 답하고, 소제목(##) 수와 순서는 내용에 맞게 정해요. '
                      '표, 목록, 질문 칸은 필요할 때만. 마지막은 ## 참고 자료(출처 링크 목록). '
                      f'이미지 자리: 첫 문단 뒤에 [[hero]]. 그림으로 봐야 쉬운 곳에만 {inline}. 분위기만 내는 그림은 넣지 않아요"']
        else:
            parts += ['"meta_description": "검색 결과 설명 80~150자"',
                  f'"article_md": "짧고 알아보기 쉬운 글 마크다운 {r.get("min_chars", 1500)}~{r.get("max_chars", 3000)}자. 서술형 긴 문단 금지, 문장은 짧게, 쉬운 말. 구조: '
                  '첫 줄 > 한 줄 결론(바쁜 사람은 여기까지만 읽어도 되게, 1~2문장) → [[hero]] → ## 질문형 소제목 3~5개, 각 2~4문장 또는 항목 나열 → '
                  '## 한눈에 정리 (표 또는 체크리스트로 자료 나열, 서술 금지) → ## 자주 묻는 질문 (Q 2~3개, 답은 1~2문장) → 마지막에 ## 참고 자료 (출처 링크 목록). '
                  f'추가 이미지 자리: {inline if not site.get("_user_photos") else "사장님이 올린 사진 [[photo:1]]~[[photo:" + str(site["_user_photos"]) + "]]를 내용에 맞는 소제목 아래에 모두 넣기(사진 번호 그대로)"}"']
    if site.get("_user_photos"):
        n = site["_user_photos"]
        need_photos = False
        parts.append(f'"photo_alts": [{{"id": 사진 번호(1~{n}), "alt": "사진에 실제로 보이는 것을 설명하는 한국어 대체 텍스트"}}] 사진 {n}장 모두')
        parts.append('"hero_photo": 대표 사진으로 쓸 사진 번호 (글 주제가 가장 잘 보이는 사진)')
    if need_photos:
        parts.append(f'"photo_prompts": [{{"id": 1, "prompt": "사진 묘사(영어). {ic["photo_style"] or "주제에 맞는 현실적인 장면"}", "alt": "한국어 대체 텍스트"}}] 최대 {ic["photos"]}개')
    if site.get("_user_photos"):
        if ic["hero"].get("thumb_text"):
            parts.append('"thumb_text": "대표사진 위에 크게 넣을 후킹 문구. 2줄(줄바꿈 \\n), 줄마다 4~11자. 사실만, 제목과 똑같이 쓰지 말 것"')
    elif ic["hero"].get("provider") == "info":
        pass
    elif ic["hero"].get("thumb_text"):
        parts += ['"hero_prompt": "대표 사진 묘사(영어). 홈피드 썸네일용: 이 글이 해결하는 문제 장면(고장·틈·실수 등 before 상태)을 한국 아파트 실내에서 '
                  '휴대폰으로 대충 찍은 듯한 현실적인 장면 하나. 물건 1~2개에 초점, 화면 가운데는 비교적 단순하게(글자가 올라감), 사진 속 글자 없음"',
                  '"thumb_text": "대표사진 위에 크게 넣을 후킹 문구. 2줄(줄바꿈 \\n), 줄마다 4~11자. 손해·실수·숫자로 궁금하게, 사실만, 제목과 똑같이 쓰지 말 것. 예: \"이렇게 붙이면\\n바람 그대로 들어와요\""']
    else:
        parts += ['"hero_prompt": "대표 사진 묘사(영어). 글 주제 장면, 사진 속 글자 없음"']
    if blog_kind(site) == "static":
        parts.append('"conclusion": "한 줄 결론: 바쁜 사람이 이것만 읽어도 되는 결론 1~2문장, 70자 안팎, 쉬운 말, 사실만"')
    if needs_cards(site):
        parts.append('"cards": {"slides": [...]}')
    if site.get("instagram", {}).get("enabled"):
        parts.append('"instagram": {"framework": "이번 카드 구성 지시 그대로", "ending": "이번 캡션 마무리 지시 그대로", "cover_hooks": ["표지 후보1", "후보2", "후보3"], '
                     '"caption": "짧고 간결하게. 첫 줄 40자 이내 후킹+핵심어(표지 문구 반복 말고 다른 각도, 최근 캡션 첫 줄과 다른 모양: 장면/질문/숫자/혼잣말 중) → 핵심 2~3줄(카드를 안 넘겨도 얻는 요점, 매번 같은 3줄 나열 말고 내용에 맞게) '
                     '→ 이번 마무리 지시대로 한 줄(최근 캡션 끝 문장과 다른 말) → 맨 끝 해시태그 3~5개(넓은 것 1 + 구체적인 것 2~4). 링크·반응 낚시·대시 금지, 이모지 3개 이하"}')
    if site.get("threads", {}).get("enabled"):
        parts.append('"threads": {"style": "이번 스레드 형식 이름 그대로", "hooks": ["첫 줄 후보1", "후보2", "후보3"], "posts": ["본문: 친근한 반말, 200자 이내 후킹·에피소드, 링크 없음' + (" (블로그 요약 금지)" if quality.on(site) else "") + '", "댓글: 반말, ' + ("덧붙이고 싶은 말 한두 줄" if quality.on(site) else "핵심 정보 2~4줄") + '", "대댓글: 반말 1~2줄 + {LINK}"], "topic_tag": "주제 태그 1개"}')
    m = site.get("monetization") or {}
    if (m.get("coupang") or {}).get("enabled") and m.get("stage") != "pre_adsense":
        parts.append('"coupang_wish": [{"name": "상품 이름(쇼핑몰에서 쓰는 이름, 비교표의 그 선택지)", "search": "쿠팡 검색어(종류·규격까지, 예: 도어클로저 유압식 대형)", '
                     '"why": "이 선택지가 맞는 사람 한 줄", '
                     '"after": "이 상품 링크를 넣을 문단의 문장 일부(그대로 복사, 15~30자). 비교 상품들은 같은 문장"}] '
                     '0~3개. 독자가 사야 하는 글일 때만, 사람들이 실제로 고민하는 선택지 2~3개(종류·크기·가격대가 다른 것). 등록된 쿠팡 링크에 있는 상품은 빼요')
    if site.get("topic_mix"):
        parts.append('"kind": "글 종류 — ' + " / ".join(list(site["topic_mix"]) + ["main"]) + ' 중 하나 (' + ", ".join(f"{k}={v.get('label', k)}" for k, v in site["topic_mix"].items()) + ', main=그 밖의 일반 글)"')
    import signature
    parts += signature.schema_parts(site)
    parts.append('"sources": [{"title": "출처 제목", "url": "https://..."}]')
    return "{\n  " + ",\n  ".join(parts) + "\n}"


def site_profile(site):
    keys = ["name", "topic", "audience", "tone", "url", "writing_guide"]
    prof = {k: site[k] for k in keys if site.get(k)}
    prof["base"] = {"naver": "네이버 블로그", "wordpress": "워드프레스 블로그", "appblog": "앱 안의 블로그(커먼센스 /blog, 애드센스 목표)",
                    "static": "독립 블로그(자체 도메인, 애드센스·구글 검색·구글 디스커버 목표)",
                    "none": "블로그 없음(SNS → 사이트/앱으로 유입)"}[blog_kind(site)]
    prof["sns"] = [p for p in ("instagram", "threads") if site.get(p, {}).get("enabled")]
    return json.dumps(prof, ensure_ascii=False, indent=1)


def pending_topics(site_id):
    """승인 대기 중인 글(studio/<사이트>/… 가지)의 주제 — 같은 주제를 또 만들지 않게"""
    import subprocess
    try:
        out = subprocess.run(["git", "ls-remote", "--heads", "origin", f"studio/{site_id}/*"], cwd=ROOT,
                             capture_output=True, text=True, timeout=60).stdout
    except Exception:  # noqa: BLE001
        return []
    return [line.split(f"studio/{site_id}/", 1)[1][11:].replace("-", " ") for line in out.splitlines() if f"studio/{site_id}/" in line]


def published_posts(site_id):
    out = []
    legacy_dir = load_site(site_id).get("legacy_posts_dir")
    if legacy_dir:  # 예전 방식으로 쓴 글도 '최근 글'·내부 링크 후보로
        for f in sorted((ROOT / legacy_dir).glob("*/post.json")):
            p = load_json(f, {})
            out.append({"title": p.get("title", ""), "url": (p.get("naver") or {}).get("url")})
    for d in post_dirs(site_id):
        p = load_json(d / "post.json", {})
        url = (p.get("published") or {}).get("blog_url")
        if url:  # 12/10: 예전 주소로 내부 링크가 걸려 구글이 옛 주소를 대표로 골랐어요
            url = url.replace("https://commonsense-one.vercel.app", "https://myinfobay.com")
        out.append({"title": p.get("title", ""), "url": url})
    return out


def related_block(site, md, title, n=3):
    """12/14 사장님: 블로그 방문이 적어 애드포스트가 거의 0 → 한 명이 글을 2~3편 보게 글 끝에 '같이 보면 좋은 글' 3개.
    제목 두 글자 조각이 많이 겹치는 우리 발행 글부터. 이미 본문에 링크된 글은 빼요. LLM 안 써요. site.json monetization.related_block 로 켜요."""
    if not ((site.get("monetization") or {}).get("related_block")) or not md or "## 같이 보면 좋은 글" in md:
        return md
    grams = lambda s: {s[i:i + 2] for i in range(len(s) - 1)} if s else set()
    me = grams(re.sub(r"\W", "", title))
    cands = []
    for x in published_posts(site["id"]):
        if not x.get("url") or x["url"] in md or x["title"] == title:
            continue
        cands.append((len(me & grams(re.sub(r"\W", "", x["title"]))), x))
    cands = [c for c in sorted(cands, key=lambda c: -c[0]) if c[0] >= 2][:n]
    if not cands:
        return md
    block = "## 같이 보면 좋은 글\n\n" + "\n".join(f"- [{x['title']}]({x['url']})" for _, x in cands) + "\n\n"
    for h in ("## 참고 자료", "## 출처"):
        if h in md:
            return md.replace(h, block + h, 1)
    return md.rstrip() + "\n\n" + block


def rank_feedback(site_id, days=7, last=12):
    """12/14: 발행 7일 넘은 글의 핵심 검색어 순위(status/ranks.json)를 보고 다음 검색어 크기를 조절해요.
    10위 안이 30% 미만이면 목표 검색 수를 낮춰요(최소 0.4배). (블록 글, 배수)"""
    d = (load_json(ROOT / "status/ranks.json", {}) or {}).get("posts") or {}
    rows = []
    for v in d.values():
        if v.get("site") != site_id:
            continue
        cs = [c for c in v.get("checks") or [] if (c.get("day") or 0) >= days]
        if quality.on(load_site(site_id)):  # 12/30: 순위 확인이 11/29 에 멈췄는데 계속 그 숫자로 검색어 크기를 정했어요 → 3주 안의 기록만
            cs = [c for c in cs if (c.get("at") or "")[:10] >= f"{now_kst() - timedelta(days=21):%Y-%m-%d}"]
        if not cs:
            continue
        r = [c.get("rank") for c in cs if c.get("rank")]
        rows.append((v.get("keyword", ""), min(r) if r else None))
    rows = rows[-last:]
    if len(rows) < 4:
        return "", 1.0
    top = sum(1 for _, r in rows if r and r <= 10)
    share = top / len(rows)
    factor = 1.0 if share >= 0.3 else max(0.4, 0.5 + share)
    lines = [f"- {k}: {(str(r) + '위') if r else '100위 밖'}" for k, r in rows]
    msg = (f"[지난 글 핵심 검색어 순위 (발행 {days}일 넘은 글, 블로그 검색)]\n" + "\n".join(lines) +
           f"\n10위 안 {top}/{len(rows)}편. " + ("이 블로그는 아직 이 크기 검색어에서 밀려요. 더 작고 구체적인 상황 검색어(3단어 이상, 규격·증상·장소가 들어간 말)를 고르세요."
                                                if factor < 1 else "이 크기 검색어에서 통하고 있어요. 비슷한 크기로 가요."))
    return msg, factor


def keyword_data(site):
    if site.get("keywords") is False or blog_kind(site) == "static":
        return ""  # 정치처럼 그날 뉴스로 고르는 사이트는 네이버 검색량 표를 쓰지 않아요
    own = SITES / site["id"] / "keywords.json"
    kw = load_json(own) or load_json(ROOT / "topics/keywords.json") or {}
    rows = []
    for k, v in (kw.get("keywords") or {}).items():
        if own.exists() or not site.get("seeds") or any(s.replace(" ", "") in k or k in s.replace(" ", "") for s in site.get("seeds", [])):
            rows.append(f"{k}: 월 {v.get('total')}회 ({v.get('checked')})")
    return "\n".join(rows[:60])


def expand_cp(site, md):
    """12/12 토큰 줄이기: 프롬프트엔 긴 쿠팡 주소 대신 cp:키 를 주고, 글에서 진짜 주소로 바꿔요"""
    if not md or "cp:" not in md:
        return md
    urls = {i.get("key"): i["url"] for i in coupang_items(site) if i.get("key")}
    return re.sub(r"\(cp:([^)\s]+)\)", lambda m: f"({urls[m.group(1)]})" if m.group(1) in urls else m.group(0), md)


def coupang_items(site):
    m = site.get("monetization") or {}
    c = m.get("coupang") or {}
    if not c.get("enabled") or m.get("stage") == "pre_adsense":
        return []
    data = load_json(ROOT / c.get("links_file", f"sites/{site['id']}/coupang.json"), {})
    return [i for i in data.get("items", []) if i.get("url")]


def experiences(site):
    f = ROOT / site.get("experience_file", f"sites/{site['id']}/experience.md")
    if not f.exists():
        return ""
    blocks = re.split(r"\n(?=## )", f.read_text(encoding="utf-8"))
    ok = [b.strip() for b in blocks if re.search(r"^- 확인: 사장님", b, re.M)]
    return "\n\n".join(ok)[:4000]


# 제목: 상위 글 확인 → 서로 다른 패턴 후보 5개 → 기준으로 고르기
# 근거: 구글 '제목 링크' 권장(설명적·간결·키워드 나열 금지·페이지마다 고유), Backlinko 400만 검색결과 CTR 분석(40~60자·긍정 프레이밍이 약간 높음, 질문형 차이 없음),
#       네이버 검색 작성 가이드(메인 키워드 앞, 날짜·회차 라벨 금지), 구글 디스커버 정책(과장·낚시 금지)
COUPANG_GUIDE = """[쿠팡 상품 넣는 법 — 광고 글처럼 보이지 않게, 하지만 살 사람은 바로 고를 수 있게]
- 독자가 무언가를 사야 하는 주제(교체, 보수, 설치)일 때만 넣어요. 사지 않아도 되는 글에는 넣지 않아요.
- 상품은 글 앞부분이나 도입에 넣지 않아요. 방법·기준을 다 설명한 뒤, 본문 중간이나 뒤쪽의 '어떤 걸 살까' 부분 한 곳에 모아요.
- 그 부분은 사람들이 실제로 고민하는 선택지 2~3개를 비교하는 짧은 표(선택지 / 이런 집·이런 경우 / 주의할 점 / 대략 가격대)로 쓰고, 표 바로 아래 문장을 coupang_wish 의 after 로 써요. 링크는 프로그램이 그 문장 아래에 넣어요.
- 좋은 비교: 유압식 vs 일반 도어클로저, 대형 vs 소형, 수성 vs 비초산 실리콘. 나쁜 비교: 같은 종류 브랜드 세 개 나열, '강력 추천·최저가·지금 바로 구매' 같은 판매 문구.
- 상품을 칭찬하지 말고 고르는 기준으로 말해요. 써 보지 않은 상품의 사용 후기처럼 쓰지 않아요.
"""

# 네이버 유입 → 쿠팡 수익 구조 (2026-11-29 사장님 지시: 네이버 블로그·쿠팡 파트너스에 집중)
# 문제: 최근 정규 글 12편 중 11편에 쿠팡 링크 → 블로그 전체가 광고 블로그로 보일 위험(업계 경험칙: 광고성 글 30~50% 이하).
# 구조: 정보형 글(문제 해결)은 유입·신뢰를 쌓고 '구매 가이드' 글로 내부 링크 → 구매 가이드 글이 쿠팡 수익을 내요.
BUY_GUIDE = """[이번 글은 '구매 가이드' — 이 블로그에서 쿠팡 수익을 내는 글]
- 메인 검색어는 사기 직전 사람의 말(○○ 추천, ○○ 비교, ○○ 고르는 법, ○○ 종류, 가성비 ○○)에서 골라요. 데이터랩 쇼핑 클릭이 오르는 것 우선.
- 제목: 메인 검색어 + 상황·기준 숫자. 예) '문풍지 추천, 틈 5mm 넘으면 모헤어 말고 이거' / '실리콘건 고르는 법, 1만원대면 충분한 집 vs 아닌 집'.
  '내돈내산', '직접 써 봤더니' 같은 경험 표현은 운영자 경험 목록에 있을 때만.
- 구성(이 순서): 첫 문단 결론(이런 집은 A, 이런 집은 B — 상품 링크 없이 종류로) → 고르는 기준 2~3가지(규격, 사용 상황, 흔한 실수) →
  '어떤 걸 살까' 비교표 + 쿠팡 상품 2~3개(이 글에서는 두 번째~세 번째 소제목 자리) → 설치·사용 순서 짧게 → 이런 경우는 사지 말고 업체(한계) → 자주 묻는 질문.
- 비교표 행마다 '이런 집에 맞음'을 구체적으로(틈 크기, 문 재질, 예산). 상품 칭찬 문구·최저가·지금 구매 같은 판매 문구 금지.
- 이 글 끝에 관련 정보형 글 1~2개를 내부 링크로(문제 해결은 여기 정리)."""
INFO_FUNNEL = """[정보형 글의 쿠팡 규칙 — 수익은 내되 광고 블로그로 보이지 않게] (2026-12-01 사장님: 네이버·쿠팡만 수익원이라 링크는 꼭)
- 이 글로 문제를 해결하려면 사야 하는 물건(부품, 테이프, 공구, 소모품)이 하나라도 있으면 쿠팡 상품을 반드시 넣어요. coupang_wish 를 비워 두지 않아요.
- 넣는 곳은 한 곳: 방법을 다 설명한 뒤 '이 글에 쓴 준비물' 또는 '사기 전에 볼 규격' 짧은 칸. 상품 1~2개, 상품마다 규격·이런 집에 맞음 한 줄 + 링크. 큰 비교표는 구매 가이드 글에서만.
- [우리 구매 가이드 글] 중 같은 품목 글이 있으면 그 칸 바로 아래에 '여러 제품 비교는 여기 정리해 뒀어요' 한 줄로 내부 링크도 같이.
- 정말 살 게 없는 주제(습관, 확인 요령만)일 때만 쿠팡 없이 끝내요."""


def buy_guides(site):
    """이 블로그에 올라간 구매 가이드 글 (정보형 글에서 내부 링크로 보내는 곳)"""
    out = []
    for d in post_dirs(site["id"]):
        p = load_json(d / "post.json", {}) or {}
        url = (p.get("published") or {}).get("blog_url")
        if p.get("kind") == "buy" and url:
            out.append(f"- {p.get('title', '')}: {url}")
    return out[-15:]


TITLE_GUIDE = """[제목 정하기 — 본문만큼 중요해요]
1. 먼저 메인 키워드로 웹 검색해서 지금 상위에 있는 글 제목 3~5개를 보고, 그 제목들이 빠뜨린 것(구체적 숫자, 기준, 대상, 상황, 결론)을 찾아요. title_research 에 '상위 제목들의 공통점 / 우리가 다르게 갈 점'을 한 줄로.
2. 서로 다른 패턴으로 후보 5개: 결론 먼저(답을 제목에), 숫자·기준(금액, 개수, mm, 기간), 실수·손해 피하기, 짜증 장면(독자가 겪는 그 순간), 반전(다들 믿는 것과 다른 사실), 대상·상황 특정, 비교(A vs B).
3. 고르는 기준(모두 만족하는 것 중 가장 누르고 싶은 것):
   - 메인 키워드가 제목 앞쪽 15자 안에, 원형 그대로
   - 이 글만의 구체적 정보 하나(숫자, 기준, 결론)가 제목에 있음
   - 본문이 실제로 답하는 것만 약속 (과장, 낚시, 분노·공포 자극, 「충격」「역대급」 같은 말 금지)
   - 길이: 네이버 블로그 30~40자, 웹사이트 글 25~45자(검색 결과에서 잘리지 않게). 날짜·회차 라벨과 사이트 이름은 넣지 않음
   - 밋밋한 제목 금지: 「~하는 방법」「~총정리」「~알아보기」「~의 모든 것」「~꿀팁」으로 끝나는 제목은 후보에서 빼요
   - 더 센 쪽으로: 독자가 겪는 짜증·손해 장면(「새로 단 서랍이 끝까지 안 닫히는 이유」), 다들 믿는 것의 반전, 돈·시간이 걸린 구체 숫자 중 이 글에 가장 맞는 것
     (2026-11-17 성과 분석: 겪어 본 짜증 장면으로 시작한 글만 반응이 10배)
   - 최근에 쓴 제목들과 첫 단어, 구조가 겹치지 않음
   - (2026-12-10 사장님: 제목이 밋밋해요) 뒷부분을 '설명'이 아니라 '걸림'으로:
     · 「~하세요」「~보세요」「~부터」 같은 지시형으로 끝내지 않아요. 지시는 본문에서 해요
     · 독자가 이미 하고 있는 행동이 손해인 장면, 또는 다들 믿는 것과 반대되는 사실을 앞세워요
       (예: 「하수구 악취 제거, 세정제 부을수록 오래가는 이유」, 「불면증 증상, 누워서 버티는 게 잠을 더 쫓아요」)
     · 답은 반만: 원인 종류나 숫자는 보여 주되 해결법 전부를 제목에 다 쓰지 않아요 (누를 이유를 남겨요)
     · 돈·시간·횟수 숫자가 있으면 손해 쪽으로 (「또 들떠요」보다 「5만원 줄눈이 한 달 만에 들뜨는 이유」, 숫자는 본문에 있는 것만)
   - 그래도 지켜요: 본문에 없는 약속·과장 금지, 건강 글(forsmartlife)은 공포 조장·단정(「○○ 하면 큰일」) 금지, 정치 글은 사실 대립 구도까지만
4. 후보마다 '검색 결과에서 이걸 누를 확률' 1~10점을 매겨 title_candidates 의 score 에 적고, 가장 높은 것을 title 에. 8점 넘는 게 없으면 후보를 다시 써요.
   애드센스 승인 전 사이트도 같아요: 세게 쓰되 본문이 그대로 답하는 내용만(과장·공포 조장 금지)."""


# 12/20 사장님: 제목 세기 사이트별 (site.json title_edge) / 본문은 그대로
TITLE_EDGE = {
    "strong": """[제목 세기: 더 세게 — 네이버 홈피드는 제목에서 클릭이 갈려요 (2026-12-20 사장님)]
- 메인 키워드 바로 뒤에 짜증·손해·반전 장면을 붙이고, 본문에 있는 숫자(돈, mm, 횟수, 기간)를 꼭 하나 넣어요.
- 말하듯 툭 던지는 말투 허용(「이거 모르면 또 뜯어요」「다들 반대로 해요」). 후보 score 9점 이상만 고르고, 없으면 다시 써요.
- 그래도 본문에 없는 약속, 「충격」「경악」「역대급」 같은 낚시 말은 금지.""",
    "sharp": """[제목 세기: 조금 더 날카롭게 — 애드센스 승인 준비 중이라 본문은 차분하게, 제목만 (2026-12-20 사장님)]
- 찾는 말을 맨 앞에 두고, 뒷부분에는 갈등(누가 득, 누가 손해), 반전(다들 아는 것과 다른 사실), 손해 장면 중 하나를 꼭 넣어요. 밋밋한 설명형 뒷부분 금지.
- 본문에 있는 구체 숫자(표 수, 금액, 기한, 비율) 하나를 넣으면 더 좋아요.
- 제목이 던진 질문은 본문 첫 소제목 안에서 바로 답해요. 본문이 답하지 않는 약속, 공포 조장, 「충격」「경악」 같은 말은 금지 (구글 정책: 불분명한 구실로 클릭 유도 금지).
- 본문(핵심, 더 자세히)의 말투는 바꾸지 않아요. 센 말은 편집자 생각 칸에만.""",
}


# 검색에서 '팔리는' 글 구조 (네이버 검색 콘텐츠 작성 가이드 2026-05·06, 업리카가 잰 AI 브리핑 인용 문장, 구글 디스커버 정책)
READER_GUIDE = """[쓰기 전에 독자부터 — 모든 글·카드·캡션·스레드 (2026-12-02 사장님 원칙)]
1. 먼저 웹 검색으로 세 가지를 확인하고 reader_research 에 적어요.
   - 궁금한 것: 사람들이 실제로 묻는 질문 3개 (네이버 지식iN·카페·자동완성·커뮤니티 질문 그대로의 말투)
   - 후기: 실제로 해 본 사람들의 후기·불만 2개 (잘 된 점, 실패한 점)
   - 요즘 이슈: 지금 이 주제가 다시 화제인 이유 1개 (뉴스, 계절, 가격 변화, 제도 변화. 없으면 '없음')
   본문은 이 질문에 답하고, 후기에서 나온 실패를 미리 막아 주고, 이슈가 있으면 첫 문단에 한 줄 넣어요.
2. 제목은 '찾는 말 + 궁금한 말' 순서: 맨 앞에 사람들이 검색창에 치는 말(메인 키워드), 그 뒤에 그 사람이 진짜 궁금한 것.
   예) 현관문 결로 + 문틀 틈부터 보세요 / 도어락 건전지 교체 + 했는데 또 삐삐? / 재초환 뜻 + 안 판 집에 2.2억 고지서
3. 고객이 아는 말로 써요. 업계 말(가스켓, 백셋, 래치볼트 등)은 사람들이 실제로 검색하는 말을 먼저 쓰고 괄호로 한 번만. 처음 보는 말은 그 자리에서 풀어요."""


SEARCH_GUIDE = """[검색에서 클릭되고 인용되는 글 구조 — 모든 블로그 글]
1. 첫 문단: 누가, 어떤 상황에서, 왜 이 글을 찾는지 한 줄 + 바로 답 한 문장. 인사말·배경 설명으로 시작하지 않아요.
2. 소제목마다 첫 문장은 그 소제목의 답이나 정의(「X는 ~하는 Y예요」). 근거와 설명은 그다음에.
3. 따라 하는 내용은 번호 목록, 둘 이상을 비교하면 표. 고려할 다른 선택지와 고르는 기준도 한 번.
4. 값이 바뀌는 정보(가격, 법, 제도, 메뉴 경로)에는 「2026년 ○월 기준」을 붙이고, 메뉴 경로·설정값은 한 문장에 그대로(설정 → 계정 → 보안).
5. 숫자와 근거는 출처가 있는 것만. 아쉬운 점, 주의할 점, 이런 경우엔 안 맞는다는 한계도 한 번 써요(신뢰가 클릭보다 오래 갑니다).
6. 제목: 메인 키워드를 앞에, 30~40자, 본문이 실제로 답하는 내용만 약속. 본문과 다른 낚시, 과장, 분노·공포 자극은 금지(네이버·구글 모두 노출을 줄여요).
7. meta_description: 검색 결과에서 눌러 볼 이유를 80~120자로(이 글에서만 얻는 숫자, 기준, 결론). 제목 반복 금지.
8. 끝: 결산 문장 대신, 독자가 다음에 할 행동 하나와 이어 읽을 관련 글 하나."""


# ---------- 점검 실패 기록 → 다음 글에서 처음부터 피하기 ----------
# 글마다 post.json 의 check_history 에 남겨요 (여러 승인 요청이 같은 파일을 고쳐 충돌하지 않게)
_CHECK_HIST = []
_FACTCHECK = {}  # 12/9 숫자 출처 대조 결과 (post.json factcheck)


def _issue_kind(issue):
    """'블로그: 핵심 부분이 1293자 (…)' → '블로그: 핵심 부분이 N자 (…)' 처럼 숫자를 지워 같은 종류로 묶어요"""
    return re.sub(r"\d[\d,]*", "N", issue)[:120]


def record_check_failures(site_id, issues):
    now = now_kst().isoformat(timespec="minutes")
    _CHECK_HIST.extend({"at": now, "kind": _issue_kind(i), "text": i[:200]} for i in issues)


def topic_balance_block(site_id, n=12, regular=False):
    """12/14 사장님: 인포베이 글이 관혼상제(축의금, 장례, 결혼식)로만 쏠림 → 최근 글 갈래를 세서 많이 쓴 갈래는 막고 안 쓴 갈래를 권해요.
    설정: site.json topic_categories {갈래: [제목에 나오는 말들]}, topic_caps {갈래: 최근 4편 중 최대 편수}. LLM 안 써요."""
    site = load_site(site_id)
    cats = site.get("topic_categories") or {}
    if not cats:
        return ""
    import issue
    titles = issue.recent_titles(site_id, n)
    if regular:  # 12/25 정기 글은 정기 글끼리 세요 (속보가 하루 2편씩 끼어서 정기 글 쏠림을 못 잡았음)
        titles = [t for t in issue.recent_titles(site_id, n * 5) if not t.startswith("⚡")][-n:]
    def cat_of(t):
        for c, words in cats.items():
            if any(w in t for w in words):
                return c
        return "기타"
    seq = [cat_of(t) for t in titles]
    cnt = {c: seq.count(c) for c in cats}
    last4, last6 = seq[-4:], seq[-6:]
    caps = site.get("topic_caps") or {}
    blocked = [c for c in cats if last4.count(c) >= caps.get(c, 2) or last6.count(c) >= 3]
    fresh = [c for c in cats if cnt[c] == 0]
    lines = ["최근 " + str(len(titles)) + "편 갈래: " + ", ".join(f"{c} {cnt[c]}" for c in cats if cnt[c]) + (f", 기타 {seq.count('기타')}" if "기타" in seq else "")]
    if blocked:
        lines.append("이번엔 쓰지 말 갈래(최근에 너무 많이 씀): " + ", ".join(blocked))
    if fresh:
        lines.append("최근에 한 번도 안 쓴 갈래, 이 중에서 먼저 찾아봐요: " + ", ".join(fresh))
    lines.append("한 갈래만 계속 쓰면 같은 독자만 와요. 막힌 갈래는 아무리 뜨거운 소재라도 이번엔 고르지 말고, 다른 갈래에서 고르세요. "
                 "마땅한 게 정말 없을 때만 막히지 않은 갈래 중 가장 덜 쓴 것으로.")
    return "[주제 갈래 고르게 — 사장님 지시 12/14]\n" + "\n".join(lines)


def check_lessons(site_id, days=45, top=8):
    """최근 이 사이트 글들에서 자주 걸린 점검 항목 (2번 이상) → 글쓰기 지시에 넣어요"""
    from collections import Counter
    from datetime import timedelta
    since = (now_kst() - timedelta(days=days)).isoformat()
    cnt = Counter()
    for d in post_dirs(site_id):
        for r in load_json(d / "post.json", {}).get("check_history") or []:
            if r.get("at", "") >= since:
                cnt[r["kind"]] += 1
    if quality.on(load_site(site_id)):  # 12/30 없앤 규칙에 걸렸던 기록은 다시 가르치지 않아요
        cnt = Counter({k: n for k, n in cnt.items() if not re.search(r"글자 수|표가 없|더 자세히|소제목|핵심 부분", k)})
    common = [(k, n) for k, n in cnt.most_common(top) if n >= 2]
    if not common:
        return ""
    return ("[최근 점검에서 자주 걸린 실수 — 이번에는 처음부터 피해서 쓰세요 (고치는 데 토큰이 또 들어요)]\n"
            + "\n".join(f"- {k} (최근 {n}번)" for k, n in common))


def search_query_block(site, topic):
    """정치처럼 그날 이슈로 쓰는 사이트: 글감에서 고른 '설명형 검색어'로 제목과 구조를 맞춰요.
    근거: 2026-11-24 시시비비 서치 콘솔 3개월 노출 55회. 뉴스 제목형 글은 언론사 기사에 밀리고, 사람들은 '생계급여 조건' 같은 말로 찾아요."""
    if not site.get("opinion"):
        return ""
    first = (topic or "").split("\n")[0].strip()
    idea = next((x for x in (load_json(SITES / site["id"] / "ideas.json", {}) or {}).get("ideas", [])
                 if x.get("search_query") and (x.get("title") == first or x.get("request") == first)), None)
    sq = idea["search_query"] if idea else ""
    sug = (idea or {}).get("google_suggest") or []
    return ("[검색어 맞추기 — 구글에서 찾히는 글로]\n"
            + (f"이 글의 설명형 검색어: '{sq}'" + (f" (네이버 월 {idea['metrics'].get('search_naver_month', 0):,}회)" if idea.get("metrics") else "") + "\n" if sq else
               "이 이슈를 보고 사람들이 구글에 직접 칠 설명형 검색어(예: '생계급여 조건', '특검법 뜻')를 먼저 하나 정하세요.\n")
            + ("구글 자동완성(사람들이 이어 치는 말): " + ", ".join(sug[:8]) + "\n" if sug else "")
            + ("규칙: 제목은 이 검색어로 시작해요. 첫 문단은 이 검색어로 찾아온 사람의 질문에 바로 답하고, 이번 소식은 그 제도가 지금 쓰이는 사례로 붙여요. "
               "몇 달 뒤에 와도 쓸모 있게, 바뀔 수 있는 값에는 기준 날짜. keywords.main 에 이 검색어를 그대로 적어요." if quality.on(site) else
              "규칙: 1) 제목은 이 검색어로 시작하고, 뒤에 이번 소식의 핵심 숫자·결론을 붙여요(예: '생계급여 조건, 2027년 기준 중위소득 32%… 누가 새로 받나'). "
              "기사 제목처럼 '누가 뭐라고 했다'로 시작하지 않아요. "
              "2) 첫 문단은 이 검색어로 찾아온 사람의 질문에 바로 답해요(무엇인지, 누구에게 해당하는지, 언제부터, 얼마). 그다음에 이번 소식. "
              "3) 소제목 3~4개는 자동완성에 나온 궁금증(조건, 금액, 신청, 언제부터, 뜻, 찬반)에 하나씩 답하게 질문형으로. "
              "4) 한 번 쓰고 끝나는 속보가 아니라 몇 달 뒤 검색해도 쓸모 있게, 바뀔 수 있는 값에는 '2026년 11월 기준'. "
              "5) keywords.main 에 이 검색어를 그대로 적어요."))


GSC_SITE = {"sisibibi": "sisibibi", "forsmartlife": "forsmartlife", "infobay": "infobay"}


def gsc_foothold(site_id, n=25):
    """12/10 (open-seo-mcp-skills content-brief 방식): 구글에서 이미 우리 글이 노출되는 검색어를 알려 줘서
    1) 같은 검색어를 노리는 새 글을 또 써서 서로 나눠 먹지 않게 2) 새 글 소제목·내부 링크에 활용하게"""
    if site_id not in GSC_SITE:
        return ""
    g = ((load_json(ROOT / "status/gsc_report.json", {}) or {}).get("sites") or {}).get(GSC_SITE[site_id]) or {}
    rows = g.get("all_queries") or []
    if not rows:
        return ""
    lines = [f"- {r['query']} → {r['title'] or r['url']} ({r['position']}위, 노출 {r['impressions']})" for r in rows[:n]]
    return ("[구글에서 이미 노출되는 우리 검색어 (최근 4주, 서치 콘솔)]\n" + "\n".join(lines)
            + "\n규칙: 이번 글의 검색어가 위 목록과 같은 뜻이면 새 글로 같은 검색어를 또 노리지 말고, 다른 각도(대상·상황·최신 변화)로 검색어를 바꾸세요. "
              "위 글은 내용이 이어질 때 내부 링크로 연결해요. 이번 주제와 관련된 위 검색어는 소제목이나 첫 문단에 자연스럽게 넣어도 돼요.")


# 12/12 사장님: 사람은 한 가지로만 하지 않아요 → 글마다 30% 확률로 평소와 다른 방식을 하나 시험하고 post.json experiment 에 기록,
# 매주 성적표(tools/weekly_learn.py)가 실험한 글과 안 한 글을 비교해요
EXPERIMENTS = {
    "title": ["반전(다들 믿는 것과 다른 사실)", "숫자로 손해 보여 주기", "독자에게 묻는 질문형", "짜증 나는 순간 한 장면", "A vs B 비교",
              "대상 콕 집기(예: 20년 된 아파트, 원룸 세입자)", "결론 먼저 + 이유는 반만"],
    "threads": ["대화체 한 토막(누가 한 말로 시작)", "숫자 하나로 놀라게", "고백형(이거 몰랐던 사람?)", "둘 중 하나 고르게",
                "짧은 리스트 3줄", "반대 의견 일부러 던지기", "아주 짧게 한 줄 + 질문"],
}


def pick_experiment(site):
    if random.random() >= float((site.get("explore") or {}).get("rate", 0.3)):
        return {}
    ex = EXPERIMENTS
    if quality.on(site):  # 12/30 새 규칙과 부딪히는 실험은 빼요
        ex = {"title": [x for x in ex["title"] if not x.startswith(("숫자로", "결론 먼저"))], "threads": [x for x in ex["threads"] if x not in ("둘 중 하나 고르게", "짧은 리스트 3줄", "반대 의견 일부러 던지기")]}
    return {k: random.choice(v) for k, v in ex.items() if random.random() < 0.6} or {"title": random.choice(ex["title"])}


def build_prompt(site, topic, notes, view=None):
    blog = blog_kind(site) != "none"
    m = site.get("monetization") or {}
    posts = published_posts(site["id"])
    p = [f"[사이트]\n{site_profile(site)}",
         f"[오늘] {now_kst():%Y-%m-%d (%a)}",
         "[최근에 쓴 제목 — 겹치지 않게]\n" + "\n".join([x["title"] for x in posts][-30:] or ["(없음)"]),
         "[승인 대기 중인 글 주제(영문 요약) — 이 주제들과도 겹치지 않게, 다른 주제로]\n" + "\n".join(pending_topics(site["id"]) or ["(없음)"])]
    q2 = quality.on(site)
    if blog:
        if q2:  # 12/30 사장님 확정: 겹치고 부딪히던 다섯 묶음 대신 한 벌
            p.append(quality.blog_block(site))
        else:
            p.append(STAGE_GUIDE.get(m.get("stage", "pre_adsense" if blog_kind(site) == "wordpress" else "adpost"), ""))
            p.append(READER_GUIDE)
            p.append(SEARCH_GUIDE)
            p.append(TITLE_GUIDE)
            if TITLE_EDGE.get(site.get("title_edge", "")):
                p.append(TITLE_EDGE[site["title_edge"]])
        links = [x for x in posts if x["url"]][-(15 if q2 else 40):]
        if m.get("internal_links", True) and links:
            p.append("[내부 링크 후보 — 관련 있는 글만 본문에 2~3개 자연스럽게 [제목](주소)로]\n" + "\n".join(f"- {x['title']}: {x['url']}" for x in links))
        gq = gsc_foothold(site["id"])
        if gq:
            p.append(gq)
        lt = learned_block(site, "title_rules")
        if lt:
            p.append(lt.strip())
        exp_ = site.get("_experiment") or {}
        if exp_:
            p.append("[이번 글은 실험 — 평소 하던 방식 말고 이걸로 해 봐요. 사실만, 금지선은 그대로]\n"
                     + (f"- 제목: '{exp_['title']}' 패턴으로 최종 제목을 정해요\n" if exp_.get("title") else "")
                     + (f"- 스레드 본문: '{exp_['threads']}' 형식으로\n" if exp_.get("threads") else ""))
        cp = coupang_items(site)
        funnel = (m.get("coupang") or {}).get("funnel") and "buy" in (site.get("topic_mix") or {})
        if q2:  # 12/31: 수익 규칙은 quality.MONEY 한 벌. 상품 목록은 이 주제와 닿는 것과 최근 것만(전에는 70개를 다 넣었어요)
            if m.get("stage") == "pre_adsense" or site.get("_mix_turn") == "order":
                cp = []
            else:
                import checks as _ck
                near = [i for i in cp if topic and _ck._stems(topic) & _ck._stems(i["name"])]
                cp = near[:15] + [i for i in cp[-15:] if i not in near]
                clicks = (load_json(ROOT / "status/coupang_report.json", {}) or {}).get("by_post") or {}
                clicks = {x["title"]: v for x in posts for t, v in clicks.items() if t[:12] == x["title"][:12]}  # 제목을 고친 글도 같은 글로
                best = sorted((x for x in posts if x["url"] and (clicks.get(x["title"]) or {}).get("clicks", 0) >= 2), key=lambda x: -clicks[x["title"]]["clicks"])[:4]
                if best:
                    p.append("[쿠팡 링크가 실제로 많이 눌린 우리 글 — 이런 주제와 짜임이 통했어요. 관련 있으면 이 글로도 이어 줘요]\n"
                             + "\n".join(f"- {x['title']} (30일 클릭 {clicks[x['title']]['clicks']}번): {x['url']}" for x in best))
                g = buy_guides(site)
                if g:
                    p.append("[우리 비교 글 — 살 사람은 여기로 이어 줘요]\n" + "\n".join(g[-8:]))
        elif funnel and not topic and site.get("_mix_turn") != "buy":
            cp = cp[:6]  # 정보형 차례도 쿠팡 목록을 줘요 (12/1: 목록을 비워서 링크 0개인 글이 나왔음). 1~2개만 쓰게 INFO_FUNNEL 로 제한
            p.append(INFO_FUNNEL)
            g = buy_guides(site)
            p.append("[우리 구매 가이드 글]\n" + ("\n".join(g) if g else "(아직 없음 → 꼭 사야 하면 쿠팡 1개만)"))
        elif (m.get("coupang") or {}).get("enabled") and m.get("stage") != "pre_adsense":
            p.append(COUPANG_GUIDE)
            if funnel and site.get("_mix_turn") == "buy":
                p.append(BUY_GUIDE)
        if cp:
            p.append("[쿠팡 파트너스 링크 — 아래 주소만 그대로 사용, 다른 쇼핑 링크 금지. "
                     "대가성 문구는 프로그램이 글 맨 위에 한 번 넣으니 본문·링크 옆에는 쓰지 마세요. "
                     "링크는 문장 안에 [상품 이름](cp:키) 그대로 넣으면 프로그램이 진짜 주소와 상품 이미지 카드로 바꿔요]\n"
                     + "\n".join(f"- {i['name']} ({i.get('note', '')})" + (" [로켓배송]" if i.get("rocket") else "")
                                 + (f" [조회 때 가격 {int(i['price']):,}원]" if str(i.get("price") or "").isdigit() else "") + f": cp:{i['key']}" for i in cp)
                     + "\n(로켓배송 표시가 있는 상품은 비교표 '대략 가격대' 옆에 '로켓배송'이라고 써도 돼요. 가격은 바뀌니 '조회 시점 기준 ○천 원대'처럼 범위로만)")
    exp = experiences(site)
    if exp:
        p.append("[운영자 경험 — 사장님이 확인한 것만, 필요할 때 이 범위 안에서]\n" + exp)
    kd = "" if quality.on(site) and blog_kind(site) == "naver" else keyword_data(site)
    if kd:
        p.append("[네이버 월간 검색량 (검색광고 키워드 도구, 실제 조회값)]\n" + kd)
    import trends as _tr
    p.append(_tr.naver_trends_block(site["id"]))
    if not quality.on(site):  # 12/30: 순위 확인이 11/29 에 멈춘 뒤에도 그 숫자로 방향을 정하고 있었어요
        p.append(_tr.ranks_block(site["id"]))
    p.append(check_lessons(site["id"]))
    if topic:
        p.append(f"[주제/제목 지정]\n{topic}\n(이 주제로 쓰되 제목은 검색 키워드와 후킹을 살려 다듬어도 됩니다)")
        sq = search_query_block(site, topic)
        if sq:
            p.append(sq)
    else:
        if site.get("_mix_turn"):
            p.append("[이번 글 종류]\n" + site["topic_mix"][site["_mix_turn"]]["guide"])
        if site.get("keyword_gate"):
            p.append(keyword_pool_block(keyword_pool(site)))
        tb = topic_balance_block(site["id"], regular=True)
        if tb:
            p.append(tb)
        p.append("[주제 고르기]\n사이트 주제 안에서, 지금 시기에 검색이 많고 최근 글과 겹치지 않는 주제를 웹 검색으로 확인해 하나 고르세요. "
                 "검색량 자료가 있으면 우선 참고하고 근거를 why_this_topic 에 적으세요.\n후보 키워드: " + ", ".join(site.get("seeds", [])))
    extra = []
    if (site.get("app") or {}).get("kind") == "commonsense":
        import commonsense
        extra = commonsense.recent_inserted(site["id"])
    if extra:
        p.append("[앱에 새로 들어간 카드 — 주제로 쓰기 좋아요]\n" + "\n".join(extra[-10:]))
    if (site.get("app") or {}).get("kind") == "commonsense" and blog_kind(site) != "none":
        import commonsense
        vs = commonsense.vote_stats(site["id"])
        if vs:
            p.append("[커먼센스 실제 투표 결과 — 우리만 가진 데이터, 검색엔진과 AI 요약이 따라 할 수 없는 근거]\n" + "\n".join(vs[:25]) + "\n"
                     "주제와 관련된 카드가 있으면 본문에 「커먼센스 투표(○명 참여, " + f"{now_kst():%Y년 %m월}" + " 기준)」처럼 출처를 밝혀 숫자 그대로 인용하고, 투표 페이지로 가서 직접 투표해 보라고 한 줄 안내해요. "
                     "참여 수가 적으면 '참고용'이라고 밝혀요. 관련 카드가 없으면 쓰지 않아요. 숫자를 바꾸거나 지어내지 않아요.")
    if site.get("poll"):
        try:
            import polls
            past = [(json.loads(f.read_text(encoding="utf-8"))) for f in sorted((ROOT / "content" / site["id"]).glob("*/post.json"))[-20:]]
            past = [x for x in past if x.get("poll_id")]
            res = polls.results(site, [x["poll_id"] for x in past]) if past else {}
            lines = [f"- {x['poll_statement']} → {res[x['poll_id']][0]}명 참여, 찬성 {res[x['poll_id']][1]}%" for x in past
                     if x["poll_id"] in res and res[x["poll_id"]][0] >= 5 and res[x["poll_id"]][1] is not None]
            if lines:
                p.append("[시시비비 독자 투표 결과 — 우리 사이트에만 있는 데이터]\n" + "\n".join(lines) + "\n"
                         "이번 주제와 관련 있을 때만 본문에 「시시비비 독자 투표(○명 참여, " + f"{now_kst():%m월 %d일}" + " 기준)」처럼 출처를 밝혀 숫자 그대로 인용해요. "
                         "참여가 30명 미만이면 '참고용'이라고 밝혀요. 숫자를 바꾸거나 지어내지 않아요.")
        except Exception as e:  # noqa: BLE001
            log(f"  독자 투표 결과 못 읽음: {e}")
    if view:
        p.append("[편집자 견해 — 사장님이 직접 쓴 원문. 글의 관점과 '## 편집자 생각' 칸의 바탕]\n" + view + "\n\n"
                 "규칙: 1) 본문(사실 정리)은 견해와 상관없이 사실과 양쪽 입장을 공정하게 써요. "
                 "2) '## 편집자 생각' 칸은 이 견해를 쉬운 말로 줄여 써요. 입장·주장 방향은 절대 바꾸거나 누그러뜨리지 말고, 짧은 문단 3개 이내(합쳐서 400자 안팎). "
                 "3) 견해 속 사실(숫자·날짜·사건)은 웹 검색으로 확인해 틀리면 바로잡고, 확인 안 되면 빼요. 특정인 비방·확인 안 된 의혹 단정은 빼요. "
                 "4) 견해의 문장을 그대로 길게 옮기지 말고 사장님 말투로 다시 써요.")
    if site.get("_user_photos"):
        p.append(f"[사장님이 직접 찍은 실제 사진 {site['_user_photos']}장 — 이 메시지 앞에 '사진 N' 순서로 붙어 있어요]\n"
                 "이 글은 이 사진들이 중심이에요. 1) 사진에 실제로 보이는 것(작업 과정, 자재, 도구, 상태, 결과)을 정확히 읽어서 글의 소재로 써요. 보이지 않는 것은 추측해서 쓰지 말아요. "
                 "2) 사진 속 상황에 대한 사실(언제, 어디서, 얼마나 걸렸는지, 비용 등)은 사장님 메모에 있는 것만 써요. 메모에 없으면 '사진처럼'처럼 사진 기준으로만 설명해요. "
                 "3) 사이트 규칙이 1인칭 경험을 금지하지 않으면(예: 우드엔조이) 사진과 메모 범위 안에서 직접 한 작업으로 써도 돼요. 금지하면 '이런 경우'처럼 일반 설명으로. "
                 "4) 정보(방법, 주의점, 기준)는 사진 내용과 이어지게, 확인된 사실만. 5) 사진은 [[photo:번호]]로 본문 흐름에 맞춰 모두 넣고, 대표 사진 번호를 hero_photo 로.")
        if notes:
            p.append(f"[사장님 메모 — 사진에 대한 설명, 사실은 여기 있는 것만]\n{notes}")
            notes = None
    if notes:
        p.append(f"[사장님이 고쳐 달라고 한 점 — 반드시 반영]\n{notes}")
    p.append(sns_style_block(site, site.get("_sns") or pick_sns_styles(site)))
    if blog_kind(site) == "naver" and not q2:  # 12/31: 글 규칙은 quality 한 벌만 (스킬 원문이 1만 자 넘게 들어가 서로 부딪혔어요)
        p.append(skills.block("naver-woodenjoy-post"))
    if needs_cards(site) and img_cfg(site)["hero"].get("provider") == "info":
        p.append("카드에 사진은 없어요. image 종류를 쓰지 말고, 표지에도 chips 나 grid 로 이 글의 비교나 숫자를 보여 줘요.")
    if needs_cards(site):
        p.append(CARD_GUIDE)
        p.append(skills.block("instagram-kr"))
        sb = series_block(site)
        if sb:
            p.append(sb)
    if site.get("threads", {}).get("enabled"):
        if q2:
            p.append(quality.threads_block(site) + learned_block(site, "threads_rules"))
        else:
            p.append(THREADS_GUIDE)
            p.append(THREADS_REACT)
            p.append(skills.block("threads-kr"))
            p.append(threads_hook_block(site))
    if img_cfg(site)["instagram"] == "photo_cards":
        p.append(PHOTO_CARD_GUIDE)
    p.append("[한국어 AI 티 줄이기 — 블로그·카드·캡션·스레드 모두]\n" + skills.text("korean-natural", 4500))
    p.append("[출력 JSON 형식]\n" + schema(site))
    return "\n\n".join(x for x in p if x)


# ---------- 파일·이미지 ----------
def brand_file(site):
    b = site.get("brand", {})
    data = {"cardLabel": b.get("cardLabel", site.get("name", "")), "handle": b.get("handle", ""), "colors": b.get("colors", {})}
    f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
    json.dump(data, f, ensure_ascii=False)
    f.close()
    return f.name


def render_cards(site, d):
    env = {**os.environ, "BRAND_FILE": brand_file(site), "CARD_THEME": str(design_no(d) // 9)}
    tf = SITES / site["id"] / "terms.json"
    if tf.exists():
        env["TERMS_FILE"] = str(tf)
    r = subprocess.run(["node", str(ROOT / "tools/render_cards.js"), str(d)], capture_output=True, text=True, env=env)
    log("  " + (r.stdout.strip() or r.stderr.strip()).replace("\n", "\n  "))
    qa = load_json(d / "cards/qa.json", {"ok": False, "issues": [r.stderr.strip()[:300]]})
    return qa.get("issues", []) if r.returncode else []


CARD_REVIEW = """카드뉴스 이미지 눈 검사 (card-image-check 스킬 규칙). 코드 검사는 이미 통과했어요. 사람 눈으로만 잡히는 것만 보세요.
A. 내용: 1) 그림이 제목·라벨과 같은 것을 말하는가(그림을 말로 다시 설명해 보고 제목과 맞는지) 2) 부품·물건 모양이 실제와 맞는가
   3) 카드 내용이 블로그 글·캡션과 어긋나지 않는가(예: '자세한 건 블로그에'라고 했는데 글에 그 내용이 없음) 4) 표지에 약속한 개수와 실제 장 수가 맞는가
B. 글자: 5) 오타·띄어쓰기(한 자씩 읽기) 6) 글자가 그림·다른 글자와 겹치거나 잘림
C. 구성: 7) 같거나 비슷한 내용·그림이 반복되는 장 8) 표지만 보고 주제가 보이는가, 마지막 장에 행동 안내(저장·보내기·블로그)가 있는가
확실한 문제만 적으세요. 취향 의견, 애매한 것은 적지 마세요.
출력: {"issues": ["3장: 그림은 인도어인데 제목은 아웃도어", ...]} 문제가 없으면 {"issues": []}"""


def review_cards(site, d, res):
    """렌더링된 카드를 Claude가 직접 보고 내용·오타·반복을 점검해요 (코드로 못 잡는 것)"""
    import base64
    import io
    from PIL import Image
    files = sorted((d / "cards").glob("[0-9][0-9].jpg"))
    if not files or os.environ.get("MOCK_LLM"):
        return []
    blocks = []
    for i, f in enumerate(files[:12], 1):
        im = Image.open(f).convert("RGB")
        im.thumbnail((540, 675))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=80)
        blocks += [{"type": "text", "text": f"{i}장"},
                   {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}}]
    ctx = {"title": res.get("title"), "caption": (res.get("instagram") or {}).get("caption", ""), "article": (res.get("article_md") or "")[:6000]}
    blocks.append({"type": "text", "text": CARD_REVIEW + "\n\n" + skills.block("card-image-check") + "\n\n[글·캡션]\n" + json.dumps(ctx, ensure_ascii=False)})
    try:
        out = llm.ask_json("당신은 꼼꼼한 카드뉴스 검수자입니다. 출력은 설명 없이 JSON 한 덩어리입니다.", blocks,
                           model=helper_model(site), web_search=False, max_tokens=2000, mock_name="card_review")
    except Exception as e:  # noqa: BLE001  눈 검사가 실패해도 글 만들기는 계속
        log(f"  카드 눈 검사 건너뜀: {str(e)[:120]}")
        return []
    issues = [str(x) for x in (out.get("issues") or []) if str(x).strip()][:8]
    if issues:
        log("  카드 눈 검사:\n   - " + "\n   - ".join(issues))
    return issues


def design_no(d, salt=0):
    """글마다 다른 디자인 번호: 같은 사이트의 글 순서대로 돌려서 연달아 같은 모양이 나오지 않게 (다시 만들면 salt로 바꿔요)"""
    n = len([x for x in d.parent.glob("*") if x.is_dir()])
    return n * 9 + salt  # 썸네일 8가지 모양 × 색 6가지가 글마다 함께 바뀌어요


def make_thumb(d, text, salt=0):
    """대표사진(hero.jpg) 위에 후킹 문구를 크게 얹어 네이버 홈피드 썸네일로 만들어요. 원본은 hero_raw.jpg"""
    import shutil
    raw = d / "hero_raw.jpg"
    if not raw.exists():
        shutil.copy(d / "hero.jpg", raw)
    r = subprocess.run(["node", str(ROOT / "tools/render_thumb.js"), str(raw), str(d / "hero.jpg"), text, str(design_no(d, salt))],
                       capture_output=True, text=True)
    log("  " + (r.stdout.strip() or r.stderr.strip()[:300]))


def remake_thumb(site_id, dir_, text=None):
    """이미 만든 글의 대표사진을 사실적인 사진+후킹 문구 썸네일로 다시 만들어요"""
    site = load_site(site_id)
    d = (ROOT / dir_).resolve()
    post = load_json(d / "post.json", {})
    ic = img_cfg(site)
    if ic["hero"].get("provider") == "info" and post.get("info_image"):
        info_image(site, post["info_image"], d)
        return
    text = (text or post.get("thumb_text") or "").replace("\\n", "\n")
    for f in ("hero.jpg", "hero_raw.jpg"):
        (d / f).unlink(missing_ok=True)
    size = (1080, 1080) if ic["hero"].get("thumb_text") else (1200, 675)
    imagegen.generate(post["hero_prompt"] + (" " + ic["photo_style"] if ic["photo_style"] else ""), d / "hero.jpg", ic["hero"], size=size)
    if text and ic["hero"].get("thumb_text") and (d / "hero.jpg").exists():
        import random
        make_thumb(d, text, salt=random.randint(1, 47))
        post["thumb_text"] = text
    for ph in post.get("photos", []):  # 빠진 본문 사진도 같이 (이미지 키가 없을 때 만든 글)
        f = d / ph["file"]
        if not f.exists():
            try:
                imagegen.generate((ph.get("prompt") or f"Photo of: {ph.get('alt', '')}") + (" " + ic["photo_style"] if ic["photo_style"] else ""), f, ic["hero"], size=(1200, 800))
            except Exception as e:  # noqa: BLE001
                log(f"  사진 {ph['file']} 실패: {e}")
    md = (d / "article.md").read_text(encoding="utf-8")
    if "[[hero]]" not in md:  # 대표사진 자리가 없으면 첫 문단 뒤에
        parts = md.split("\n\n", 2)
        md = "\n\n".join(parts[:2] + ["[[hero]]"] + parts[2:]) if len(parts) > 2 else md + "\n\n[[hero]]"
        (d / "article.md").write_text(md, encoding="utf-8")
    post.setdefault("cost", {})
    save_json(d / "post.json", post)
    preview_html(site, post, d)
    log(f"대표사진 다시 만들기 끝: {d.name} (이미지 {sum(imagegen.IMAGES.values())}장)")


OPINION_SYS = ("당신은 정치 블로그 편집자의 문장을 다듬는 교정자예요. 편집자의 입장과 주장 방향은 절대 바꾸거나 누그러뜨리거나 반대 입장을 섞지 않아요. "
               "맞춤법·문장만 자연스러운 해요체로 다듬고, 사실 주장은 본문과 출처에 있는 범위에서만. 본문과 다른 사실(숫자, 날짜)이 있으면 본문 기준으로 고치고 notes 에 적어요. "
               "특정인에 대한 욕설·모욕·확인 안 된 의혹 단정은 빼고 notes 에 적어요. 출력은 JSON 한 덩어리.")


def add_opinion(site_id, dir_, notes):
    """사장님 의견(notes)을 다듬어 글 끝 '## 편집자 생각'으로 붙여요 (출처 앞). 다시 넣으면 바꿔요."""
    site = load_site(site_id)
    d = (ROOT / dir_).resolve()
    post = load_json(d / "post.json", {})
    md = (d / "article.md").read_text(encoding="utf-8")
    md = re.sub(r"\n## 편집자 생각\n.*?(?=\n## |\Z)", "\n", md, flags=re.S).rstrip() + "\n"
    if not (notes or "").strip():
        log("의견이 비어 있어요 → 편집자 생각 칸을 뺐어요")
        post["opinion"] = ""
    else:
        res = llm.ask_json(OPINION_SYS, f"[본문]\n{md[:9000]}\n\n[편집자 의견 원문]\n{notes}\n\n"
                           '[출력 JSON]\n{"opinion_md": "다듬은 편집자 생각 2~6문단 마크다운(소제목 없이)", "notes": "바꾼 점·뺀 점(없으면 빈 문자열)"}',
                           model=site.get("llm", {}).get("model"), web_search=False, mock_name=f"{site_id}_opinion")
        op = (res.get("opinion_md") or "").strip()
        block = f"## 편집자 생각\n\n{op}\n"  # 12/30: 글마다 똑같이 붙던 안내 문장 뺌 (소제목으로 구분돼요)
        m = re.search(r"\n## (참고 자료|출처|참고)\b", md)
        md = (md[:m.start()] + "\n" + block + md[m.start():]) if m else md.rstrip() + "\n\n" + block
        post["opinion"] = notes
        post["opinion_edit_notes"] = res.get("notes", "")
        log(f"편집자 생각 넣음 ({len(op)}자){' · ' + res['notes'] if res.get('notes') else ''}")
    (d / "article.md").write_text(md, encoding="utf-8")
    prev = post.get("cost")
    post["cost"] = usage_cost(prev)
    save_json(d / "post.json", post)
    preview_html(site, post, d)


# AI 사진이 매번 같은 구도로 나오지 않게 글마다 돌려 써요
SHOTS = ["Composition: close-up of hands working on the part, shallow framing.",
         "Composition: overhead top-down view looking straight down.",
         "Composition: wide shot showing the whole corner of the room, subject small in frame.",
         "Composition: low angle from floor level.",
         "Composition: side view at eye level, subject off-center to the left.",
         "Composition: extreme detail of the problem area (scratch, gap, loose screw), slightly out-of-focus background.",
         "Composition: shot through a doorway, partly blocked foreground.",
         "Composition: evening warm indoor light, subject on the right third."]


def info_image(site, info, d):
    """표, 순서, 막대 그림을 그려 hero.jpg 로 (LLM 안 써요). 네이버는 홈피드에 맞춰 정사각형, 웹사이트는 가로형"""
    size = "1080x1080" if blog_kind(site) == "naver" else "1200x675"
    (d / "info.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    r = subprocess.run(["node", str(ROOT / "tools/render_info.js"), str(d / "info.json"), str(d / "hero.jpg"), size, str(design_no(d))],
                       capture_output=True, text=True, env={**os.environ, "BRAND_FILE": brand_file(site)})
    log("  " + (r.stdout.strip() or r.stderr.strip())[:300])
    return r.returncode == 0


def make_images(site, res, d):
    d.mkdir(parents=True, exist_ok=True)
    ic = img_cfg(site)
    if ic["hero"].get("provider") == "info":  # 12/31 사장님: 현장처럼 만든 AI 사진 대신 표, 순서, 막대 그림
        if res.get("info_image") and not res.get("real_photos"):
            info_image(site, res["info_image"], d)
    elif ic["hero"].get("provider") != "none" and not (d / "hero.jpg").exists() and res.get("hero_prompt"):
        try:
            size = (1080, 1080) if ic["hero"].get("thumb_text") else (1200, 675)
            imagegen.generate(res["hero_prompt"] + " " + SHOTS[design_no(d) // 9 % len(SHOTS)] + (" " + ic["photo_style"] if ic["photo_style"] else ""), d / "hero.jpg", ic["hero"], size=size)
            if ic["hero"].get("thumb_text") and res.get("thumb_text") and (d / "hero.jpg").exists():
                make_thumb(d, res["thumb_text"])
        except Exception as e:  # noqa: BLE001
            log(f"  대표 이미지 실패: {e}")
    for ph in (res.get("photo_prompts") or [])[:ic["photos"]]:
        f = d / f"photo{ph['id']}.jpg"
        if f.exists():
            continue
        size = (1080, 1350) if ic["instagram"] == "photo_cards" else (1200, 800)
        try:
            imagegen.generate(ph["prompt"] + " " + SHOTS[(design_no(d) // 9 + int(ph["id"])) % len(SHOTS)] + (" " + ic["photo_style"] if ic["photo_style"] else ""), f, ic["hero"], size=size)
        except Exception as e:  # noqa: BLE001
            log(f"  사진 {ph['id']} 실패: {e}")
    # 없는 사진을 가리키는 카드는 정리해요
    for s in (res.get("cards") or {}).get("slides", []):
        b = s.get("body") or {}
        if b.get("kind") == "image" and b.get("src", "hero.jpg") == "hero.jpg" and (d / "hero_raw.jpg").exists():
            b["src"] = "hero_raw.jpg"
        if b.get("kind") == "image" and not (d / b.get("src", "hero.jpg")).exists():
            s.pop("body")
        if s.get("photo") and not (d / s["photo"]).exists():
            s.pop("photo")


def write_post(site, res, d, topic):
    d.mkdir(parents=True, exist_ok=True)
    platforms = []
    if blog_kind(site) != "none":
        platforms.append("blog")
    platforms += [p for p in ("threads", "instagram") if site.get(p, {}).get("enabled")]
    old = load_json(d / "post.json", {})
    post = {
        "id": f"{site['id']}/{d.name}", "site": site["id"], "title": res["title"], "status": "draft",
        "rewrite_of": (re.search(r"rewrite_of: (\S+)", topic or "") or [None, None])[1] or old.get("rewrite_of"),
        "created_at": now_kst().isoformat(timespec="minutes"), "requested_topic": topic or "",
        "keywords": res.get("keywords", {}), "brief": res.get("brief", {}), "why_this_topic": res.get("why_this_topic", ""), "reader_research": res.get("reader_research") or {},
        "title_candidates": res.get("title_candidates") or old.get("title_candidates") or [], "title_judge": res.get("title_judge") or old.get("title_judge"), "experiment": site.get("_experiment") or old.get("experiment") or {}, "title_research": res.get("title_research") or old.get("title_research", ""), "own_thing": res.get("own_thing") or old.get("own_thing", ""),
        **{k: v for k, v in (("shape", site.get("_shape") or old.get("shape")), ("top_titles", res.get("top_titles") or old.get("top_titles")),
                              ("serp_small", res.get("serp_small") or old.get("serp_small")), ("serp_gap", res.get("serp_gap") or old.get("serp_gap")),
                              ("info_image", res.get("info_image") or old.get("info_image"))) if v},
        "meta_description": res.get("meta_description", ""), "hero_prompt": res.get("hero_prompt", ""), "thumb_text": res.get("thumb_text", ""),
        "category": res.get("category", ""), "kind": res.get("kind", ""), "summary": res.get("summary") or old.get("summary") or [],
        "conclusion": res.get("conclusion") or old.get("conclusion", ""),
        "term_def": res.get("term_def") or old.get("term_def", ""),
        "poll_statement": res.get("poll_statement") or old.get("poll_statement", ""),
        "opinion": old.get("opinion", ""),
        "photos": [{"file": f"photo{p['id']}.jpg", "alt": p.get("alt", ""), "prompt": p.get("prompt", ""), **({"real": True} if p.get("real") else {})} for p in res.get("photo_prompts") or []],
        "real_photos": res.get("real_photos") or old.get("real_photos") or [],
        "sources": res.get("sources", []), "platforms": platforms, "blog_platform": blog_kind(site),
        "instagram": res.get("instagram") if "instagram" in platforms else None,
        "threads": res.get("threads") if "threads" in platforms else None,
        "revision": old.get("revision", 0) + (1 if old else 0),
        **({"published": old["published"]} if old.get("published") else {}),
        **({"revise_request": old["revise_request"]} if old.get("revise_request") else {}),  # 12/7: 발행된 글을 다시 만들 때 같은 글(같은 주소)을 고치도록 발행 기록 유지
    }
    wish = [w for w in (res.get("coupang_wish") or []) if w.get("name")]
    if wish:
        post["coupang_wish"] = wish
        got = add_coupang_wish(site, wish, d, post["title"])
        if got and res.get("article_md"):  # API로 바로 찾은 상품은 이번 글에도 넣어요 (전에는 다음 글부터였어요)
            res["article_md"] = insert_coupang(res["article_md"], got, site)
    md = res["article_md"] = expand_cp(site, res.get("article_md"))
    if md:
        cp = coupang_items(site)
        disclosure = (site.get("monetization") or {}).get("coupang", {}).get(
            "disclosure", "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.")
        # 대가성 문구는 맨 위 한 번만 (공정위 지침: 본문 첫 부분) → 링크 옆 중복 문구 제거
        md = re.sub(r"\s*[*_]?\(?이 링크는 쿠팡 파트너스[^)\n]*\)?[*_]?", "", md)
        if "link.coupang.com" in md and disclosure not in md:  # 쿠팡 링크가 있으면 무조건 맨 위에
            md = disclosure + "\n\n" + md
            post["coupang"] = True
        import signature
        b = res.get("bill") or {}
        if b.get("url"):
            import sources as _src
            if not _src.alive(b["url"]):
                b["url"] = ""
        md = related_block(site, md, post.get("title", ""))
        blk = signature.block(site, res, f"{now_kst():%Y년 %-m월}")
        if blk:  # 사이트 고정 형식(대조표·판정표·법안 단계)
            md = signature.insert(md, blk)
            post["signature"] = {k: res.get(k) for k in ("myth_check", "verdict", "bill") if res.get(k)}
        elif site.get("signature"):
            log(f"  고정 형식({site['signature']})이 비어서 빠졌어요")
        (d / "article.md").write_text(md, encoding="utf-8")
        res["article_md"] = md
    save_json(d / "post.json", post)
    if res.get("cards"):
        save_json(d / "cards.json", res["cards"])
    return post


def add_coupang_wish(site, wish, d, title):
    """링크가 필요한 상품을 쿠팡 링크 목록에 '링크 필요'로 올려요 → 관리화면 '쿠팡 링크'에 보여요"""
    c = (site.get("monetization") or {}).get("coupang") or {}
    f = ROOT / c.get("links_file", f"sites/{site['id']}/coupang.json")
    data = load_json(f, {"items": []})
    have = {(i.get("search") or i.get("name") or "").replace(" ", "") for i in data.get("items", [])}
    for w in wish:
        k = (w.get("search") or w["name"]).replace(" ", "")
        if k in have:
            continue
        data.setdefault("items", []).append({
            "key": _uniq_key(slugify(w.get("search") or w["name"])[:40], data),
            "name": w["name"], "search": w.get("search", ""), "url": "",
            "status": f"링크 필요 ({now_kst():%m/%d}, {title[:30]})",
            "post_dir": d.relative_to(ROOT).as_posix(), "after": w.get("after", ""), "site": site["id"]})
        have.add(k)
    import coupang
    if coupang.ready():  # 쿠팡 API 키가 있으면 '링크 필요' 상품을 바로 검색해서 채워요
        n = coupang.fill(data.get("items", []), f"{now_kst():%m/%d}")
        if n:
            log(f"  쿠팡 링크 {n}개 자동으로 채웠어요 (관리화면 '쿠팡 링크'에서 확인)")
    save_json(f, data)
    by = {(i.get("search") or i.get("name") or "").replace(" ", ""): i for i in data.get("items", [])}
    got = []
    for w in wish:
        i = by.get((w.get("search") or w["name"]).replace(" ", ""))
        if i and i.get("url"):
            got.append({"name": w["name"], "url": i["url"], "after": w.get("after", ""), "why": w.get("why", "")})
    return got


def _uniq_key(base, data):
    """한글 검색어는 영문 키가 'post' 같은 흔한 말로 겹쳐서, 겹치면 숫자를 붙여요"""
    keys = {i.get("key") for i in data.get("items", [])}
    base = base or "item"
    k, n = base, 2
    while k in keys:
        k, n = f"{base}-{n}", n + 1
    return k


def insert_coupang(md, got, site):
    """'after' 문장이 있는 문단 바로 아래에 [상품](링크) 한 줄. 글 전체 쿠팡 링크는 최대 3개(settings naver_max_links)"""
    cap = ((load_json(ROOT / "config/settings.json", {}).get("affiliate") or {}).get("coupang") or {}).get("naver_max_links", 3)
    paras = md.split("\n\n")
    left = []
    for g in got:
        if len(set(re.findall(r"https?://link\.coupang\.com/[^\s)\]]+", "\n\n".join(paras)))) >= cap:
            break
        if g["url"] in "\n\n".join(paras):
            continue
        key = re.sub(r"\s+", "", g.get("after") or "")[:14]
        idx = next((n for n, p in enumerate(paras) if key and key in re.sub(r"\s+", "", p)
                    and not p.lstrip().startswith(("|", "#", "[["))), None)
        if idx is None:
            left.append(g)  # 넣을 문장을 못 찾으면 '이 글에 쓴 준비물' 칸으로 모아요 (12/4 소파 글 링크 0개 사고)
            continue
        at = idx + 1
        while at < len(paras) and paras[at].startswith("👉 ["):  # 같은 자리 비교 상품은 순서대로 이어서
            at += 1
        why = f" — {g['why']}" if g.get("why") else ""
        paras.insert(at, f"👉 [{g['name']} 가격, 후기 보기]({g['url']}){why}")  # 12/14 무엇을 확인하러 가는지 쓰기
        log(f"  쿠팡 링크 넣음: {g['name']}")
    md = "\n\n".join(paras)
    return pick_box(supplies_block(md, left, cap), got)


def pick_box(md, got):
    """12/14 사장님: 쿠팡 클릭이 적음 → 첫 쿠팡 링크가 글 55% 지점이라 사기 전에 나가요.
    도입부 바로 아래(첫 소제목 앞)에 '이런 집은 A' 3줄 결론 상자를 넣어요. 같은 주소라 링크 개수 상한(3개)은 안 늘어요."""
    rows = [g for g in got if g.get("why") and g["url"] in md][:3]
    if len(rows) < 2 or "## 한눈에 고르기" in md:
        return md
    box = "## 한눈에 고르기\n\n" + "\n".join(f"- {g['why']} → [{g['name']}]({g['url']})" for g in rows) + "\n\n"
    i = md.find("\n## ")
    return md[:i + 1] + box + md[i + 1:] if i >= 0 else md


def supplies_block(md, items, cap=3):
    """본문 문장 옆에 못 넣은 상품을 '## 이 글에 쓴 준비물' 칸에 모아 넣어요 (자주 묻는 질문/체크리스트/요약 앞)"""
    have = set(re.findall(r"https?://link\.coupang\.com/[^\s)\]]+", md))
    rows = []
    for g in items:
        if len(have) >= cap or g["url"] in md:
            continue
        why = f" — {g['why']}" if g.get("why") else ""
        rows.append(f"👉 [{g['name']} 가격, 후기 보기]({g['url']}){why}")
        have.add(g["url"])
        log(f"  쿠팡 링크 넣음 (준비물 칸): {g['name']}")
    if not rows:
        return md
    if "## 이 글에 쓴 준비물" in md:
        return re.sub(r"(## 이 글에 쓴 준비물[^\n]*\n)", lambda m: m.group(1) + "\n" + "\n\n".join(rows) + "\n", md, count=1)
    block = "## 이 글에 쓴 준비물\n\n" + "\n\n".join(rows) + "\n\n"
    for h in ("## 하기 전 체크리스트", "## 자주 묻는 질문", "## 3줄 요약", "## 참고 자료"):
        if h in md:
            return md.replace(h, block + h, 1)
    return md.rstrip() + "\n\n" + block


def preview_html(site, post, d):
    f = d / "article.md"
    if not f.exists():
        return
    alts = {p["file"]: p["alt"] for p in post.get("photos", [])}

    def img(name):
        if name == "hero":
            return ("hero.jpg", post["title"]) if (d / "hero.jpg").exists() else (None, None)
        kind, n = name.split(":")
        if kind == "photo":
            fn = f"photo{n}.jpg"
            return (fn, alts.get(fn, "")) if (d / fn).exists() else (None, None)
        fn = f"cards/{int(n):02d}.jpg"
        return (fn, f"카드 {n}") if (d / fn).exists() else (None, None)
    (d / "article.html").write_text(mdhtml.convert(f.read_text(encoding="utf-8"), img), encoding="utf-8")


# ---------- AI 티 다듬기 (im-not-ai 규칙) ----------
def helper_model(site):
    """글 본문 말고 보조 작업(윤문, 카드 검수, 스레드 고치기)에 쓰는 모델: 본문 모델의 절반 값"""
    return (site.get("llm") or {}).get("helper_model", "claude-sonnet-5-5")


def humanize(site, md):
    if not md or not (site.get("monetization") or {}).get("humanize", True) or os.environ.get("MOCK_LLM"):
        return md
    import korean
    rules = (korean.rules(9000) + "\n\n" + (skills.text("humanize-korean", 7000) or "")).strip() or (ROOT / "tools/humanize/quick-rules.md").read_text(encoding="utf-8")[:14000]
    res = llm.ask_json(
        "당신은 한국어 윤문가입니다. 사실·숫자·고유명사·링크·[[...]] 표시·표·제목 구조는 그대로 두고 AI 티가 나는 문장만 고칩니다. 출력은 JSON 한 덩어리.",
        "아래 규칙으로 블로그 글에서 AI 티가 나는 문장만 찾아 고쳐 주세요. 고칠 게 없으면 빈 목록. 후킹(첫 문단의 강한 말)은 살리세요.\n"
        "비용 절약을 위해 전체 글을 다시 쓰지 말고, 바꿀 문장만 원문 그대로(from)와 고친 문장(to)으로 주세요. 최대 25개.\n\n[규칙]\n" + rules
        + '\n\n[글]\n' + md + '\n\n출력: {"edits": [{"from": "원문 문장 그대로", "to": "고친 문장"}]}',
        model=helper_model(site), web_search=False, mock_name="humanize")
    new = md
    if res.get("article_md"):
        new = res["article_md"]
    for e in (res.get("edits") or [])[:25]:
        f, t = (e.get("from") or "").strip(), (e.get("to") or "").strip()
        if f and t and new.count(f) == 1:
            new = new.replace(f, t)
    keep = re.findall(r"\[\[[^\]]+\]\]|https?://[^\s)]+|\d[\d,.]*", md)
    lost = [k for k in set(keep) if k not in new]
    ratio = 1 - difflib.SequenceMatcher(None, md, new).ratio()
    if lost or ratio > 0.35:
        log(f"  AI 티 다듬기 취소 (바뀐 비율 {ratio:.0%}, 빠진 표시·숫자 {len(lost)}개)")
        new = md
    else:
        log(f"  AI 티 다듬기 완료 (바뀐 비율 {ratio:.0%})")
    new, sc = korean.polish_md(new, helper_model(site))  # 측정기(18패턴·맞춤법)로 한 번 더, 걸린 자리만
    site["_korean_scan"] = {"grade": sc["grade"], "score": sc["score"], "left": sc["spots"][:5]}
    return new


# ---------- 실행 ----------
def usage_cost(prev=None):
    """이번 실행에서 쓴 Claude 토큰·웹 검색·사진 수와 추정 비용. 다시 만들기를 하면 누적해요."""
    pr = load_json(ROOT / "engine/prices.json", {})
    c = {"claude": {}, "images": {}, "usd": 0.0}
    for m, u in llm.USAGE.items():
        p = (pr.get("claude") or {}).get(m) or (pr.get("claude") or {}).get("default") or {}
        usd = u["input_tokens"] / 1e6 * p.get("input_per_m", 0) + u["output_tokens"] / 1e6 * p.get("output_per_m", 0) \
            + u["web_searches"] / 1000 * pr.get("web_search_per_1000", 0)
        c["claude"][m] = {**u, "usd": round(usd, 4)}
        c["usd"] += usd
    for m, n in imagegen.IMAGES.items():
        each = (pr.get("image_per_each") or {}).get(m, (pr.get("image_per_each") or {}).get("default", 0))
        c["images"][m] = {"count": n, "usd": round(n * each, 4)}
        c["usd"] += n * each
    # 청구처별: Claude 는 달러, Google AI Studio 는 원화 (캐시 할인까지 반영한 장부 기준. 다시 만들면 누적)
    import usage
    sp, old = usage.split(), prev_split(prev, pr)
    c["claude_usd"] = round(sp["claude_usd"] + old["claude_usd"], 4)
    c["google_usd"] = round(sp["google_usd"] + old["google_usd"], 4)
    c["other_usd"] = round(sp["other_usd"] + old["other_usd"], 4)
    c["google_krw"] = int(round(c["google_usd"] * pr.get("usd_krw", 1400)))
    if prev and prev.get("total_usd"):
        c["previous_usd"] = round(prev["total_usd"], 4)
    total = c["usd"] + c.get("previous_usd", 0)
    c["usd"] = round(c["usd"], 4)
    c["total_usd"] = round(total, 4)
    c["total_krw"] = int(round(total * pr.get("usd_krw", 1400), -1))
    c["note"] = "추정치 (engine/prices.json 단가 기준). 실제 청구액은 Anthropic 콘솔·Google 결제 화면 기준"
    log(f"  비용 추정(누적): {usage.line(c)}")
    return c


def prev_split(prev, pr=None):
    """예전 비용 기록을 청구처별로 나눠요. 나눠 적기 전(2026-11-23 이전) 기록은 모델 이름으로 갈라요"""
    out = {"claude_usd": 0.0, "google_usd": 0.0, "other_usd": 0.0}
    if not prev:
        return out
    if "claude_usd" in prev:
        return {k: prev.get(k, 0) or 0 for k in out}
    out["claude_usd"] = sum((u.get("usd") or 0) for u in (prev.get("claude") or {}).values())
    for m, u in (prev.get("images") or {}).items():
        out["google_usd" if m.startswith("gemini") else "other_usd"] += u.get("usd") or 0
    rest = (prev.get("previous_usd") or 0)  # 그 전 실행분은 합계만 남아 있어요 → Claude 쪽으로 (대부분 Claude 비용)
    out["claude_usd"] += rest
    return out

def season_candidates(site, n=8):
    """계절 달력 + 구글 트렌드로 주제 후보를 만들고 네이버 월간 검색 수로 순위를 매겨요 (건강 블로그처럼 시기에 따라 검색이 바뀌는 사이트)."""
    import trends
    now = now_kst()
    cal = load_json(SITES / site["id"] / "season.json", {})
    nxt = (now.month % 12) + 1
    hints = cal.get(str(now.month), []) + ([f"(다음 달) {x}" for x in cal.get(str(nxt), [])] if now.day >= 20 else [])
    tr = trends.google_trends()
    tr_txt = "\n".join(f"- {t['keyword']} (검색 {t['traffic_label']})" for t in tr[:25])
    cats = (site.get("blog") or {}).get("categories") or []
    prompt = "\n\n".join([
        f"[사이트]\n{site_profile(site)}", f"[오늘] {now:%Y-%m-%d (%a)}",
        "[이 시기 건강 주제 힌트 — 사실이 아니라 후보]\n" + "\n".join(f"- {h}" for h in hints),
        "[구글 트렌드 한국 실시간 인기 검색어 — 건강과 관련 있는 것만 참고]\n" + (tr_txt or "(못 읽음)"),
        trends.naver_trends_block(site["id"]),
        rank_feedback(site["id"])[0],
        "[최근에 쓴 제목 — 겹치지 않게]\n" + "\n".join([x["title"] for x in published_posts(site["id"])][-60:] or ["(없음)"]),
        "[승인 대기 중인 글 주제]\n" + "\n".join(pending_topics(site["id"]) or ["(없음)"]),
        f"이 블로그에 쓸 주제 후보 {n}개를 골라 주세요. 지금 시기에 사람들이 실제로 검색할 만한 것, 최근 제목과 겹치지 않는 것. "
        f"카테고리는 {' / '.join(cats)} 중 하나이고 셋이 고르게 섞이게 해요. 계절 건강만 몰리지 않게 건강 루틴·증상 관리도 2개 이상. "
        + (f"중요: 병 이름 증상(독감증상, 변비증상)처럼 큰 검색어는 병원과 큰 사이트가 차지해서 우리 글이 안 보여요. 지금까지 구글에서 클릭이 난 글은 '석류씨앗 먹어도 되나요', '대봉감 하루 섭취량'처럼 음식이나 생활 습관을 묻는 좁은 질문이에요. "
         f"후보 {n}개 중 {n - 2}개 이상은 '먹어도 되나요, 하루 몇 개, 언제, 매일 해도 되나요' 같은 질문 하나에 답하는 주제로, 월 검색 {site['keyword_cap']:,}회 이하일 만한 말로 골라요. " if site.get("keyword_cap") else "")
        + "keyword 는 네이버에서 사람들이 실제로 치는 검색어(띄어쓰기 없이 " + ("2~16자, 예: 석류씨먹어도되나요, 대봉감하루섭취량" if site.get("keyword_cap") else "2~12자, 예: 독감예방접종, 수면부족증상") + "). "
        'JSON: {"ideas": [{"title": "제목안(핵심 키워드 앞쪽, 과장 없이 사실만)", "keyword": "네이버 검색어", "category": "카테고리", '
        '"trend_keyword": "관련 있는 구글 트렌드 검색어(없으면 빈 문자열)", "angle": "이 글이 답할 질문 한 줄"}]}'])
    res = llm.ask_json(SYSTEM, prompt, model="claude-haiku-5-5", web_search=False, max_tokens=3000, mock_name=f"{site['id']}_ideas")
    out = []
    try:  # 네이버 데이터랩: 최근 2주 검색 증가율 (계절 글은 '지금 오르는 중'이 핵심)
        import naver_datalab as dl
        sg = dl.search_growth([x.get("keyword") or "" for x in (res.get("ideas") or [])[:n]])
    except Exception as e:  # noqa: BLE001
        log(f"  데이터랩 건너뜀: {e}")
        dl, sg = None, {}
    for x in (res.get("ideas") or [])[:n]:
        nv = trends.naver_volume(x.get("keyword") or "")
        t = next((t for t in tr if x.get("trend_keyword") and t["keyword"] == x["trend_keyword"]), None)
        x["metrics"] = {"naver_month": nv, "trend": t["keyword"] if t else "", "trend_label": t["traffic_label"] if t else ""}
        x["why"] = (f"네이버 월간 검색 {nv:,}회" if nv else "네이버 검색 수 확인 못 함") + (f", 구글 검색 급증 '{t['keyword']}' {t['traffic_label']}" if t else "") + f", {now.month}월 시기 주제"
        g = sg.get(x.get("keyword") or "")
        x["metrics"]["naver_trend_2w"] = g
        if g is not None:
            x["why"] += f", 네이버 검색 최근 2주 {dl.label(g)}(데이터랩)"
        cap = site.get("keyword_cap")
        base = trends.winnable(nv, cap) + ((t["traffic"] if t else 0) if not cap else 0)  # cap 이 있으면 급상승 숫자로 큰 검색어가 앞서지 않게
        x["score"] = base * (1 + max(-0.5, min(1.0, (g or 0) / 100)))
        out.append(x)
    out.sort(key=lambda x: x["score"], reverse=True)
    return out


# SNS 글이 매번 같은 틀로 나오지 않게, 글마다 다른 형식·감정·마무리를 돌려 써요 (최근 글에 쓴 것은 피함)
THREADS_STYLES = {
    "퀴즈": "첫 줄이 맞히고 싶어지는 문제(OX, 둘 중 하나, 숫자 맞히기). 본문은 보기만 주고 답은 댓글에서 공개. 읽는 사람이 속으로 답을 고르고 확인하러 댓글을 열게.",
    "손해 경고": "돈·시간·하자를 날리는 아주 구체적인 한 장면(얼마, 몇 번, 무엇이 망가지는지). 겁주기가 아니라 '어 나도 저거 하려고 했는데' 싶은 순간을 잡아요.",
    "상식 뒤집기": "다들 맞다고 믿는 말 하나를 꺼내고 사실은 다르다는 걸 근거 하나로 툭 던져요. 왜 그런지는 댓글.",
    "공감 투덜": "이 문제를 겪는 사람이 속으로 하는 짜증이나 민망함을 그대로 한 줄로(예: 문 닫을 때마다 끼익). 가볍게 웃기게, 같은 편이 돼 주는 말투. 해결은 댓글.",
    "편 가르기": "A파 vs B파 하나만 골라 보라고 던지는 글. 양쪽 다 그럴듯하게, 실제로 사람들 의견이 갈리는 기준으로. 확인된 정답이 있으면 댓글에서.",
    "숫자 한 방": "놀라거나 '진짜?' 싶은 확인된 숫자 하나로 시작(값, 시간, 비율, 규격). 그 숫자가 나한테 왜 중요한지 한 줄.",
    "썰 한 장면": "기사·커뮤니티에서 실제로 화제가 된 사연이나 흔히 벌어지는 상황을 짧은 장면으로(누가, 어디서, 무엇을). 지어낸 경험담 금지. 결말이나 교훈은 댓글.",
    "자가 진단": "'이거 2개 이상이면 ○○' 식으로 스스로 체크해 보게 만드는 글. 항목은 본문에 짧게 2~3개, 해당되면 어떻게 하는지는 댓글.",
    "혼잣말 팁": "친구한테 지나가듯 툭 알려주는 꿀팁 한 줄 + 왜 아무도 안 알려줬나 싶은 이유. 힘 빼고 짧게.",
}
CARD_STYLES = {
    "퀴즈형": "표지는 문제, 다음 장들에서 보기·정답·이유. 마지막 장은 정답 맞힌 사람/틀린 사람 한마디.",
    "실수 바로잡기형": "표지 반전 → 왜 틀렸는지 → 방법마다 ✕/○ 한 장씩 → 한 줄 정리.",
    "모음형": "표지에 정확한 개수와 얻는 것 → 한 장에 하나.",
    "순서형": "표지에 완성 결과 → 전체 단계 수·시간 → 단계마다 한 장 → 결과.",
    "비교형": "표지 질문(A vs B) → 기준마다 한 장 → '이런 집은 A, 이런 집은 B'.",
    "자가진단형": "표지 '이거 해당되면' → 체크 항목 장 → 개수별 처방 → 행동 하나.",
    "오해와 진실형": "표지에 흔한 오해 한 줄 → 오해마다 진실 한 장씩 → 정리.",
}
ENDINGS = {
    "저장": "다음에 쓸 때 꺼내 보라고 저장을 권하는 마무리",
    "보내기": "이 고민 있는 친구·가족에게 보내 주라는 마무리(누구에게인지 구체적으로)",
    "의견": "사람들이 진짜 한마디 하고 싶어지는 구체적 질문으로 끝(반응 낚시 문구 금지)",
    "링크": "더 자세한 표·사진이 있는 곳으로 가 보게 하는 마무리(무엇이 더 있는지 구체적으로)",
    "한 줄 결론": "외워 둘 핵심 한 줄로 끝",
}


def _recent_sns(site_id, n=8):
    rows = []
    for d in post_dirs(site_id)[-n:]:
        p = load_json(d / "post.json", {})
        t, ig = p.get("threads") or {}, p.get("instagram") or {}
        rows.append({"style": t.get("style", ""), "framework": ig.get("framework", ""), "ending": (ig.get("ending") or ""),
                     "first": ((t.get("posts") or [""])[0].split("\n") or [""])[0][:60],
                     "close": ((t.get("posts") or [""])[0].strip().split("\n") or [""])[-1][:60],
                     "cap_first": (ig.get("caption") or "").split("\n")[0][:60],
                     "cap_close": [l for l in (ig.get("caption") or "").split("\n") if l.strip() and not l.startswith("#")][-1:]})
    return rows


def pick_sns_styles(site):
    import hashlib
    rec = _recent_sns(site["id"])
    seed = int(hashlib.md5(f"{site['id']}{now_kst():%Y%m%d%H}".encode()).hexdigest(), 16)
    def pick(options, used):
        free = [k for k in options if k not in used] or list(options)
        return free[seed % len(free)]
    styles = [k for k in THREADS_STYLES if k not in (("퀴즈", "편 가르기", "자가 진단", "혼잣말 팁") if quality.on(site) else ())]
    return {"threads": pick(styles, [r["style"] for r in rec[-4:]]),
            "cards": pick(CARD_STYLES, [r["framework"] for r in rec[-3:]]),
            "ending": pick(ENDINGS, [r["ending"] or ("링크" if "링크" in "".join(r["cap_close"]) else "저장" if "저장" in "".join(r["cap_close"]) else "")
                                     for r in rec[-3:]]), "recent": rec}


def sns_style_block(site, st):
    rec = st["recent"]
    lines = []
    if site.get("threads", {}).get("enabled"):
        lines.append(f"스레드 이번 형식: {st['threads']} — {THREADS_STYLES[st['threads']]}\n(threads.style 에 '{st['threads']}' 를 그대로 적어요)")
    if needs_cards(site):
        lines.append(f"인스타 카드 이번 구성: {st['cards']} — {CARD_STYLES[st['cards']]}\n(instagram.framework 에 '{st['cards']}')")
        lines.append(f"인스타 캡션 마무리: {ENDINGS[st['ending']]} (instagram.ending 에 '{st['ending']}'). 캡션 첫 줄과 마무리는 아래 최근 캡션과 다른 말로.")
    if not lines:
        return ""
    old = "\n".join(f"- 스레드 첫 줄 「{r['first']}」 / 끝 줄 「{r['close']}」 / 캡션 첫 줄 「{r['cap_first']}」 / 캡션 끝 「{(r['cap_close'] or [''])[0][:50]}」" for r in rec if r["first"] or r["cap_first"])
    return ("[SNS 글 다양성 — 사장님 지시: 매번 같은 틀이면 AI 글로 보여요]\n" + "\n".join(lines) + "\n"
            "공통: 읽는 사람이 지금 느끼는 감정(짜증, 민망함, 돈 아까움, 뿌듯함, 불안, 궁금함) 하나를 정해 그 마음에서 말을 걸어요. 정보 정리보다 '어 이거 내 얘기네'가 먼저. "
            "사람이 쓴 것처럼 문장 길이를 들쭉날쭉하게, 가끔 말줄임이나 짧은 감탄 한 마디(ㅋㅋ, 아 진짜, 헐)도 괜찮아요(과하지 않게, 사이트 말투 안에서). "
            "아래 최근 글의 첫 줄·끝 줄·마무리 문장과 구조가 겹치면 안 돼요. 특히 '댓글에 적어둘게/정리해 둘게', '저장해 두세요', '자세한 건 프로필 링크' 같은 말을 습관처럼 반복하지 말고, 이번 형식에 맞는 새 말로.\n"
            "[최근 SNS 글 — 이것과 다르게]\n" + (old or "(없음)"))


def keyword_pool(site, n_seeds=15, keep=12):
    """네이버 블로그 유입용 키워드 후보: 검색은 있는데(월 150회 이상) 글은 아직 적은 검색어를 골라요.
    1) 사이트 주제 안에서 사람들이 칠 만한 검색어 후보를 뽑고 2) 검색광고 키워드 도구로 실제 월간 검색 수와 연관 검색어를 받고
    3) 네이버 개발자센터 검색 API 키가 있으면 블로그 글 수까지 재서 '검색 수 ÷ 글 수'가 높은 것부터 줄 세워요."""
    import math
    import trends
    if str(ROOT / "tools") not in sys.path:  # 맨 뒤에 붙여요 (앞에 넣으면 tools/publish.py 가 engine/publish.py 를 가려요)
        sys.path.append(str(ROOT / "tools"))
    import keywords as kt
    if not os.environ.get("NAVER_AD_API_KEY") or os.environ.get("MOCK_LLM"):
        return []
    turn = (site.get("topic_mix") or {}).get(site.get("_mix_turn") or "", {}).get("guide", "")
    prompt = "\n\n".join(x for x in [
        f"[사이트]\n{site_profile(site)}", f"[오늘] {now_kst():%Y-%m-%d (%a)}",
        ("[이번 글 종류]\n" + turn) if turn else "",
        ("[검색어 크기] 이 블로그는 아직 큰 검색어에서 밀려요(2026-11-24 네이버 확인: 새 글 14편 중 3편만 노출). "
         "넓은 말(예: 도어락 교체) 대신 문제를 겪는 사람이 치는 구체적인 상황 검색어(예: 문고리 백셋 재는법, 방문경첩 나사 헛돌때, 도어락 구멍 안맞음)를 절반 이상 섞어 주세요. "
         "지금까지 2~3위에 오른 글은 모두 이런 상황형 검색어였어요.") if site.get("keyword_target") else "",
        trends.naver_trends_block(site["id"]),
        "[최근에 쓴 제목 — 겹치지 않게]\n" + "\n".join([x["title"] for x in published_posts(site["id"])][-40:] or ["(없음)"]),
        f"이 블로그 독자가 네이버에서 실제로 칠 만한 검색어 {n_seeds}개를 주세요. 지금 시기에 맞고 최근 제목과 겹치지 않게. "
        "너무 넓은 말(예: 인테리어, 집수리)도, 아무도 안 칠 긴 문장도 말고 2~3단어 짜리 구체적인 검색어로. 제품 이름, 문제 상황(예: 방문 안닫힘), 방법(예: 실리콘 쏘는법)을 섞어서. "
        'JSON: {"seeds": ["검색어", ...]}'] if x)
    try:
        seeds = [w for w in (llm.ask_json(SYSTEM, prompt, model="claude-haiku-5-5", web_search=False, max_tokens=1500).get("seeds") or []) if w][:n_seeds]
    except Exception as e:  # noqa: BLE001
        log(f"  키워드 후보 만들기 실패: {e}")
        return []
    pool = {}
    for i in range(0, len(seeds), kt.BATCH):
        chunk = [kt.norm(w) for w in seeds[i:i + kt.BATCH]]
        try:
            items = kt.ad_request(chunk, False)
        except Exception as e:  # noqa: BLE001
            log(f"  키워드 도구 실패: {e}")
            continue
        for it in items:
            k = kt.norm(it.get("relKeyword", ""))
            vol = kt.to_int(it.get("monthlyPcQcCnt", 0)) + kt.to_int(it.get("monthlyMobileQcCnt", 0))
            pool.setdefault(k, {"kw": k, "vol": vol, "seed": k in chunk})
        time.sleep(0.5)
    seed_norm = [kt.norm(w) for w in seeds]
    grams = {w[i:i + 2] for w in seed_norm for i in range(len(w) - 1)}
    def related(k):  # 연관 검색어는 후보 검색어와 두 글자 이상 겹칠 때만 (엉뚱한 연관어 빼기)
        return any(k[i:i + 2] in grams for i in range(len(k) - 1))
    lo, hi = (site.get("keyword_band") or [150, 30000])[:2]  # 사이트별로 노릴 월 검색 수 구간 (site.json keyword_band)
    band = [x for x in pool.values() if lo <= x["vol"] <= hi and (x["seed"] or related(x["kw"]))]
    band.sort(key=lambda x: (not x["seed"], -x["vol"]))
    band = band[:40]
    # 네이버 '검색 API'(블로그 글 수)는 API HUB 특약(2026-09-20)상 결과를 보여주는 용도만 돼요 → 기본은 쓰지 않음.
    # config/settings.json naver.search_api_analysis = true 로 켜야만 써요 (그때도 AI 프롬프트에는 넣지 않음)
    use_search_api = ((load_json(ROOT / "config/settings.json", {}) or {}).get("naver") or {}).get("search_api_analysis") is True
    for x in band:
        x["docs"] = None
        if use_search_api:
            try:
                x["docs"] = kt.blog_total(x["kw"], False)
            except Exception:  # noqa: BLE001
                pass
    # 네이버 데이터랩(약관상 분석 가능): 최근 2주 검색 증가율, 구매형이면 쇼핑 클릭 증가율
    try:
        import naver_datalab as dl
        sg = dl.search_growth([x["kw"] for x in band[:20]])
        buy = [x["kw"] for x in band[:20] if keyword_intent(x["kw"]) == "구매형" or site["id"] == "woodenjoy"]
        shg = dl.shop_growth(buy[:10]) if buy and site.get("coupang_shop_trend", site["id"] == "woodenjoy") else {}
    except Exception as e:  # noqa: BLE001
        log(f"  데이터랩 건너뜀: {e}")
        sg, shg = {}, {}
    for x in band:
        x["trend"], x["shop_trend"] = sg.get(x["kw"]), shg.get(x["kw"])
    if site.get("_mix_turn") == "buy":  # 구매 가이드: 상위 8개만 계절 최고 달 확인 (1개당 1회 호출)
        try:
            for x in band[:8]:
                x["season"] = dl.season_peak(x["kw"])
        except Exception:  # noqa: BLE001
            pass
    _rank_factor = rank_feedback(site["id"])[1]
    for x in band:
        d = x.get("docs")
        x["ratio"] = round(x["vol"] / d, 2) if d else None
        # 글 수를 알면 '검색 ÷ 글 수'가 핵심, 모르면 검색 수가 적당한(300~5천) 것을 앞으로
        # 글 수를 모르면 300~3천 회(새 블로그가 노려 볼 만한 크기)를 앞으로, 후보 검색어 자체에 가산
        tgt = site.get("keyword_target")
        if tgt:
            tgt = tgt * _rank_factor
        mid = 1 - abs(math.log10(x["vol"]) - math.log10(tgt or 1000))
        if tgt:  # 목표 크기가 정해진 사이트: 목표에 가까울수록 + 경쟁(검색÷글 수)이 낮을수록 + 문제 상황형(3단어 이상) 가산
            x["score"] = mid + (min(x["ratio"], 3) / 3 if x["ratio"] is not None else 0) + (0.3 if x["seed"] else 0) \
                + (0.2 if len(x["kw"]) >= 7 else 0)
        else:
            x["score"] = (math.log10(x["vol"]) * min(x["ratio"], 3) if x["ratio"] is not None else mid) + (0.3 if x["seed"] else 0)
        # 데이터랩: 지금 뜨는 검색어는 앞으로, 꺾이는 검색어는 뒤로 (최대 ±0.4)
        t = x.get("trend")
        if t is not None:
            x["score"] += max(-0.4, min(0.4, t / 100))
        st = x.get("shop_trend")
        if st is not None and st > 20:
            x["score"] += 0.15
        if site.get("_mix_turn") == "buy" and x.get("season"):  # 다음 달이 이번 달보다 더 찾는 품목 = 지금 쓰면 성수기에 상위
            se = x["season"]
            if (se.get("next_pct") or 0) >= (se.get("now_pct") or 0) and (se.get("now_pct") or 0) >= 40:
                x["score"] += 0.3
        if site.get("_mix_turn") == "buy":  # 구매 가이드 차례: 사기 직전 검색어(추천·비교·고르는 법)와 쇼핑 클릭 오르는 것을 크게 앞으로
            if keyword_intent(x["kw"]) == "구매형" or re.search(r"(고르는|종류|차이)", x["kw"]):
                x["score"] += 0.6
            if st is not None:
                x["score"] += max(-0.3, min(0.5, st / 100))
    band.sort(key=lambda x: -x["score"])
    out = band[:keep]
    for x in out:
        x["intent"] = keyword_intent(x["kw"])
    # (예전) 상위 후보의 네이버 블로그 상위 글 제목을 프롬프트에 넣었는데, 검색 API 결과를 AI 에 넣는 건 약관 위반이라 뺐어요 (2026-11-29)
    import naver_datalab as _dl
    log("  키워드 후보: " + ", ".join(f"{x['kw']}({x['vol']}" + (f", 검색 {_dl.label(x['trend'])}" if x.get("trend") is not None else "")
                                    + (f", 쇼핑 {_dl.label(x['shop_trend'])}" if x.get("shop_trend") is not None else "") + ")" for x in out))
    return out


REGIONS = ("서울 부산 대구 인천 광주 대전 울산 세종 경기 강원 충북 충남 전북 전남 경북 경남 제주 "
           "수원 성남 고양 용인 부천 안산 안양 남양주 화성 평택 의정부 시흥 파주 김포 광명 광주 군포 하남 오산 이천 양주 구리 안성 포천 의왕 여주 동두천 과천 "
           "일산 분당 판교 동탄 송도 청라 위례 강남 강동 강서 강북 관악 광진 구로 금천 노원 도봉 동대문 동작 마포 서대문 서초 성동 성북 송파 양천 영등포 용산 은평 종로 중랑 "
           "창원 천안 청주 전주 포항 김해 원주 춘천 아산 구미 진주 여수 순천 목포 경주 거제 양산 세종").split()


def keyword_intent(kw):
    """검색어 의도: 지역형(동네) / 구매형(바로 살 사람) / 정보형(사기 전·문제 해결)"""
    if any(kw.startswith(r) or (r + "역") in kw for r in REGIONS):
        return "지역형"
    if re.search(r"(추천|가격|구매|구입|최저가|배달|싼곳|파는곳|브랜드|후기|순위|비교|가성비|세트|할인|다이소|이케아|쿠팡)", kw):
        return "구매형"
    return "정보형"


def keyword_pool_block(pool):
    if not pool:
        return ""
    import naver_datalab as dl
    # 네이버 검색 API 결과(블로그 글 수·상위 글 제목)는 약관상 AI 에 넣지 않아요. 검색광고 키워드 도구 + 데이터랩 값만
    rows = "\n".join(f"- {x['kw']} [{x.get('intent', '')}]: 월 검색 {x['vol']:,}회"
                      + (f", 최근 2주 검색 {dl.label(x['trend'])}(데이터랩)" if x.get("trend") is not None else "")
                      + (f", 쇼핑 클릭 {dl.label(x['shop_trend'])}" if x.get("shop_trend") is not None else "")
                      + (f", 가장 많이 찾는 달 {x['season']['peak_month']}월(지금 최고치의 {x['season']['now_pct']}%)" if x.get("season") else "") for x in pool)
    return ("[이번 글 메인 키워드 후보 — 네이버 검색광고 키워드 도구 실제 값, 위에서부터 유리한 순]\n" + rows + "\n"
            "규칙: 이 중 하나를 keywords.main 으로 정하고 그 검색어로 찾는 사람의 궁금증에 답하는 글을 쓰세요. "
            "사이트 주제와 안 맞거나 최근 글과 겹치면 다음 후보로. 제목 앞쪽에 메인 키워드를 그대로(띄어쓰기는 자연스럽게). "
            "같은 목록의 관련 검색어 2~4개는 소제목에 하나씩 녹여 keywords.sub 에. 월 검색 100회 밑의 검색어는 메인으로 쓰지 마세요. "
            "why_this_topic 에 고른 키워드의 검색 수(와 데이터랩 증가율)를 그대로 적으세요. 검색이 오르는 중인 검색어는 지금 쓰면 유리해요. "
            "[구매형]은 바로 살 사람의 검색어(쿠팡 링크가 자연스러운 글), [정보형]은 사기 전·문제 해결 검색어(검색 유입·애드포스트용), [지역형]은 동네 검색어예요. 사이트 수익 구조에 맞는 쪽을 고르고, 최근 글이 한쪽으로 몰리지 않게 섞어요. "
            "")


def pick_topic(site):
    c = season_candidates(site)
    if not c:
        return None
    x = c[0]
    log(f"  주제 자동 선택: {x['title']} ({x['why']}) · 다른 후보: " + " | ".join(y["title"] for y in c[1:4]))
    return (f"{x['title']}\n카테고리: {x.get('category', '')}\n이 글이 답할 질문: {x.get('angle', '')}\n"
            f"고른 근거(why_this_topic 에 그대로 적기): {x['why']}")


def generate(site_id, topic=None, notes=None, out=None, view=None, photos=None):
    site = load_site(site_id)
    llm_cfg = site.get("llm", {})
    user_photos = sorted([f for f in (ROOT / photos).glob("*.jpg")])[:10] if photos else []
    if out and not user_photos and load_json(ROOT / out / "post.json", {}).get("real_photos"):  # 사진으로 쓴 글을 다시 만들 때
        user_photos = sorted((ROOT / out).glob("photo*.jpg"), key=lambda f: int(re.sub(r"\D", "", f.stem) or 0))
    if user_photos:
        site["_user_photos"] = len(user_photos)
        log(f"  사장님 사진 {len(user_photos)}장으로 글쓰기")
    if topic and not out:  # 글감 화면의 사장님 글감으로 바로 만든 경우 → 정기 글에서 또 쓰지 않게
        cur = load_json(SITES / site_id / "ideas.json", {}) or {}
        for x in cur.get("ideas", []):
            if x.get("mine") and not x.get("used_at") and x.get("title") == topic.split("\n")[0].strip():
                print(f"::used-topic::{site_id}::{x.get('request') or x['title']}", flush=True)
    if not topic and not out and not user_photos:
        q = next_user_topic(site_id)  # 사장님이 글감 화면에 넣어 둔 글감이 있으면 정기 글에 먼저 써요
        if q:
            topic = q["title"] + (f"\n이 글이 답할 질문: {q['angle']}" if q.get("angle") else "") + (f"\n사장님 원래 요청: {q['request']}" if q.get("request") else "") + \
                    ("\n조사해 둔 자료: " + "; ".join(f"{l['title']} {l['url']}" for l in q.get("links", [])[:6]) if q.get("links") else "")
            log(f"  사장님 글감으로 만들기: {q['title']}")
    if not topic and not out and site.get("topic_mix"):
        recent = [load_json(d / "post.json", {}).get("kind", "") for d in post_dirs(site_id)][-10:]
        rest = quality.weak(site, "kind") if quality.on(site) else []
        for k, v in site["topic_mix"].items():
            if k in rest:
                log(f"  '{v.get('label', k)}'은 네 편 넘게 성적이 없어 쉬어요")
                continue
            if k not in recent[-(int(v.get("every", 3)) - 1):]:
                site["_mix_turn"] = k
                log(f"  이번 글은 '{v.get('label', k)}' 차례")
                break
    if not topic and not out and not user_photos:
        rt = None if quality.plan_only(site) else rewrite_topic(site_id)  # 12/24 사장님: 지운 옛 글 주제를 지금 규칙으로 새로 써요
        if rt:
            topic = rt
    if not topic and not out and site.get("topic_picker") == "season_trend" and not quality.plan_only(site) and not os.environ.get("MOCK_LLM"):
        topic = pick_topic(site)
    if quality.plan_only(site) and not topic and not out and not user_photos and not os.environ.get("MOCK_LLM"):
        log(f"[{site['name']}] 사장님이 고른 주제가 없어서 이번 차례는 쉬어요 (일주일 표에서 고른 것만 써요)")
        print("::no-topic::", flush=True)
        return None, []
    site["_shape"] = (load_json((ROOT / out).resolve() / "post.json", {}) or {}).get("shape") if out else None
    site["_experiment"] = pick_experiment(site)
    if site["_experiment"]:
        log(f"  이번 글 실험: {site['_experiment']}")
    log(f"[{site['name']}] 글 만들기 시작 · 주제: {topic or '자동 선택'}")
    res = llm.ask_json(SYSTEM, build_prompt(site, topic, notes, view), model=llm_cfg.get("model"),
                       web_search=llm_cfg.get("web_search", True), mock_name=f"{site_id}_post", images=user_photos or None)
    d = (ROOT / out).resolve() if out else CONTENT / site_id / f"{now_kst():%Y-%m-%d}-{slugify(res.get('slug') or res['title'])}"
    if user_photos:
        import shutil
        d.mkdir(parents=True, exist_ok=True)
        alts = {int(x.get("id", 0)): x.get("alt", "") for x in res.get("photo_alts") or [] if str(x.get("id", "")).isdigit() or isinstance(x.get("id"), int)}
        for i, f in enumerate(user_photos, 1):
            if f.resolve() != (d / f"photo{i}.jpg").resolve():
                shutil.copy(f, d / f"photo{i}.jpg")
        res["photo_prompts"] = [{"id": i, "alt": alts.get(i, ""), "prompt": "", "real": True} for i in range(1, len(user_photos) + 1)]
        h = res.get("hero_photo")
        h = int(h) if str(h).isdigit() and 1 <= int(h) <= len(user_photos) else 1
        shutil.copy(d / f"photo{h}.jpg", d / "hero.jpg")
        if img_cfg(site)["hero"].get("thumb_text") and res.get("thumb_text"):
            make_thumb(d, res["thumb_text"])
        res["real_photos"] = [f"photo{i}.jpg" for i in range(1, len(user_photos) + 1)] + ["hero.jpg", "hero_raw.jpg"]
    prev_cost = load_json(d / "post.json", {}).get("cost") if out else None
    res["article_md"] = expand_cp(site, res.get("article_md"))
    import judge  # 12/12 독립 채점관: 제목·스레드 첫 줄을 다른 모델이 외부 기준으로 다시 채점
    res = judge.judge(site, res)
    issues = []
    for attempt in range(3):
        th = (res.get("threads") or {}).get("posts") if isinstance(res.get("threads"), dict) else None
        if th and isinstance(th[0], str):
            th[0] = checks.split_first_line(checks.drop_score(th[0]))  # 12/24 첫 줄이 길면 줄만 나눠요
        make_images(site, res, d)
        post = write_post(site, res, d, topic)
        card_issues = render_cards(site, d) if needs_cards(site) else []
        if needs_cards(site) and not card_issues:
            card_issues = review_cards(site, d, res)
        issues = checks.check(site, post, res.get("article_md")) + [f"카드: {x}" for x in card_issues]
        if img_cfg(site)["hero"].get("provider") == "info" and not (d / "hero.jpg").exists() and not os.environ.get("MOCK_LLM"):
            issues.append("그림: 대표 그림(info_image)을 못 그렸어요 → kind, title, 칸 수와 글자 수를 형식에 맞게")
        cp_urls = {i["url"] for i in coupang_items(site)}
        for u in re.findall(r"https?://link\.coupang\.com/\S+?(?=[)\s])", res.get("article_md") or ""):
            if u not in cp_urls:
                issues.append(f"블로그: 등록되지 않은 쿠팡 링크 {u[:40]}")
        import coupang as _cpg  # 12/14: 엉뚱한 상품(로션, 화장지, 건전지)이 걸린 글 3편 발견 → 발행 전에 막아요
        by_url = {i["url"]: i for i in coupang_items(site)}
        names = {}
        for nm, u in re.findall(r"\[([^\]]+)\]\((https?://link\.coupang\.com/[^)\s]+)\)", res.get("article_md") or ""):
            it = by_url.get(u) or {}
            if it.get("picked") and not _cpg.relevant(it["picked"], it.get("search") or it.get("name") or ""):
                issues.append(f"블로그: 쿠팡 링크 상품이 안 맞아요 ({it.get('name')} → 실제 {it['picked'][:30]}) → 그 링크를 빼기")
            m = re.search(r"itemId=(\d+)", u)
            key = m.group(1) if m else u
            base = re.sub(r"\s*가격, 후기 보기$", "", nm)
            if key in names and names[key] != base:
                issues.append(f"블로그: 다른 상품({names[key]}, {base})에 같은 쿠팡 링크 → 하나를 빼기")
            names.setdefault(key, base)
        for k in re.findall(r"\(cp:([^)\s]+)\)", res.get("article_md") or ""):
            issues.append(f"블로그: 목록에 없는 쿠팡 키 cp:{k} → 쿠팡 목록에 있는 키만 쓰거나 그 링크를 빼기")
        # 12/9 숫자 출처 대조 (claude-blog factcheck 방식): 통계 숫자가 출처 페이지에 실제로 있는지 열어 봐요
        if res.get("article_md") and not os.environ.get("MOCK_LLM"):
            import sources as _src
            urls = [x.get("url") for x in res.get("sources") or [] if isinstance(x, dict)] + _src.LINK_URL.findall(res["article_md"])
            try:
                fc = _src.factcheck(res["article_md"], urls)
            except Exception as e:  # noqa: BLE001
                fc = {"checked": 0, "missing": [], "error": str(e)[:80]}
            _FACTCHECK.update(fc)
            for w in fc["missing"]:
                issues.append(f"블로그: 출처에서 못 찾은 숫자 '{w}' → 출처에 적힌 숫자로 고치거나, 그 숫자가 나온 출처를 sources 에 넣거나, 문장에서 빼기")
        if quality.on(site):
            issues += quality.rule_issues(site, post, res.get("article_md"))
            if not issues:  # 다른 점검을 다 넘은 글만 처음 읽는 사람 점검 (비용 절약)
                res["_id"] = post.get("id")
                rc = quality.reader_check(site, res, res.get("article_md"))
                small = [x for x in rc if x.startswith(quality.MINOR)]
                if attempt > 0 or all("점검을 못 했어요" in x for x in rc):  # 한 번 고친 뒤에는 큰 것만 막아요
                    if small:
                        log("  남은 작은 지적(올리는 데 문제없음):\n   - " + "\n   - ".join(small))
                    rc = [x for x in rc if x not in small]
                issues += [x.removeprefix(quality.MINOR) for x in rc]
        if quality.on(site) and attempt == 0 and not topic and len([u for u in res.get("serp_small") or [] if str(u).startswith("http")]) < 2:
            log("  ::warning::첫 화면에 작은 블로그가 2개 안 보이는 검색어예요 (기록만 남겨요)")  # 고치기 단계는 웹 검색이 없어 주소를 지어낼 수 있어 막지 않아요
        if not issues:
            break
        log("  점검에 걸림 → 고치기:\n   - " + "\n   - ".join(issues))
        record_check_failures(site["id"], issues)
        if attempt == 2 or os.environ.get("MOCK_LLM"):
            break
        # 비용 절약: 걸린 항목(최상위 키)만 다시 받아서 합쳐요 (전체를 다시 쓰지 않음)
        need = sorted({"info_image" if x.startswith("그림") else "cards" if x.startswith("카드") else "instagram" if x.startswith("인스타") else
                       "threads" if x.startswith("스레드") else "article_md" for x in issues})
        if quality.on(site) and any(x.startswith("제목") for x in issues):
            need = sorted(set(need) | {"title"})
            if all(x.startswith(("제목", "스레드", "인스타", "카드", "겹침")) for x in issues):
                need = [k for k in need if k != "article_md"]
        if quality.on(site) and any(x.startswith("겹침") for x in issues):
            break  # 이미 답한 질문은 고쳐 쓰는 것으로 풀리지 않아요 → 점검 실패로 남겨요
        if any("own_thing" in x for x in issues):
            need.append("own_thing")
        if any("결론" in x for x in issues):
            need.append("conclusion")
        if any("출처(sources)" in x or "출처에서 못 찾은 숫자" in x for x in issues):
            need.append("sources")
        if any("쿠팡 링크가 없어요" in x for x in issues):
            need.append("coupang_wish")  # 링크는 프로그램이 넣어요: 상품 이름·검색어·넣을 문장(after)만 받기
        part = {k: res.get(k) for k in need}
        if "article_md" in need:
            part["meta_description"] = res.get("meta_description")
        # 12/24: 카드, 캡션이 블로그 글과 어긋난다는 실패(체크 개수, 단계 수, 글에 없는 내용)가 10건 넘게 남았어요.
        # 고칠 때 글을 안 보여 줘서 생긴 일 → 글은 고치지 말라는 조건으로 같이 보여 줘요
        ref = ""
        if "article_md" not in need and res.get("article_md") and any(x.startswith(("카드", "인스타")) for x in issues):
            ref = "\n\n[참고: 블로그 글 원문, 고치지 말고 카드와 캡션을 이 글에 맞추기]\n" + res["article_md"][:9000]
        fix = llm.ask_json(SYSTEM, "점검에 걸린 부분만 고쳐 주세요. 사실과 후킹은 유지하세요. "
                           f"출력은 이 키들만 담은 JSON 한 덩어리: {list(part.keys())}\n\n"
                           f"[점검 결과]\n- " + "\n- ".join(issues) + "\n\n[고칠 부분]\n" + json.dumps(part, ensure_ascii=False) + ref,
                           model=llm_cfg.get("model"), web_search=False, mock_name=f"{site_id}_post")
        res = {**res, **{k: v for k, v in fix.items() if k in part and v}}
    if res.get("article_md") and not os.environ.get("MOCK_LLM"):
        import importlib.util as _iu  # engine/publish.py 를 경로로 콕 집어 불러요 (tools/publish.py 와 이름이 같아서)
        _spec = _iu.spec_from_file_location("engine_publish", Path(__file__).resolve().parent / "publish.py")
        _pub = _iu.module_from_spec(_spec)
        _spec.loader.exec_module(_pub)
        miss = _pub.missing_images(site, d, load_json(d / "post.json"), res["article_md"])
        if miss:  # 한 번 더 만들어 보고, 그래도 없으면 점검 실패로 (이미지 없는 글이 승인되지 않게)
            make_images(site, res, d)
            miss = _pub.missing_images(site, d, load_json(d / "post.json"), res["article_md"])
            if miss:
                issues.append(f"이미지: {', '.join(miss)} 를 못 만들었어요 (이미지 크레딧·오류 확인. 올릴 때 한 번 더 만들어요)")
    if res.get("article_md") and not os.environ.get("MOCK_LLM"):
        import sources
        md2, dead = sources.verify_article((d / "article.md").read_text(encoding="utf-8"))
        if dead:
            log(f"  열리지 않는 출처·링크 {len(dead)}개 뺌: " + ", ".join(dead[:5]))
            (d / "article.md").write_text(md2, encoding="utf-8")
            res["article_md"] = md2
            p_ = load_json(d / "post.json")
            p_["sources"] = [x for x in p_.get("sources", []) if x.get("url") not in dead]
            p_["dead_links_removed"] = dead
            save_json(d / "post.json", p_)
    if not issues and res.get("article_md"):
        new = humanize(site, res["article_md"])
        if new != res["article_md"] and not checks.check(site, load_json(d / "post.json"), new):
            (d / "article.md").write_text(new, encoding="utf-8")
    post = load_json(d / "post.json")
    if not issues and not os.environ.get("MOCK_LLM"):
        import korean
        try:
            sns = korean.polish_sns(site, post, helper_model(site), th_problems)
            post["korean_check"] = {"blog": site.pop("_korean_scan", None), "sns": sns}
        except Exception as e:  # noqa: BLE001
            log(f"  SNS AI 티 점검 건너뜀: {e}")
    if _FACTCHECK:
        post["factcheck"] = {**_FACTCHECK, "at": now_kst().isoformat(timespec="minutes")}
        _FACTCHECK.clear()
    post["checks"] = {"ok": not issues, "issues": issues, "at": now_kst().isoformat(timespec="minutes")}
    if _CHECK_HIST:
        post["check_history"] = (post.get("check_history") or []) + _CHECK_HIST[:]
        _CHECK_HIST.clear()
    if view:
        post["opinion"] = view
    post["cost"] = usage_cost(prev_cost)
    save_json(d / "post.json", post)
    preview_html(site, post, d)
    log(f"완료: {d.relative_to(ROOT)} · 점검 {'통과' if not issues else '실패 ' + str(len(issues)) + '건'}")
    print(f"::set-output-dir::{d.relative_to(ROOT)}")
    return d, issues


def next_user_topic(site_id, mark=True):
    """글감 화면에서 사장님이 넣은 '내 글감' 중 아직 안 쓴 것 (오래된 것부터). 정치 블로그는 견해가 필요해서 자동으로 쓰지 않아요"""
    site = load_site(site_id)
    if site.get("opinion"):
        return None
    f = SITES / site_id / "ideas.json"
    cur = load_json(f, {}) or {}
    mine = [x for x in cur.get("ideas", []) if x.get("mine") and not x.get("used_at") and x.get("queued", True)]
    if not mine:
        return None
    x = mine[-1]
    if mark and not os.environ.get("MOCK_LLM"):
        print(f"::used-topic::{site_id}::{x.get('request') or x['title']}", flush=True)
    return x


SEASON_MONTHS = {"spring": (2, 3, 4, 5), "summer": (5, 6, 7, 8), "autumn": (8, 9, 10, 11), "winter": (11, 12, 1, 2)}


def rewrite_topic(site_id, mark=True):
    """12/24 사장님: forsmartlife 옛 글(3~5월, 애드센스 거절 원인)을 지우고 그 주제로 새로 써요.
    sites/<id>/rewrite_topics.json 의 안 쓴 주제 중 지금 계절에 맞는 것(any 포함)을, 최근 글 두 편에 한 편꼴로.
    옛 제목은 그대로 쓰지 않고 주제로만 넘겨요."""
    f = SITES / site_id / "rewrite_topics.json"
    cur = load_json(f, {}) or {}
    todo = [x for x in cur.get("topics", []) if not x.get("used_at") and now_kst().month in SEASON_MONTHS.get(x.get("season"), range(1, 13))]
    if not todo:
        return None
    last = [load_json(d / "post.json", {}) for d in post_dirs(site_id)][-1:]
    if last and last[0].get("rewrite_of"):
        return None  # 바로 앞 글이 옛 주제였으면 이번엔 평소 주제
    x = todo[0]
    if mark and not os.environ.get("MOCK_LLM"):
        print(f"::used-topic::{site_id}::{x['topic']}", flush=True)
    log(f"  지운 옛 글 주제로 새로 쓰기: {x['topic']}")
    return (f"{x['topic']}\n(예전에 같은 주제로 쓴 글을 지웠어요. 그 제목과 구성을 따라 하지 말고, 지금 사람들이 실제로 검색하는 말로 제목을 새로 짓고 "
            f"지금 규칙대로 처음부터 새로 쓰세요. 주제가 너무 넓으면 사람들이 가장 많이 묻는 질문 하나로 좁혀요.)\nrewrite_of: {x['old_slug']}")


def mark_used(site_id, key):
    """워크플로가 main 에서 부르는 것: 정기 글에 쓴 사장님 글감 표시 (12/24 지운 옛 글 주제 목록도)"""
    rf = SITES / site_id / "rewrite_topics.json"
    if rf.exists():
        rc = load_json(rf, {}) or {}
        hit = False
        for x in rc.get("topics", []):
            if x.get("topic") == key and not x.get("used_at"):
                x["used_at"] = now_kst().isoformat(timespec="minutes")
                hit = True
        if hit:
            save_json(rf, rc)
    f = SITES / site_id / "ideas.json"
    cur = load_json(f, {}) or {}
    for x in cur.get("ideas", []):
        if x.get("mine") and (x.get("request") or x.get("title")) == key:
            x["used_at"] = now_kst().isoformat(timespec="minutes")
    save_json(f, cur)


def keep_mine(site_id, out):
    """새 추천 목록 앞에 아직 안 쓴 사장님 글감을 남겨요"""
    cur = load_json(SITES / site_id / "ideas.json", {}) or {}
    mine = [x for x in cur.get("ideas", []) if x.get("mine") and not x.get("used_at")]
    out["ideas"] = mine + [x for x in out.get("ideas", []) if not x.get("mine")]
    return out


def research_topic(site, topic):
    """사장님이 던진 글감을 웹 검색으로 조사해 글감 카드 하나로 만들어요 (정치 블로그: 다음 단계는 견해 쓰기)."""
    import sources
    import trends
    prompt = "\n\n".join([
        f"[사이트]\n{site_profile(site)}", f"[지금] {now_kst():%Y-%m-%d %H:%M}",
        f"[사장님이 정한 글감]\n{topic}",
        trends.naver_trends_block(site["id"]),
        ("웹 검색으로 이 글감과 관련된 최근 보도와 공식 자료(국회 의안정보, 정부 보도자료, 법령, 통계)를 찾아 정리해 주세요. "
         "사실은 찾은 자료에 있는 것만 쓰고 지어내지 마세요. 보도마다 다른 숫자는 '~에 따르면'으로. 한쪽 진영만 쓰는 이름은 피하거나 두 이름을 같이. "
         "글감이 너무 넓으면 지금 가장 많이 보도되는 쟁점 하나로 좁혀 주세요. 관련 보도를 찾지 못하면 facts 에 그렇게 적어요. "
         "자료는 최근 3개월 안의 것을 우선하고, 그보다 오래된 자료는 꼭 필요할 때만 쓰고 title 앞에 [2024]처럼 연도를 붙여요. "
         'JSON: {"title": "후킹 있는 제목안(사실만)", "keyword": "사람들이 실제로 치는 검색어(2~4단어)", "facts": "핵심 사실 3문장 이내(쉬운 말, 날짜 포함, 300자 이내)", '
         '"sides": "찬성/한쪽 입장 한 줄 / 반대/다른 쪽 입장 한 줄", "question": "사장님께 묻는 질문 한 줄(견해 쓰기 쉽게)", '
         '"links": [{"title": "기사·자료 제목(매체명 포함)", "url": "https://..."}] 3~6개}') if site.get("opinion") else
        ("웹 검색으로 이 사이트 독자가 이 글감으로 실제로 검색할 말과 궁금해할 질문을 찾고, 글에 쓸 만한 공식 자료·제조사 자료·믿을 만한 기사를 찾아요. "
         "사실은 찾은 자료에 있는 것만 쓰고 지어내지 마세요. 글감이 너무 넓으면 검색이 많은 구체적인 질문 하나로 좁혀요. "
         'JSON: {"title": "제목안(핵심 검색어 앞쪽, 후킹은 사실만)", "keyword": "사람들이 실제로 치는 검색어(2~4단어)", "angle": "이 글이 답할 질문 한 줄", '
         '"facts": "글에 쓸 핵심 정보 3문장 이내(300자 이내)", "links": [{"title": "자료 제목(기관·매체명 포함)", "url": "https://..."}] 3~6개}')])
    # 절약: 글감 찾기는 본문만큼 글솜씨가 필요 없어서 보조 모델(Sonnet, Opus의 절반 가격)로
    x = llm.ask_json(SYSTEM, prompt, model=site.get("llm", {}).get("helper_model", "claude-sonnet-5-5"), web_search=True, max_tokens=4000, mock_name=f"{site['id']}_ideas")
    x["links"] = [l for l in (x.get("links") or []) if l.get("url") and sources.alive(l["url"])][:6]
    n, _ = trends.count_24h(x.get("keyword") or topic) if site.get("opinion") else (0, [])
    nv = trends.naver_volume(x.get("keyword") or "")
    x["metrics"] = {"news_24h": n, "naver_month": nv}
    x["why"] = f"사장님 글감 · " + (f"{trends.source_name()} 24시간 기사 {n}{'+' if n >= 100 else ''}건" if site.get("opinion") else "조사 완료") + (f", 네이버 월간 검색 {nv:,}회" if nv else "")
    x["mine"], x["request"] = True, topic
    return x


def ideas(site_id, topic=None):
    site = load_site(site_id)
    if topic:
        x = research_topic(site, topic)
        cur = load_json(SITES / site_id / "ideas.json", {}) or {}
        cur["ideas"] = [x] + [i for i in cur.get("ideas", []) if i.get("request") != topic][:8]
        cur["updated"] = now_kst().isoformat(timespec="minutes")
        cur["cost"] = usage_cost()
        save_json(SITES / site_id / "ideas.json", cur)
        log(f"내 글감 조사 저장: {x.get('title')} ({x['why']}) · 자료 {len(x['links'])}개")
        return
    if site.get("topic_picker") == "season_trend":
        c = season_candidates(site, 10)
        save_json(SITES / site_id / "ideas.json", keep_mine(site_id, {"ideas": c[:6], "updated": now_kst().isoformat(timespec="minutes"),
                  "basis": "이달의 건강 주제 달력 + 구글 트렌드 한국 실시간 인기 검색어 + 네이버 월간 검색 수(검색광고 키워드 도구)", "cost": usage_cost()}))
        log("글감 저장: " + " | ".join(f"{x['title']} ({x['why']})" for x in c[:6]))
        return
    if site.get("opinion"):  # 정치처럼 사장님이 주제를 고르고 견해를 쓰는 사이트 → 숫자(검색 급증·기사 수)로 고르기
        import trends
        tr = trends.google_trends()
        pool = trends.news_pool()
        log(f"  구글 트렌드 {len(tr)}개, {trends.source_name()} 정치 헤드라인 {len(pool)}개")
        tr_txt = "\n".join(f"- {t['keyword']} (검색 {t['traffic_label']}) 관련 기사: " + " / ".join(n["title"] for n in t["news"]) for t in tr[:20])
        pool_txt = "\n".join(f"- {x['title']} :: {x['desc']}" for x in pool[:120])
        prompt = "\n\n".join([
            f"[사이트]\n{site_profile(site)}", f"[지금] {now_kst():%Y-%m-%d %H:%M}",
            "[최근 쓴 제목 — 겹치지 않게]\n" + "\n".join([x["title"] for x in published_posts(site_id)][-30:] or ["(없음)"]),
            "[구글 트렌드 한국 실시간 인기 검색어]\n" + (tr_txt or "(못 읽음)"),
            f"[{trends.source_name()} 최근 24시간 정치 헤드라인]\n" + (pool_txt or "(못 읽음)"),
            trends.naver_trends_block(site["id"]),
            "위 자료만 보고(웹 검색 없이) 지금 사람들이 가장 많이 보는 정치 이슈 후보 6개를 골라 주세요. 연예·스포츠·사건사고는 정치와 직접 관련 없으면 빼요. "
            "헤드라인이 여러 개 겹치는 이슈일수록 좋아요. 사실은 위 헤드라인에 있는 것만 쓰고 지어내지 마세요. "
            "한쪽 진영만 쓰는 이름은 피하거나 두 이름을 같이 써요. "
            "중요(2026-11-24 서치 콘솔 진단): 뉴스 제목 같은 글은 구글에서 언론사 기사에 밀려 노출이 거의 없어요(3개월 노출 55회). "
            "그래서 이슈마다 이 소식을 보고 사람들이 구글에 직접 치는 '설명형 검색어'를 함께 주세요. 기사 제목이 아니라 궁금한 것을 묻는 말이에요. "
            + (f"낱말 하나짜리 큰 검색어(예: 삼권분립 뜻, 종부세 기준)는 큰 사이트가 다 차지해서 우리 글이 안 보여요. 1순위와 다른 후보 모두 월 {site['keyword_cap']:,}회 이하일 만한 좁은 말(특정 절차, 특정 경우의 뜻, 기한, 금액)로 주세요. " if site.get("keyword_cap") else "") +
            "예: 생계급여 35% 발표 → '생계급여 조건', '생계급여 금액' / 정년 연장 논의 → '65세 정년 연장', '정년 연장 언제부터' / 특검법 통과 → '특검법 뜻', '특검법 내용'. "
            "2~4단어, 날짜·연도·인물 비방 없이, 사람들이 이 이슈와 상관없이도 꾸준히 찾는 말일수록 좋아요. "
            'JSON: {"ideas": [{"title": "후킹 있는 제목안(사실만, 설명형 검색어로 시작)", "keyword": "네이버 뉴스 검색어(2~3단어, 이 이슈 기사만 걸리게)", '
            '"search_query": "사람들이 구글에 치는 설명형 검색어 1순위", "search_alts": ["다른 설명형 검색어", "다른 설명형 검색어"], '
            '"trend_keyword": "관련 있는 구글 트렌드 검색어(없으면 빈 문자열)", "facts": "핵심 사실 2문장(쉬운 말)", '
            '"sides": "찬성 측 한 줄 / 반대 측 한 줄", "question": "사장님께 묻는 질문 한 줄(견해 쓰기 쉽게)"}]}'])
        res = llm.ask_json(SYSTEM, prompt, model=site.get("llm", {}).get("model"), web_search=False, mock_name=f"{site_id}_ideas", max_tokens=5000)
        ranked = []
        try:  # 네이버 최근 화제성: 데이터랩 일 단위 검색 지수 (최근 2일 vs 그 전 12일)
            import naver_datalab as _dl
            spikes = _dl.recent_spike([x.get("keyword", "") for x in (res.get("ideas") or [])[:6]])
        except Exception:  # noqa: BLE001
            spikes = {}
        for x in (res.get("ideas") or [])[:6]:
            n, top = trends.count_24h(x.get("keyword") or x.get("title", ""))
            t = next((t for t in tr if x.get("trend_keyword") and t["keyword"] == x["trend_keyword"]), None) or trends.trend_match(x.get("keyword", ""), tr)
            n6 = trends.count_6h(x.get("keyword") or x.get("title", "")) if n >= 100 else 0
            x["metrics"] = {"news_24h": n, "news_6h": n6, "news_capped": n >= 100, "trend": t["keyword"] if t else "", "trend_traffic": t["traffic"] if t else 0,
                            "trend_label": t["traffic_label"] if t else ""}
            nv = trends.naver_volume(x.get("keyword") or "")
            x["metrics"]["naver_month"] = nv
            sp = spikes.get(x.get("keyword", ""))
            if sp:
                x["metrics"].update({"naver_spike": sp["x"], "naver_spike_last": sp["last"]})
            # 설명형 검색어: 사람들이 실제로 치는 말인지 (네이버 월간 검색 수 + 구글 자동완성)
            sq, sq_nv, sug, in_sug = trends.search_demand([x.get("search_query", "")] + list(x.get("search_alts") or []), site.get("keyword_cap"))
            if sq:
                x["search_query"], x["google_suggest"] = sq, sug[:8]
                x["metrics"].update({"search_query": sq, "search_naver_month": sq_nv, "in_google_suggest": in_sug})
            x["links"] = top
            x["why"] = ((f"검색어 '{sq}' 네이버 월 {sq_nv:,}회" + (", 구글 자동완성에 있음" if in_sug else "") + " · ") if sq else "") + \
                f"{trends.source_name()} 24시간 기사 {n}{'+' if n >= 100 else ''}건" + (f" (최근 6시간 {n6}건)" if n >= 100 else "") + (f", 구글 검색 급증 '{t['keyword']}' {t['traffic_label']}" if t else "") + \
                (f" · 네이버 검색 최근 2일 {sp['x']}배 (데이터랩, {sp['last'][5:]}까지)" if sp else "")
            # 순위: 화제성(기사 수)만으로 고르면 검색에 안 걸려요 → 꾸준히 찾는 검색어가 있는 이슈를 앞으로
            cap = site.get("keyword_cap")
            if cap:  # 12/25 이길 만한 크기의 검색어가 있는 이슈를 앞으로 (큰 검색어는 가산 없음)
                demand = trends.winnable(sq_nv, cap) / cap * 200 + (60 if in_sug and (sq_nv or 0) <= cap else 0) if sq else 0
            else:
                demand = min(sq_nv or 0, 20000) / 50 + (60 if in_sug else 0) if sq else 0
            x["score"] = min(n, 100) + n6 / 2 + (t["traffic"] / 200 if t else 0) + demand + (min(sp["x"], 5) * 10 if sp else 0)
            ranked.append(x)
        ranked.sort(key=lambda x: x["score"], reverse=True)
        out = {"ideas": ranked[:3], "updated": now_kst().isoformat(timespec="minutes"),
               "basis": f"설명형 검색어의 검색 수요(네이버 월간 검색 수, 구글 자동완성) + {trends.source_name()} 최근 24시간 기사 수 + 네이버 데이터랩 최근 2일 검색 급증 + 구글 트렌드", "cost": usage_cost()}
        save_json(SITES / site_id / "ideas.json", keep_mine(site_id, out))
        log("이슈 후보 3개 저장: " + " | ".join(f"{x['title']} ({x['why']})" for x in out["ideas"]))
        return
    prompt = "\n\n".join([
        f"[사이트]\n{site_profile(site)}", f"[오늘] {now_kst():%Y-%m-%d}",
        "[최근 제목]\n" + "\n".join([x["title"] for x in published_posts(site_id)][-30:] or ["(없음)"]),
        "[검색량]\n" + (keyword_data(site) or "(자료 없음)"),
        __import__("trends").naver_trends_block(site_id),
        "웹 검색으로 지금 시기에 검색 수요가 있고 수익(애드센스·애드포스트 단가, 제휴)에도 유리한 주제를 확인해 글감 10개를 추천하세요. 최근 제목과 겹치지 않게. "
        'JSON: {"ideas": [{"title": "후킹 있는 제목안", "keyword": "핵심 키워드", "why": "근거(검색량/시기/이슈/수익성)", "angle": "다른 글과 다른 점"}]}'])
    res = llm.ask_json(SYSTEM, prompt, model=site.get("llm", {}).get("helper_model", "claude-sonnet-5-5"), web_search=True, mock_name=f"{site_id}_ideas")
    res["updated"] = now_kst().isoformat(timespec="minutes")
    save_json(SITES / site_id / "ideas.json", keep_mine(site_id, res))
    log(f"글감 {len(res.get('ideas', []))}개 저장 → sites/{site_id}/ideas.json")


def th_problems(posts, topic_tag=None):
    """반말·길이·AI 티·반응 낚시·주제 태그 점검"""
    out = []
    jon = sum(len(re.findall(r"(요|니다|세요)[.!?]?(\s|$)", t)) for t in posts)
    if jon:
        out.append(f"존댓말 문장 {jon}개 → 전부 반말로")
    if posts and len(posts[0]) > 200:
        out.append(f"본문 {len(posts[0])}자 → 200자 이내로 줄이기")
    return out + checks.threads_style(posts, topic_tag)


def rewrite_threads(site_id, dir_):
    """이미 만든 글의 스레드 문구만 새 규칙으로 다시 써요 (글·카드는 그대로)"""
    site = load_site(site_id)
    d = (ROOT / dir_).resolve()
    post = load_json(d / "post.json")
    md = (d / "article.md").read_text(encoding="utf-8") if (d / "article.md").exists() else ""
    exp = experiences(site) if "experiences" in globals() else ""
    guide = quality.threads_block(site) if quality.on(site) else THREADS_GUIDE + "\n" + THREADS_REACT + "\n" + skills.block("threads-kr") + "\n" + threads_hook_block(site)
    res = llm.ask_json(SYSTEM, guide + "\n[글 제목] " + post["title"] + "\n[운영자 경험]\n" + (exp or "(없음)")
                       + "\n[블로그 글]\n" + md[:9000] + '\n\n출력: {"hooks": ["첫 줄 후보1", "후보2", "후보3"], "posts": ["본문", "댓글", "대댓글 + {LINK}"], "topic_tag": "주제 태그 1개"}',
                       model=(site.get("llm") or {}).get("model"), web_search=False, mock_name="threads")
    posts = [x for x in (res.get("posts") or []) if x]
    hooks, tag = res.get("hooks") or [], res.get("topic_tag")
    bad = th_problems(posts, tag)
    if bad:
        res = llm.ask_json(SYSTEM, THREADS_GUIDE + "\n아래 스레드 글을 고쳐 주세요: " + " / ".join(bad) + "\n\n" + json.dumps({"posts": posts, "topic_tag": tag}, ensure_ascii=False)
                           + '\n\n출력: {"posts": [...], "topic_tag": "..."}', model=helper_model(site), web_search=False, mock_name="threads")
        posts = [x for x in (res.get("posts") or []) if x] or posts
        tag = res.get("topic_tag") or tag
    if len(posts) < 2:
        raise SystemExit("스레드 문구를 못 받았어요")
    if "{LINK}" not in posts[-1]:
        posts[-1] += "\n{LINK}"
    post["threads"] = {"posts": posts, "hooks": hooks, "topic_tag": tag}
    post.setdefault("cost", {})
    save_json(d / "post.json", post)
    log(f"스레드 다시 씀: {post['title']}\n  " + "\n  ---\n  ".join(posts))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("site")
    ap.add_argument("--topic")
    ap.add_argument("--notes")
    ap.add_argument("--view", help="편집자 견해(사장님 의견) — 이 견해를 바탕으로 글을 써요")
    ap.add_argument("--out")
    ap.add_argument("--ideas", action="store_true")
    ap.add_argument("--mark-used", help="정기 글에 쓴 사장님 글감 표시 (워크플로용)")
    ap.add_argument("--photos", help="사장님이 올린 사진 폴더 (uploads/...) — 사진으로 글쓰기")
    ap.add_argument("--threads", help="이 글 폴더의 스레드 문구만 다시 쓰기")
    ap.add_argument("--thumb", help="이 글 폴더의 대표사진+홈피드 썸네일만 다시 만들기 (--notes = 썸네일 문구, 줄바꿈은 \\n)")
    ap.add_argument("--opinion", help="이 글 폴더에 편집자 생각(--notes)을 붙이기")
    a = ap.parse_args()
    if a.mark_used:
        mark_used(a.site, a.mark_used)
    elif a.opinion:
        add_opinion(a.site, a.opinion, a.notes)
    elif a.thumb:
        remake_thumb(a.site, a.thumb, a.notes)
    elif a.threads:
        rewrite_threads(a.site, a.threads)
    elif a.ideas:
        ideas(a.site, a.topic)
    else:
        _, iss = generate(a.site, a.topic, a.notes, a.out, a.view, a.photos)
        sys.exit(1 if iss else 0)
