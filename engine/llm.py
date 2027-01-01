"""Claude API 로 글을 써요 (공식 Messages API).

- 비밀키: ANTHROPIC_API_KEY
- 모델: 사이트 설정 llm.model (기본 claude-opus-5-5, 글 품질 우선)
- 웹 검색: llm.web_search 가 true 면 Claude 의 웹 검색 도구로 최신 자료를 먼저 찾아요
- 시험: MOCK_LLM=1 이면 API 를 부르지 않고 engine/mock/ 의 예시 답을 돌려줘요
"""
import json
import os
import re
import time
from pathlib import Path

import requests

from common import ROOT, log, secret

API = "https://api.anthropic.com/v1/messages"

# 이번 실행에서 쓴 양 (비용 추정용): 모델별 입력·출력 토큰, 웹 검색 횟수
USAGE = {}


CREDIT_TITLE = "Claude API 크레딧이 떨어졌어요"


def credit_alert():
    """1/2: 1월 1일 새벽부터 크레딧이 비어 스레드 글이 하루 종일 안 나갔는데 알림이 없었어요 → 휴대폰으로 20시간에 한 번만"""
    topic = (os.environ.get("NTFY_TOPIC") or "").strip()
    if not topic:
        return
    try:
        old = requests.get(f"https://ntfy.sh/{topic}/json?poll=1&since=20h", timeout=15).content.decode("utf-8", "replace")
        if CREDIT_TITLE in old or CREDIT_TITLE in old.encode().decode("unicode_escape", "ignore"):
            return
        requests.post("https://ntfy.sh/", timeout=15, data=json.dumps({
            "topic": topic, "title": CREDIT_TITLE, "priority": 4, "tags": ["warning"],
            "message": "새 글 만들기, 스레드 수다와 쿠팡 글, 자동 답글이 멈췄어요. 이미 승인한 글은 그대로 올라가요. 잔액과 다음 크레딧 날짜를 확인해 주세요.",
            "click": "https://platform.claude.com/settings/billing"}, ensure_ascii=False).encode("utf-8"))
    except Exception as e:  # noqa: BLE001
        log(f"  크레딧 알림 실패: {str(e)[:80]}")


def _add_usage(model, inp=0, out=0, searches=0):
    u = USAGE.setdefault(model, {"input_tokens": 0, "output_tokens": 0, "web_searches": 0, "calls": 0})
    u["input_tokens"] += inp
    u["output_tokens"] += out
    u["web_searches"] += searches
DEFAULT_MODEL = "claude-opus-5-5"


CITE_RE = re.compile(r"</?cite\b[^>]*>|</?antml:cite\b[^>]*>", re.I)


def clean_citations(o):
    """웹 검색 인용 표시(<cite index="..">…</cite>)가 글에 그대로 섞여 나가는 일이 있었어요 (2026-11-30, 5편).
    태그만 지우고 안의 문장은 남겨요. JSON 안의 모든 문자열에 적용."""
    if isinstance(o, str):
        return CITE_RE.sub("", o)
    if isinstance(o, list):
        return [clean_citations(x) for x in o]
    if isinstance(o, dict):
        return {k: clean_citations(v) for k, v in o.items()}
    return o


def _extract_json(text):
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    raw = m.group(1) if m else text[text.find("{"): text.rfind("}") + 1]
    return clean_citations(json.loads(raw, strict=False))  # 문자열 안 줄바꿈도 허용


