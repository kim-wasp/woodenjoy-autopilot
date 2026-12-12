"""프롬프트 크기 점검 (2026-12-12 사장님: 필요 없어진 정책·스킬은 정리해서 토큰·사용량 줄이기).

사이트마다 글 만들기 프롬프트를 [블록] 단위로 잘라 글자 수를 보여 줘요. Claude 호출 없음.
매달 '콘텐츠 새 스킬·방법 월간 조사' 예약 작업이 이걸 돌려 보고, 겹치거나 낡은 규칙을 지울 후보로 올려요.

사용: MOCK_LLM=1 python3 tools/prompt_audit.py
"""
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
os.environ.setdefault("MOCK_LLM", "1")
import generate  # noqa: E402
from common import load_site, site_ids  # noqa: E402


def main():
    total = 0
    for sid in site_ids():
        site = load_site(sid)
        if not site.get("enabled"):
            continue
        try:
            p = generate.build_prompt(site, "점검용 주제", None)
        except Exception as e:  # noqa: BLE001
            print(f"{sid}: 못 만듦 {e}")
            continue
        n = len(p) + len(generate.SYSTEM)
        total += n
        print(f"\n== {sid}: {n:,}자 (토큰 약 {n // 2:,})")
        blocks = re.split(r"\n\n(?=\[)", p)
        for b in sorted(blocks, key=len, reverse=True)[:10]:
            head = b.split("\n")[0][:70]
            dates = sorted(set(re.findall(r"20\d\d-\d\d-\d\d|1[0-2]/\d{1,2}", b)))
            print(f"  {len(b):6,}자  {head}" + (f"  (날짜 표시: {', '.join(dates[:4])})" if dates else ""))
    print(f"\n합계 {total:,}자. 글 하나 만들 때마다 이만큼 보내요 (고치기 단계마다 더).")


if __name__ == "__main__":
    main()
