#!/bin/bash
# 12/24 forsmartlife: 사이트 이름 설정에 남은 gracelyun28 → WellnessNote, 그리고 실제 화면에서 남은 표기 확인
python3 - <<'PY'
import base64, os, re, requests, time
B = "https://forsmartlife.com/wp-json"
A = {"Authorization": "Basic " + base64.b64encode(f"gracelyun28:{os.environ['WP']}".encode()).decode(), "User-Agent": "Mozilla/5.0"}
s = requests.get(B + "/wp/v2/settings", headers=A, timeout=60).json()
print("BEFORE", {k: s.get(k) for k in ("title", "description", "email")})
if "gracelyun28" in (s.get("title") or ""):
    r = requests.post(B + "/wp/v2/settings", headers=A, json={"title": "WellnessNote"}, timeout=60)
    print("TITLE SAVED", r.status_code, r.json().get("title"))
U = {"User-Agent": "Mozilla/5.0"}
for u in ["https://forsmartlife.com/", "https://forsmartlife.com/about/", "https://forsmartlife.com/atopic-eczema-moisturize-shower/", "https://forsmartlife.com/pomegranate-seeds-eating-guide/", "https://forsmartlife.com/author/wellnote0707/", "https://forsmartlife.com/tomato-health-benefits-raw-vs-cooked/"]:
    h = requests.get(u + f"?nc={int(time.time())}", headers=U, timeout=60)
    t = h.text
    hits = [t[max(0, m.start() - 60):m.end() + 20].replace("\n", " ") for m in re.finditer("gracelyun28", t)]
    body = t.split('class="entry-content"', 1)[-1].split("</article>", 1)[0] if "entry-content" in t else ""
    print("PAGE", u, h.status_code, "grace", len(hits), hits[:3], "| imgs", len(re.findall("<img", body)), "| AI줄", "AI로 만든" in body,
          "| 표 위치", body.find("흔히 듣는 말"), "첫 h2", body.find("<h2"), "| 작성자", re.findall(r'author vcard[^>]*>.*?<span[^>]*>([^<]+)', t, re.S)[:1])
PY
