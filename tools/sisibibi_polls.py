"""시시비비 독자 투표 붙이기 (2026-12-20 사장님 승인, 한 번 실행)

  python3 tools/sisibibi_polls.py <sisibibinote 폴더>

1) static/js/poll-config.js: Supabase 주소 + 공개용 anon 키(커먼센스 사이트에 이미 공개된 키, role=anon 인지 확인 후)
2) 목록에 보이는 글(숨김, canonical 제외) 중 투표가 없는 글: Haiku 로 찬반 문장 → 카드 만들기 → 글 정보에 poll_id, poll_statement
3) 콘텐츠 스튜디오 쪽 post.json 에도 같은 값 (다음 글 쓸 때 투표 결과를 인용하려고)
"""
import base64
import json
import re
import sys
from pathlib import Path

import requests
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
import llm  # noqa: E402
import polls  # noqa: E402
from common import load_site, save_json, secret, supabase_base  # noqa: E402


def anon_key():
    h = requests.get("https://myinfobay.com/", timeout=30).text
    for u in set(re.findall(r'/_next/static/chunks/[^"]+\.js', h)):
        t = requests.get("https://myinfobay.com" + u, timeout=30).text
        for k in set(re.findall(r"eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{10,}", t)):
            pay = k.split(".")[1]
            try:
                role = json.loads(base64.urlsafe_b64decode(pay + "=" * (-len(pay) % 4))).get("role")
            except Exception:  # noqa: BLE001
                continue
            if role == "anon":
                return k
    raise SystemExit("공개용 anon 키를 못 찾았어요")


def split(raw):
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", raw, re.S)
    return yaml.safe_load(m.group(1)), m.group(2)


def main():
    repo = Path(sys.argv[1])
    site = load_site("sisibibi")
    url = supabase_base(secret("SUPABASE_URL"))
    (repo / "static/js").mkdir(parents=True, exist_ok=True)
    (repo / "static/js/poll-config.js").write_text(
        f'/* 독자 투표 설정: 공개용(anon) 키예요. 커먼센스 사이트에도 공개돼 있고, 권한은 Supabase 보안 규칙이 막아요 */\n'
        f'window.SBB_POLL = {{ url: "{url}", key: "{anon_key()}" }};\n', encoding="utf-8")
    print("설정 파일 완료")
    todo = []
    for f in sorted((repo / "posts").glob("*/post.md")):
        meta, body = split(f.read_text(encoding="utf-8"))
        if meta.get("hidden") or meta.get("canonical") or meta.get("poll_id") or meta.get("draft"):
            continue
        todo.append((f, meta, body))
    print(f"투표 붙일 글 {len(todo)}편")
    if not todo:
        return
    lst = "\n".join(f"{i}. {m['title']} / 결론: {m.get('conclusion', '')}" for i, (_, m, _) in enumerate(todo))
    res = llm.ask_json(
        "당신은 정치 이슈 블로그 편집자예요. JSON 으로만 답해요.",
        "아래 글마다 독자 찬반 투표에 올릴 한 문장 주장을 만들어요. 25~45자, 글의 핵심 쟁점에서 사람들이 실제로 찬반이 갈리는 것, "
        "한쪽으로 기울지 않게, '…해야 한다' '…는 정당하다' '…가 맞다' 꼴, 찬성/반대로 답할 수 있게. 특정인 비방 금지.\n\n" + lst +
        '\n\n{"items": [{"i": 0, "statement": "..."}]}', model="claude-haiku-5-5", max_tokens=4000)
    st = {int(x["i"]): x["statement"] for x in res.get("items", []) if x.get("statement")}
    content = {}
    for pj in (ROOT / "content/sisibibi").glob("*/post.json"):
        d = json.loads(pj.read_text(encoding="utf-8"))
        u = (d.get("published") or {}).get("blog_url") or ""
        if u:
            content[u.rstrip("/").rsplit("/", 1)[-1]] = (pj, d)
    for i, (f, meta, body) in enumerate(todo):
        if i not in st:
            continue
        cid = polls.create(site, st[i])
        meta["poll_id"], meta["poll_statement"] = cid, st[i]
        f.write_text("---\n" + yaml.safe_dump(meta, allow_unicode=True, sort_keys=False) + "---\n" + body, encoding="utf-8")
        slug = meta.get("slug") or f.parent.name[11:]
        hit = content.get(slug)
        if hit:
            hit[1]["poll_id"], hit[1]["poll_statement"] = cid, st[i]
            save_json(hit[0], hit[1])
        print(f"{cid} {f.parent.name[:40]} | {st[i]}", flush=True)


if __name__ == "__main__":
    main()
