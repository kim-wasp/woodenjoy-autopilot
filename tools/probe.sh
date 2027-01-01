# 1/2: 충전이 잡히는지 확인 (모델마다 몇 토큰, 아무것도 안 올려요)
cd engine && python3 - <<'P'
import llm
for m in ("claude-haiku-5-5", "claude-opus-5-5"):
    try:
        print("RESULT", m, llm.ask_json("JSON만 출력해.", '{"ok": true} 를 그대로 출력해', model=m, web_search=False, max_tokens=200, mock_name="probe"))
    except Exception as e:
        print("RESULT", m, "실패", str(e)[:200])
P
