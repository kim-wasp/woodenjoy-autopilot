# 1/2: 충전이 잡히는지 다시 확인, 원래 오류 문구 보기 (몇 토큰, 아무것도 안 올려요)
cd engine && python3 - <<'P'
import llm, logging
try:
    r = llm.ask_json("JSON만 출력해.", '{"ok": true} 를 그대로 출력해', model="claude-haiku-5-5", web_search=False, max_tokens=200, mock_name="probe")
    print("RESULT ok", r)
except Exception as e:
    c = e
    while c:
        print("RESULT", type(c).__name__, str(c)[:400]); c = c.__cause__ or c.__context__
P
