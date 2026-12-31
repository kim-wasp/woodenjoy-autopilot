// 글의 핵심을 보여 주는 대표 그림 (표, 순서, 막대). AI 사진 대신 써요 (2026-12-31 사장님 승인 6번)
// 사용: node tools/render_info.js <info.json> <저장할.jpg> [1080x1080|1200x675] [모양번호]
// 글자가 넘치거나 잘리면 종료 코드 1 (글 점검에서 걸려요)
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const [src, out, sizeArg = '1080x1080', noArg] = process.argv.slice(2);
const d = JSON.parse(fs.readFileSync(src, 'utf8'));
const brand = JSON.parse(fs.readFileSync(process.env.BRAND_FILE || path.join(__dirname, '../config/brand.json'), 'utf8'));
const [W, H] = sizeArg.split('x').map(Number);
const wide = W / H > 1.3;
const esc = (s) => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const fail = (m) => { console.error('정보 그림 실패: ' + m); process.exit(1); };
if (!d || !['table', 'steps', 'bars'].includes(d.kind) || !d.title) fail('kind(table, steps, bars)와 title 이 필요해요');

const THEMES = [ // 바탕, 글자, 강조, 강조 위 글자, 칸
  ['#F4F1EA', '#1E1C18', '#C8502B', '#FFFFFF', '#FFFFFF'], ['#16332B', '#F5F3EC', '#F2B441', '#1E1C18', '#21463B'],
  ['#FFFFFF', '#16202B', '#1D5FA8', '#FFFFFF', '#EEF3F8'], ['#F6E3B4', '#2A2114', '#1F4F3F', '#FFFFFF', '#FFF8E6'],
  ['#22262B', '#F3F4F5', '#7FD1B0', '#13211B', '#30363D'], ['#E7EEF0', '#17262B', '#A8361F', '#FFFFFF', '#FFFFFF']];
const n = Number.isFinite(+noArg) ? Math.floor(+noArg / 9) || +noArg : 0;
const [bg, ink, acc, on, cell] = THEMES[n % THEMES.length];

let body = '';
if (d.kind === 'table') {
  const cols = d.cols || [], rows = (d.rows || []).slice(0, 4);
  if (cols.length < 2 || cols.length > 4 || !rows.length || rows.some((r) => r.length !== cols.length)) fail('표의 칸 수가 맞지 않아요');
  body = `<table><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join('')}</tr>${rows.map((r) => `<tr>${r.map((c, i) => `<td class="${i ? '' : 'k'}">${esc(c)}</td>`).join('')}</tr>`).join('')}</table>`;
} else if (d.kind === 'steps') {
  const it = (d.items || []).slice(0, 4).map((x) => (typeof x === 'string' ? x : x.label || x.text));
  if (it.length < 2) fail('순서가 2개보다 적어요');
  body = `<ol class="${wide ? 'w' : ''}">${it.map((x, i) => `<li><b>${i + 1}</b><span>${esc(x)}</span></li>`).join('')}</ol>`;
} else {
  const it = (d.items || []).slice(0, 5).filter((x) => x && Number.isFinite(+x.value) && +x.value >= 0);
  const mx = Math.max(...it.map((x) => +x.value));
  if (it.length < 2 || !(mx > 0)) fail('막대로 그릴 숫자가 2개보다 적어요');
  body = `<div class="bars">${it.map((x) => `<div class="b"><span class="l">${esc(x.label)}</span><i><u style="width:${(+x.value / mx) * 100}%" class="${+x.value === mx ? 'm' : ''}"></u></i><span class="v">${esc((+x.value).toLocaleString('ko-KR'))}${esc(d.unit || '')}</span></div>`).join('')}</div>`;
}
const T = wide ? 66 : 92, F = wide ? 36 : 46;
const html = `<!doctype html><meta charset="utf-8"><style>
*{box-sizing:border-box;margin:0;padding:0}body{font-family:"Noto Sans CJK KR","Noto Sans KR",sans-serif}
#t{width:${W}px;height:${H}px;background:${bg};color:${ink};padding:${wide ? '48px 64px 40px' : '80px 72px 60px'};display:flex;flex-direction:column;overflow:hidden}
h1{font-size:${T}px;line-height:1.2;font-weight:900;letter-spacing:-2px;word-break:keep-all}
.mid{flex:1;min-height:0;display:flex;align-items:center;padding:${wide ? 24 : 40}px 0}.mid>*{width:100%}
.foot{font-size:${wide ? 24 : 30}px;font-weight:700;opacity:.75}
table{border-collapse:separate;border-spacing:0 ${wide ? 8 : 14}px;table-layout:fixed}
th,td{font-size:${F}px;text-align:center;padding:${wide ? 13 : 26}px 10px;word-break:keep-all;line-height:1.25}
th{background:${acc};color:${on};font-weight:800}td{background:${cell};font-weight:700}td.k{font-weight:500}
ol{list-style:none;display:flex;flex-direction:column;gap:${wide ? 12 : 22}px}ol.w{display:grid;grid-template-columns:1fr 1fr}
li{display:flex;align-items:center;gap:26px;background:${cell};padding:${wide ? 20 : 26}px 30px;font-size:${wide ? 34 : 50}px;font-weight:700;word-break:keep-all;line-height:1.3}
li b{flex:none;width:${wide ? 58 : 80}px;height:${wide ? 58 : 80}px;background:${acc};color:${on};display:flex;align-items:center;justify-content:center;font-weight:900}
.bars{display:flex;flex-direction:column;gap:${wide ? 18 : 34}px}.b{display:grid;grid-template-columns:${wide ? '220px 1fr 190px' : '270px 1fr 220px'};gap:20px;align-items:center;font-size:${wide ? 34 : 42}px;font-weight:700}
.b i{background:${cell};height:${wide ? 50 : 74}px;display:block}.b u{display:block;height:100%;background:${acc};opacity:.5;text-decoration:none}.b u.m{opacity:1}.b .v{white-space:nowrap}.b .l{word-break:keep-all}
</style><div id="t"><h1>${esc(String(d.title).replace(/\\n/g, '\n')).replace(/\n/g, '<br>')}</h1><div class="mid">${body}</div><div class="foot">${esc(brand.handle || brand.cardLabel || '')}</div></div>`;
(async () => {
  const b = await chromium.launch();
  const pg = await b.newPage({ viewport: { width: W, height: H } });
  await pg.setContent(html, { waitUntil: 'load' });
  await pg.evaluate(() => document.fonts.ready);
  const bad = await pg.evaluate(() => {
    const o = [], t = document.querySelector('#t').getBoundingClientRect(), m = document.querySelector('.mid'), h = document.querySelector('h1');
    if (m.scrollHeight > m.clientHeight + 1) o.push(`내용이 ${m.scrollHeight - m.clientHeight}px 넘침 → 줄 수나 글자를 줄이기`);
    if (h.getBoundingClientRect().height / parseFloat(getComputedStyle(h).lineHeight) > 2.2) o.push('제목이 두 줄을 넘음 → 줄마다 12자 이내');
    document.querySelectorAll('th,td,li span,.l,.v').forEach((e) => { const r = e.getBoundingClientRect(); if (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline' || r.right > t.right - 20) o.push('글자가 칸을 넘음: ' + e.textContent.slice(0, 12)); });
    return o;
  });
  if (!bad.length) await (await pg.$('#t')).screenshot({ path: out, type: 'jpeg', quality: 92 });
  await b.close();
  if (bad.length) fail(bad.join(' / '));
  console.log(`정보 그림 완성 (${d.kind}, 색 ${n % THEMES.length})`);
})().catch((e) => fail(e.message));