def _stream(body, headers):
    """스트리밍으로 받아요 (긴 글도 시간 제한에 안 걸리게). 응답을 일반 응답 모양으로 다시 맞춰요."""
    t0 = time.time()
    r = requests.post(API, json={**body, "stream": True}, headers=headers, timeout=900, stream=True)
    if r.status_code >= 400:
        return r.status_code, r.text, None
    blocks, stop, err = {}, None, None
    inp = out = searches = 0
    parts = (0, 0, 0)
    for raw in r.iter_lines(decode_unicode=True):
        if not raw or not raw.startswith("data:"):
            continue
        ev = json.loads(raw[5:].strip())
        t = ev.get("type")
        if t == "message_start":
            u = (ev.get("message") or {}).get("usage") or {}
            inp = sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
            parts = (u.get("input_tokens") or 0, u.get("cache_creation_input_tokens") or 0, u.get("cache_read_input_tokens") or 0)
            out = u.get("output_tokens") or 0
        if t == "content_block_start":
            b = dict(ev["content_block"])
            if b.get("type") in ("tool_use", "server_tool_use"):
                b["_json"] = ""
            blocks[ev["index"]] = b
        elif t == "content_block_delta":
            b, d = blocks[ev["index"]], ev["delta"]
            if d["type"] == "text_delta":
                b["text"] = b.get("text", "") + d["text"]
            elif d["type"] == "input_json_delta":
                b["_json"] += d["partial_json"]
            elif d["type"] == "citations_delta":
                b.setdefault("citations", []).append(d["citation"])
        elif t == "message_delta":
            stop = ev["delta"].get("stop_reason") or stop
            u = ev.get("usage") or {}
            out = max(out, u.get("output_tokens") or 0)
            # 웹 검색 결과는 입력 토큰으로 청구돼요. 시작 때 숫자(message_start)에는 빠져 있고 끝(message_delta)에 최종값이 와요
            if any(k in u for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")):
                parts = tuple(max(a, u.get(k) or 0) for a, k in zip(parts, ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")))
                inp = max(inp, sum(parts))
            searches = max(searches, ((u.get("server_tool_use") or {}).get("web_search_requests")) or 0)
        elif t == "error":
            err = ev.get("error", {})
    _add_usage(body.get("model", "?"), inp, out, searches)
    USAGE[body.get("model", "?")]["calls"] += 1
    try:  # 사용량 장부 (사이트·작업·용도별로 나중에 합쳐 봐요)
        import usage
        usage.claude(body.get("model", "?"), parts[0], parts[1], parts[2], out, searches, time.time() - t0)
    except Exception:  # noqa: BLE001
        pass
    if err:
        code = 529 if err.get("type") == "overloaded_error" else 500
        return code, json.dumps(err, ensure_ascii=False), None
    content = []
    for i in sorted(blocks):
        b = blocks[i]
        if "_json" in b:
            js = b.pop("_json")
            b["input"] = json.loads(js) if js else {}
        content.append(b)
    return 200, "", {"content": content, "stop_reason": stop}



# ---------- 인증: GitHub Actions 안에서는 WIF(키 없이 단기 토큰), 아니면 API 키 ----------
# ID 값들은 비밀이 아니에요 (Console > Workload identity, 2026-11-22). 바꾸려면 환경변수로 덮어써요
WIF_IDS = {
    "federation_rule_id": os.environ.get("ANTHROPIC_FEDERATION_RULE_ID", "fdrl_01GTii2KMXRPhHmVGUNcEuRk"),
    "organization_id": os.environ.get("ANTHROPIC_ORGANIZATION_ID", "a5d12ba1-3a4b-4dbe-b5fe-aef1f0214ae8"),
    "service_account_id": os.environ.get("ANTHROPIC_SERVICE_ACCOUNT_ID", "svac_01NpdhqZ8YwJfVLpsDoQhRN7"),
    "workspace_id": os.environ.get("ANTHROPIC_WORKSPACE_ID", "wrkspc_01GBLPjJ8xke1225x5sAZeNL"),
}
_WIF = {"tok": None, "exp": 0, "off": False, "said": False}


def _wif_token():
    """GitHub 신원 토큰(5분짜리)을 그때그때 새로 받아 Anthropic 단기 토큰으로 바꿔요. 만료 1분 전에 다시 받아요"""
    if _WIF["tok"] and time.time() < _WIF["exp"] - 60:
        return _WIF["tok"]
    url, req_tok = os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"], os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]
    jwt = requests.get(url + "&audience=https://api.anthropic.com", headers={"Authorization": f"Bearer {req_tok}"}, timeout=30).json()["value"]
    r = requests.post("https://api.anthropic.com/v1/oauth/token", timeout=30, json={
        "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": jwt, **WIF_IDS})
    if r.status_code != 200:
        raise RuntimeError(f"WIF 교환 실패 {r.status_code}")  # 응답 내용(토큰)은 찍지 않아요
    j = r.json()
    _WIF.update(tok=j["access_token"], exp=time.time() + int(j.get("expires_in", 600)))
    return _WIF["tok"]


def auth_headers():
    if os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL") and not _WIF["off"] and os.environ.get("ANTHROPIC_AUTH") != "key":
        try:
            tok = _wif_token()
            if not _WIF["said"]:
                log("  Claude 인증: WIF (키 없이 단기 토큰)")
                _WIF["said"] = True
            return {"authorization": f"Bearer {tok}"}
        except Exception as e:  # noqa: BLE001
            log(f"  WIF 실패 → API 키로 진행 ({str(e)[:60]})")
            _WIF["off"] = True
    return {"x-api-key": secret("ANTHROPIC_API_KEY")}

def ask_json(system, prompt, model=None, web_search=False, max_tokens=32000, mock_name=None, max_searches=6, images=None):
    """프롬프트를 보내고 JSON 한 덩어리를 돌려받아요."""
    if os.environ.get("MOCK_LLM"):
        f = ROOT / "engine/mock" / f"{mock_name or 'post'}.json"
        log(f"  [시험 모드] {f.name} 사용")
        return json.loads(f.read_text(encoding="utf-8"))
    body = {
        "model": model or DEFAULT_MODEL,
        "max_tokens": max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": prompt}],
    }
    if images:  # 사장님이 올린 실제 사진 (JPEG 경로 목록) → 순서대로 '사진 N' 표시와 함께 첨부
        import base64
        blocks = []
        for i, f in enumerate(images, 1):
            blocks += [{"type": "text", "text": f"[사진 {i}]"},
                       {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(Path(f).read_bytes()).decode()}}]
        body["messages"][0]["content"] = blocks + [{"type": "text", "text": prompt}]
    if web_search:
        body["tools"] = [{"type": "web_search_20250305", "name": "web_search", "max_uses": max_searches}]
        # 절약: 웹 검색을 쓰면 검색할 때마다 같은 지침·프롬프트를 다시 읽어요 → 캐시로 두 번째부터 입력값의 5~10%만
        body["system"] = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
        c = body["messages"][0]["content"]
        blocks = c if isinstance(c, list) else [{"type": "text", "text": c}]
        blocks[-1] = {**blocks[-1], "cache_control": {"type": "ephemeral"}}
        body["messages"][0]["content"] = blocks
    last = ""
    for attempt in range(6):
        headers = {**auth_headers(), "anthropic-version": "2023-06-01", "content-type": "application/json"}
        code, errtext, data = _stream(body, headers)
        if code == 401 and _WIF.get("tok"):  # 토큰이 거절되면 이번 실행은 API 키로
            log("  WIF 토큰이 거절돼서 API 키로 바꿔요")
            _WIF.update(tok=None, off=True)
            continue
        if code in (429, 500, 502, 503, 529):
            time.sleep(15 * (attempt + 1))
            continue
        if code == 400 and web_search and "web_search" in errtext:
            log("  웹 검색 도구를 쓸 수 없어서 검색 없이 진행해요")
            body.pop("tools", None)
            web_search = False
            continue
        if code >= 400:
            if "credit balance" in errtext:
                credit_alert()
                raise RuntimeError("Claude API 크레딧이 다 떨어졌어요 → platform.claude.com 의 Billing 에서 잔액을 확인해 주세요")
            raise RuntimeError(f"Claude API 오류 {code}: {errtext[:500]}")
        if data.get("stop_reason") == "pause_turn":  # 웹 검색이 길어지면 잠시 멈춰요 → 이어서 받기
            log("  웹 검색 이어서 진행")
            body["messages"] = body["messages"][:1] + [{"role": "assistant", "content": data["content"]}]
            continue
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        try:
            return _extract_json(text)
        except (ValueError, json.JSONDecodeError):
            last = f"JSON 형식 오류 (stop={data.get('stop_reason')}, 글자수 {len(text)}): {text[:300]}"
            log("  " + last)
            if data.get("stop_reason") == "max_tokens" and body["max_tokens"] < 64000:  # 잘린 거면 같은 한도로 다시 물어도 또 잘려요 → 한도를 늘려 처음부터 한 번
                body["max_tokens"] = min(64000, body["max_tokens"] * 2)
                body["messages"] = body["messages"][:1]
                log(f"  출력 한도를 {body['max_tokens']}로 늘려 다시 받아요")
                continue
            body["messages"] += [{"role": "assistant", "content": text},
                                 {"role": "user", "content": "형식이 잘못됐어요. 설명 없이 JSON 한 덩어리만 다시 주세요."}]
    raise RuntimeError(last or "Claude API 가 계속 바빠요. 잠시 뒤 다시 실행하세요")
