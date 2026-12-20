"""시시비비 기존 글 보강 (2026-12-20 애드센스 '가치가 별로 없는 콘텐츠' 거절 대응, 사장님 승인)

  python3 tools/sisibibi_upgrade.py <sisibibinote 폴더> <글폴더 이름 앞부분> ...
  → status/sisibibi_upgrade/<글폴더>.json 에 보강본 저장 (사이트 반영은 따로, 확인 후)

주소(slug), 날짜, 사진, 태그, 편집자 생각은 그대로 두고 본문과 결론, 설명, 출처만 새 형식으로 다시 써요.
"""
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
import llm  # noqa: E402
from common import load_site  # noqa: E402
from generate import SYSTEM  # noqa: E402

OUT = ROOT / "status/sisibibi_upgrade"


def split(raw):
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", raw, re.S)
    return yaml.safe_load(m.group(1)), m.group(2)


def one(site, folder):
    meta, body = split((folder / "post.md").read_text(encoding="utf-8"))
    opinion = ""
    m = re.search(r"^## 편집자 생각\s*\n(.*?)(?=^## |\Z)", body, re.S | re.M)
    if m:
        opinion = m.group(1).strip()
        body = body.replace(m.group(0), "")
    r = site["rules"]
    prompt = f"""[사이트] {site['name']} ({site['url']})
[글쓰기 원칙] {site['writing_guide']}

[할 일] 이미 공개된 아래 글을 같은 주소로 보강해요. 애드센스에서 '가치가 별로 없는 콘텐츠'로 거절돼서, 뉴스 요약이 아니라 몇 달 뒤 검색해서 와도 쓸모 있는 설명 글로 바꾸는 게 목적이에요.
- 제목은 그대로 두는 게 기본. 검색어가 앞에 있고 사실과 맞으면 그대로({meta['title']}). 이미 지난 일(예: '15일 표결설')이 제목에 있어 지금 보면 틀린 말이 되는 경우만 같은 검색어로 시작하게 고쳐요.
- 웹 검색으로 이 이슈의 그 뒤 진행 상황(표결 결과, 판결, 시행 여부 등)을 확인해 '12월 20일 기준'으로 반영해요. 확인 안 되면 쓰지 않아요.
- 중심 용어나 제도(제목의 'OO 뜻', 'OO 절차', 법안 이름)를 축으로, 이번 사건은 사례로.
- 구조: ## 질문형 소제목 3~4개(각 2~4문장, 핵심 합계 600~1,000자, {r.get('core_max_chars', 1200)}자 넘으면 안 됨) → ## 더 자세히 → 자료 나열식 {r['detail_guide']}
- 전체(핵심+더 자세히) {r['min_chars']:,}~{r['max_chars']:,}자. 표 1개 이상. 서술형 긴 문단 금지, 쉬운 말, 해요체. 첫 소제목 앞 도입 문단 없이 시작.
- 편집자 생각은 따로 보관하니 쓰지 마요. [[hero]], 참고 자료 목록, ### 관련 글 목록도 본문에 쓰지 않아요(사이트가 자동으로 붙여요). 출처는 sources 에만.
- 과거 사례는 연도, 사건, 결과가 확실한 것만. 숫자는 출처가 있는 것만.

[지금 글 정보]
제목: {meta['title']}
설명: {meta.get('description', '')}
한 줄 결론: {meta.get('conclusion', '')}
공개일: {meta.get('date')}
기존 출처: {json.dumps(meta.get('sources') or [], ensure_ascii=False)}

[지금 본문]
{body.strip()}

{os.environ.get("UPGRADE_NOTE", "")}
JSON 하나로만 답해요:
{{"title": "...", "description": "검색 결과 설명 80~110자, 앞 40자 안에 결론과 숫자", "conclusion": "한 줄 결론 70자 안팎(12월 20일 기준 최신 상황 반영)",
"term_def": "중심 용어 일반 정의 한 줄 60~100자, 사전처럼, 이번 뉴스 얘기 없이. 없으면 빈 문자열",
"article_md": "본문 마크다운", "sources": [{{"title": "...", "url": "실제로 열리는 주소"}}], "changes": "무엇을 바꿨는지 한 줄"}}"""
    res = llm.ask_json(SYSTEM, prompt, model=site["llm"]["model"], web_search=True, max_searches=8)
    res["_opinion"] = opinion
    res["_folder"] = folder.name
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{folder.name}.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    n = len(re.sub(r"\s+", " ", re.sub(r"[#|*>\-]", "", res.get("article_md", ""))))
    print(f"완료 {folder.name[:40]} {n}자 | {res.get('changes', '')[:80]}", flush=True)


def main():
    repo = Path(sys.argv[1])
    site = load_site("sisibibi")
    folders = [f for p in sys.argv[2:] for f in sorted((repo / "posts").glob(p + "*"))]
    print(f"{len(folders)}편 보강 시작", flush=True)
    def safe(f):
        try:
            one(site, f)
        except Exception as e:  # noqa: BLE001
            print("실패", f.name, e, flush=True)
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(safe, folders))


if __name__ == "__main__":
    main()
