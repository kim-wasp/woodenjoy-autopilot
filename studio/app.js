// 콘텐츠 스튜디오 화면 (프레임워크 없이 동작)
const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const PF = { blog: '블로그', instagram: '인스타', threads: '스레드' };
const DAYS = [['mon', '월'], ['tue', '화'], ['wed', '수'], ['thu', '목'], ['fri', '금'], ['sat', '토'], ['sun', '일']];
const app = $('#app');
let SITES = null;

function toast(msg) { const t = $('#toast'); t.textContent = msg; t.classList.add('on'); clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove('on'), 3200); }
async function api(path, opts = {}) {
  const r = await fetch('/api/' + path, { credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, ...opts, body: opts.body ? JSON.stringify(opts.body) : undefined });
  const j = await r.json().catch(() => ({}));
  if (r.status === 401) { renderLogin(); throw new Error('login'); }
  if (!r.ok) throw new Error(j.error || `오류 ${r.status}`);
  return j;
}
const fmt = (iso) => { if (!iso) return ''; const d = new Date(iso); return `${d.getMonth() + 1}/${d.getDate()}(${'일월화수목금토'[d.getDay()]}) ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`; };
async function sites(force) { if (!SITES || force) SITES = (await api('sites')).sites; return SITES; }
// 비용 표시: Claude 는 달러(크레딧), Google AI Studio 는 원화. 나눠 적기 전 기록은 모델 이름으로 갈라요
function costSplit(c, k = 1400) {
  if (!c) return null;
  if (c.claude_usd != null) return { claude: c.claude_usd || 0, google: c.google_krw || 0, other: c.other_usd || 0 };
  let claude = (c.previous_usd || 0), g = 0, other = 0;
  Object.values(c.claude || {}).forEach((u) => { claude += u.usd || 0; });
  Object.entries(c.images || {}).forEach(([m, u]) => { if (m.startsWith('gemini')) g += u.usd || 0; else other += u.usd || 0; });
  return { claude, google: Math.round(g * k), other };
}
const costLine = (c, k) => { const x = costSplit(c, k); return x ? `Claude $${x.claude.toFixed(2)} · Google AI Studio ${Math.round(x.google).toLocaleString()}원${x.other ? ` · 그 밖 $${x.other.toFixed(2)}` : ''}` : ''; };
const siteName = (id) => (SITES || []).find((s) => s.id === id)?.name || id;

// ---------- 로그인 ----------
function renderLogin() {
  app.innerHTML = `<div class="login"><div class="card"><h1>콘텐츠 스튜디오</h1><p class="muted small">블로그·인스타·스레드 자동화 관리화면</p>
  <form id="lf"><label class="f"><span>비밀번호</span><input type="password" id="pw" autocomplete="current-password" autofocus></label>
  <button class="btn primary" style="width:100%">들어가기</button><p id="le" class="small" style="color:var(--bad);min-height:20px"></p></form></div></div>`;
  $('#lf').onsubmit = async (e) => {
    e.preventDefault();
    const r = await fetch('/api/auth', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ password: $('#pw').value }) });
    if (r.ok) { location.hash = '#/home'; route(); } else $('#le').textContent = (await r.json()).error || '로그인 실패';
  };
}

// ---------- 틀 ----------
// 12/17 사장님: 할 일, 알아야 할 것 위주로. 자주 안 보는 화면은 더보기로
const NAV = [['home', '홈'], ['review', '승인 대기'], ['threads', '스레드'], ['naver', '네이버'], ['search', '검색 성적'], ['coupang', '쿠팡 링크'], ['more', '더보기']];
const MORE = [['create', '만들기', '사진이나 주제로 글 직접 만들기'], ['ideas', '글감', '사이트별 다음 글감 후보'], ['trends', '트렌드, 순위', '뜨는 검색어, 발행 글 네이버 순위'], ['schedule', '일정', '앞으로 올라갈 글과 시간'], ['cards', '앱 카드', '커먼센스 투표 카드 늘리기'], ['sites', '사이트', '사이트별 설정'], ['usage', '사용량', 'AI 비용'], ['guide', '연결 가이드', '키, 토큰 다시 넣을 때']];
const MORE_KEYS = MORE.map((x) => x[0]);
function shell(active, inner) {
  app.innerHTML = `<header class="top"><div class="in"><div class="logo">콘텐츠 스튜디오</div>
    <nav class="tabs">${NAV.map(([k, v]) => `<a href="#/${k}" class="${k === active || (k === 'more' && MORE_KEYS.includes(active)) ? 'on' : ''}">${v}</a>`).join('')}</nav>
    <div class="spacer"></div><button class="ghost small" id="out">로그아웃</button></div></header>
    <main class="wrap" id="main">${inner}</main>`;
  $('#out').onclick = async () => { await fetch('/api/auth', { method: 'DELETE' }); renderLogin(); };
}
const loading = (t) => `<div class="empty">${t || '불러오는 중…'}</div>`;

// ---------- 홈 ----------
async function viewHome() {
  shell('home', loading());
  const [rv, sc, rn, cp, td] = await Promise.all([api('reviews'), api('schedule'), api('run'), api('coupang').catch(() => ({ items: [] })), api('todo').catch(() => ({ items: [], daily: [], facts: [] }))]);
  const need = (cp.items || []).filter((x) => !x.url);
  const planned = (sc.items || []).filter((x) => x.state === 'planned').slice(0, 4);
  const fails = (rn.runs || []).filter((r) => r.status === 'completed' && r.conclusion && !['success', 'skipped', 'cancelled'].includes(r.conclusion) && Date.now() - new Date(r.created) < 36 * 3600e3);
  const tdi = td.items || [];
  $('#main').innerHTML = `<div class="page-h"><h1>오늘</h1></div>
  <div class="card" style="margin-bottom:14px"><h2>내가 할 일 (${tdi.length})</h2>
    <p class="muted small">사장님 손이 필요한 일만 모았어요. 아침 8시와 저녁 8시에 휴대폰으로도 알려 드려요.${td.updated ? ' 정리 ' + esc(td.updated.slice(5, 16).replace('T', ' ')) : ''}</p>
    <div class="list">${tdi.map((x) => `<div class="item" style="align-items:flex-start"><div class="t"><b>${x.urgent ? '<span class="chip bad">오늘</span> ' : ''}${x.link ? `<a href="${esc(x.link)}">${esc(x.title)}</a>` : esc(x.title)}</b><span class="small muted">${esc(x.how || '')}</span></div>${x.manual ? `<button class="btn small" data-td="${esc(x.id)}">완료</button>` : ''}</div>`).join('') || '<p class="muted small">지금은 할 일이 없어요</p>'}</div>
    <div class="small muted" style="margin-top:10px">${(td.daily || []).map((x) => `매일 ${esc(x.time)} ${esc(x.title)}`).join('<br>')}</div>
    <div style="display:flex;gap:6px;margin-top:12px"><input id="tdn" placeholder="잊지 않게 할 일 추가" style="flex:1"><button class="btn small" id="tda">추가</button></div></div>
  <div class="card" style="margin-bottom:14px"><h2>알아야 할 것</h2><div class="list">
    ${fails.length ? fails.map((r) => `<a class="item" href="${esc(r.url)}" target="_blank" rel="noopener"><div class="t"><b>자동 작업 실패: ${esc(r.name)}</b><span class="small muted">${fmt(r.created)} · 한 번은 괜찮아요, 계속되면 Claude 에게 알려 주세요</span></div><span class="chip bad">실패</span></a>`).join('') : '<div class="item"><div class="t"><b>자동 작업 모두 정상</b><span class="small muted">최근 하루 반 동안 실패 없음</span></div><span class="chip ok">정상</span></div>'}
    ${(td.facts || []).map((f) => `<div class="item"><div class="t"><b>${esc(f.title)}</b><span class="small muted">${esc(f.detail || '')}</span></div></div>`).join('')}
    ${rv.items.length ? `<a class="item" href="#/review" style="color:inherit"><div class="t"><b>승인 대기 ${rv.items.length}편</b><span class="small muted">확인하고 승인하면 정해진 시간에 올라가요</span></div></a>` : ''}
    ${need.length ? `<a class="item" href="#/coupang" style="color:inherit"><div class="t"><b>쿠팡 링크 ${need.length}개 필요</b><span class="small muted">맞는 상품을 못 찾아 직접 넣어야 하는 것</span></div></a>` : ''}
  </div></div>
  <div class="card"><h2>다음 업로드</h2><div class="list">${planned.map((x) => `<div class="item"><span class="pf">${PF[x.platform]}</span><div class="t"><b>${esc(x.title)}</b><span class="small muted">${esc(x.site_name)} · ${fmt(x.at)}</span></div></div>`).join('') || '<p class="muted small">예정된 업로드가 없어요</p>'}</div><p class="small" style="margin-top:8px"><a href="#/schedule">전체 일정</a></p></div>`;
  const tpost = async (b) => { try { const r = await api('todo', { method: 'POST', body: b }); toast(r.message || '저장했어요'); setTimeout(viewHome, 1000); } catch (e) { if (e.message !== 'login') toast(e.message); } };
  $('#main').querySelectorAll('[data-td]').forEach((b) => { b.onclick = () => tpost({ action: 'done', id: b.dataset.td }); });
  $('#tda').onclick = () => tpost({ action: 'add', title: $('#tdn').value.trim() });
}
const runChip = (r) => r.status !== 'completed' ? '<span class="chip warn">진행 중</span>' : r.conclusion === 'success' ? '<span class="chip ok">성공</span>' : `<span class="chip bad">${esc(r.conclusion || '실패')}</span>`;
const platforms = (s) => [s.blog?.platform && s.blog.platform !== 'none' ? ({ naver: '네이버', wordpress: '워드프레스', appblog: '앱 블로그', static: '독립 블로그' }[s.blog.platform]) : null, s.instagram?.enabled ? '인스타' : null, s.threads?.enabled ? '스레드' : null].filter(Boolean);

// ---------- 승인 대기 ----------
async function viewReviewList() {
  shell('review', loading());
  await sites();
  const { items } = await api('reviews');
  $('#main').innerHTML = `<div class="page-h"><h1>승인 대기</h1><a class="btn" href="#/create">새로 만들기</a></div>
  <div class="card"><div class="list">${items.map((x) => `<a class="item" href="#/review/${encodeURIComponent(x.n)}" style="color:inherit">
    <div class="t"><b>${esc(x.title)}</b><span class="small muted">${esc(siteName(x.site))} · ${fmt(x.created)}</span></div>
    ${x.ok ? '<span class="chip ok">점검 통과</span>' : '<span class="chip bad">점검 실패</span>'}</a>`).join('') || '<div class="empty">승인을 기다리는 글이 없어요</div>'}</div></div>`;
}

async function viewReview(n) {
  shell('review', loading());
  await sites();
  const d = await api('reviews?n=' + encodeURIComponent(n));
  const p = d.post, site = SITES.find((s) => s.id === p.site) || {};
  const tabs = [];
  if (d.html) tabs.push(['blog', '블로그']);
  if (p.instagram) tabs.push(['ig', '인스타']);
  if (p.threads) tabs.push(['th', '스레드']);
  tabs.push(['qa', '점검·근거']);
  const link = site.url || '';
  const panes = {
    blog: () => `<div class="card"><div class="article"><h1 style="font-size:26px;margin-bottom:6px">${esc(p.title)}</h1><p class="muted small">${esc(p.meta_description || '')}</p>${(p.title_candidates || []).length ? `<p class="small muted" style="margin-top:6px">${p.title_research ? `상위 글 분석: ${esc(p.title_research)}<br>` : ''}다른 제목 후보: ${p.title_candidates.filter((c) => c.title !== p.title).map((c) => `${esc(c.title)} (${esc(c.pattern || '')}${c.score ? ' ' + c.score + '점' : ''})`).join(' / ')}<br>다른 후보로 바꾸려면 아래 '고칠 점'에 적고 다시 만들기를 눌러 주세요.</p>` : ''}${p.conclusion ? `<div class="card" style="margin:12px 0"><b class="small">한 줄 결론</b><p style="margin-top:4px">${esc(p.conclusion)}</p></div>` : ''}${d.html}</div></div>`,
    ig: () => `<div class="card"><div class="carousel">${d.cards.map((u, i) => `<img src="${esc(u)}" alt="카드 ${i + 1}">`).join('')}</div><div class="caption">${esc(p.instagram.caption)}</div>${p.instagram.framework || (p.instagram.cover_hooks || []).length ? `<p class="small muted" style="margin-top:10px">${p.instagram.framework ? `구성: ${esc(p.instagram.framework)}<br>` : ''}${(p.instagram.cover_hooks || []).length ? `표지 후보: ${p.instagram.cover_hooks.map(esc).join(' / ')}<br>다른 후보로 바꾸려면 아래 '고칠 점'에 적고 다시 만들기를 눌러 주세요.` : ''}</p>` : ''}</div>`,
    th: () => `<div class="card"><div class="thread">${p.threads.posts.map((t, i) => `${i ? '<div class="tline"></div>' : ''}<div class="tpost"><div class="av">${esc((site.threads?.handle || 'T')[0].toUpperCase())}</div><div class="tx"><b class="small">@${esc(site.threads?.handle || '')}</b><br>${esc(t).replace('{LINK}', `<span class="lk">${esc(link)}</span>`)}${i === 0 && p.threads.topic_tag ? `<br><span class="small muted">주제 태그: ${esc(p.threads.topic_tag)}</span>` : ''}</div></div>`).join('')}</div>${(p.threads.hooks || []).length ? `<p class="small muted" style="margin-top:10px">첫 줄 후보: ${p.threads.hooks.map(esc).join(' / ')}<br>다른 후보로 바꾸려면 아래 '고칠 점'에 적고 다시 만들기를 눌러 주세요.</p>` : ''}</div>`,
    qa: () => `${p.reader_research && (p.reader_research.questions || []).length ? `<div class="card" style="margin-bottom:14px"><h2>독자 조사</h2><p class="small"><b>궁금한 것</b> ${(p.reader_research.questions || []).map(esc).join(' / ')}<br><b>후기</b> ${(p.reader_research.reviews || []).map(esc).join(' / ')}<br><b>요즘 이슈</b> ${esc(p.reader_research.issue || '')}</p></div>` : ''}<div class="grid g2"><div class="card"><h2>점검 결과</h2>${(p.checks?.issues || []).length ? `<ul class="issues">${p.checks.issues.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : '<p><span class="chip ok">모두 통과</span></p>'}</div>
      <div class="card"><h2>이 주제를 고른 이유</h2><p>${esc(p.why_this_topic || '-')}</p><p class="small muted">핵심 키워드: ${esc(p.keywords?.main || '-')} · ${esc((p.keywords?.sub || []).join(', '))}</p>
      ${p.cost ? `<p class="small" style="margin-top:10px"><b>만드는 데 든 비용(추정)</b> ${costLine(p.cost)}<br>${Object.entries(p.cost.claude || {}).map(([m, u]) => `Claude 입력 ${Number(u.input_tokens).toLocaleString()} / 출력 ${Number(u.output_tokens).toLocaleString()} 토큰, 웹 검색 ${u.web_searches}회`).join(' · ')}${Object.entries(p.cost.images || {}).map(([m, u]) => ` · 사진 ${u.count}장(${esc(m)})`).join('')}</p>` : ''}</div>
      <div class="card"><h2>브리프</h2><p class="small">독자: ${esc(p.brief?.reader)}<br>질문: ${esc(p.brief?.question)}<br>핵심 답: ${esc(p.brief?.answer)}<br>다루지 않음: ${esc(p.brief?.out_of_scope)}</p></div>
      <div class="card"><h2>출처</h2>${(p.sources || []).length ? `<ul>${p.sources.map((s) => `<li><a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.title)}</a></li>`).join('')}</ul>` : '<p class="muted small">출처 없음 (숫자·통계가 없는 글이어야 해요)</p>'}</div></div>`,
  };
  $('#main').innerHTML = `<div class="page-h"><div><p class="muted small">${esc(site.name || p.site)}${d.pr ? ` · <a href="${esc(d.pr.url)}" target="_blank" rel="noopener">GitHub에서 보기</a>` : ''}</p><h1>${esc(p.title)}</h1></div></div>
  <div class="seg" id="seg">${tabs.map(([k, v], i) => `<button data-k="${k}" class="${i ? '' : 'on'}">${v}</button>`).join('')}</div>
  <div id="pane">${panes[tabs[0][0]]()}</div>
  ${site.opinion ? `<div class="actions"><label class="f" style="margin-bottom:10px"><span>편집자 생각 (사장님 의견, 글 끝에 '편집자 생각'으로 붙어요. 비우고 누르면 칸을 빼요)</span><textarea id="opinion" rows="5" placeholder="예: 이 법안은 취지는 좋지만 재원 대책이 없어서 반대해요. 특히 ...">${esc(p.opinion || '')}</textarea></label>
  <div class="btns"><button class="btn" id="op">의견 넣기</button></div></div>` : ''}
  <div class="actions"><label class="f" style="margin-bottom:10px"><span>고칠 점 (다시 만들기 때 반영)</span><textarea id="notes" placeholder="예: 첫 줄을 더 세게, 3번 카드 문구를 짧게"></textarea></label>
  <div class="btns"><button class="btn primary" id="ok">승인하기</button><button class="btn" id="redo">다시 만들기</button><button class="btn danger" id="no">버리기</button></div></div>`;
  $('#seg').onclick = (e) => { const b = e.target.closest('button'); if (!b) return; [...$('#seg').children].forEach((x) => x.classList.toggle('on', x === b)); $('#pane').innerHTML = panes[b.dataset.k](); };
  const act = async (action, msg) => {
    try {
      const r = await api('reviews', { method: 'POST', body: { n: d.pr ? d.pr.n : n, action, notes: $('#notes').value, topic: p.requested_topic || p.title } });
      if (r && r.next_ideas) { toast('승인했어요. 다음 글 이슈 후보를 받는 중이에요 (2~3분). 글감에서 골라 견해를 써 주세요'); location.hash = '#/ideas/' + r.next_ideas; return; }
      toast(msg); location.hash = '#/review';
    } catch (e) { if (e.message !== 'login') toast(e.message); }
  };
  $('#ok').onclick = () => {
    if ($('#notes').value.trim() && !confirm('고칠 점이 적혀 있어요. 승인하면 고치지 않고 지금 글 그대로 올라가요.\n고친 뒤 올리려면 [취소]를 누르고 [다시 만들기]를 눌러 주세요.\n그래도 그대로 승인할까요?')) return;
    if (p.checks && !p.checks.ok && !confirm('점검에 실패한 글이에요. 그래도 승인할까요?')) return;
    act('approve', '승인했어요. 정해진 시간에 올라가요');
  };
  if ($('#op')) $('#op').onclick = async () => {
    try { await api('reviews', { method: 'POST', body: { n: d.pr ? d.pr.n : n, action: 'opinion', notes: $('#opinion').value, topic: p.title } }); toast('의견을 넣는 중이에요. 2~3분 뒤 블로그 탭 맨 아래에서 볼 수 있어요'); location.hash = '#/review'; } catch (e) { if (e.message !== 'login') toast(e.message); }
  };
  $('#redo').onclick = () => act('redo', '다시 만드는 중이에요. 5~10분 뒤 이 화면에서 바뀐 내용을 볼 수 있어요');
  $('#no').onclick = () => { if (confirm('이 글을 버릴까요?')) act('reject', '버렸어요'); };
}

// ---------- 만들기 ----------
async function viewCreate(pre = {}) {
  shell('create', loading());
  const st = (await sites()).filter((s) => s.enabled && !s.legacy && !s.id.startsWith('_'));
  const { runs } = await api('run');
  $('#main').innerHTML = `<div class="page-h"><h1>글 만들기</h1></div>
  <div class="grid g2"><form class="card" id="cf">
    <label class="f"><span>사이트</span><select id="site">${st.map((s) => `<option value="${s.id}" ${pre.site === s.id ? 'selected' : ''}>${esc(s.name)}</option>`).join('')}</select></label>
    <label class="f"><span>주제나 제목 (비우면 검색량·시기를 보고 자동으로 골라요)</span><input type="text" id="topic" value="${esc(pre.topic || '')}" placeholder="예: 축의금 얼마가 적당할까"></label>
    <label class="f"><span>사진으로 글쓰기 (선택) · 현장/작업 사진을 올리면 사진 내용에 맞춰 글을 쓰고 본문에 그 사진을 넣어요. 최대 10장</span><input type="file" id="photos" accept="image/*" multiple></label>
    <div id="pv" class="small muted" style="margin:-4px 0 10px"></div>
    <div id="viewbox"></div>
    <label class="f"><span id="cnlabel">추가 요청 (선택)</span><textarea id="cnotes" placeholder="예: 20대 사회초년생 눈높이로"></textarea></label>
    <button class="btn primary" ${st.length ? '' : 'disabled'}>만들기 시작</button>
    <p class="small muted" style="margin-top:10px">글 → 대표 사진 → 카드 → 인스타·스레드 → 점검까지 5~10분 걸려요. 끝나면 <a href="#/review">승인 대기</a>에 올라와요.</p>
  </form>
  <div class="card"><h2>최근 실행</h2><div class="list">${runs.map((r) => `<a class="item" href="${esc(r.url)}" target="_blank" rel="noopener"><div class="t"><b>${esc(r.name)}</b><span class="small muted">${fmt(r.created)} · ${r.event === 'schedule' ? '예약' : '직접'}</span></div>${runChip(r)}</a>`).join('') || '<p class="muted small">기록 없음</p>'}</div></div></div>`;
  const viewBox = () => {
    const s = st.find((x) => x.id === $('#site').value) || {};
    $('#viewbox').innerHTML = s.opinion ? `${pre.idea ? `<div class="card" style="margin-bottom:12px"><p class="small"><b>핵심 사실</b> ${esc(pre.idea.facts || '')}</p><p class="small" style="margin-top:6px"><b>양쪽 입장</b> ${esc(pre.idea.sides || '')}</p>${pre.idea.question ? `<p class="small" style="margin-top:6px"><b>생각해 볼 질문</b> ${esc(pre.idea.question)}</p>` : ''}</div>` : ''}
      <label class="f"><span>내 견해 (이걸 바탕으로 글을 써요. 글 끝 '편집자 생각'에 쉬운 말로 줄여 들어가요)</span><textarea id="view" rows="8" placeholder="이 이슈에 대한 사장님 생각을 편하게 적어 주세요. 길어도 괜찮아요.">${esc(pre.view || '')}</textarea></label>` : '';
  };
  viewBox();
  $('#site').onchange = viewBox;
  $('#photos').onchange = () => {
    const n = $('#photos').files.length;
    $('#pv').textContent = n ? `사진 ${Math.min(n, 10)}장 선택${n > 10 ? ' (앞의 10장만 써요)' : ''} · 사진에 없는 사실(언제, 어디서, 비용, 걸린 시간 등)은 아래 메모에 적어 주세요` : '';
    $('#cnlabel').textContent = n ? '사진 메모 (무슨 작업인지, 언제/어디서, 비용, 어려웠던 점 등. 글에는 여기 적은 사실만 써요)' : '추가 요청 (선택)';
  };
  $('#cf').onsubmit = async (e) => {
    e.preventDefault();
    const s = st.find((x) => x.id === $('#site').value) || {};
    if (s.opinion && !($('#view')?.value || '').trim() && !confirm('견해 없이 만들까요? (편집자 생각 칸 없이 사실 정리만 나와요)')) return;
    try {
      let photos = '';
      const files = [...$('#photos').files].slice(0, 10);
      if (files.length) {
        const batch = `${new Date().toISOString().slice(0, 10)}-${Math.random().toString(36).slice(2, 8)}`;
        for (let i = 0; i < files.length; i++) {
          toast(`사진 올리는 중 ${i + 1}/${files.length}`);
          const data = await shrink(files[i]);
          const r = await api('run', { method: 'POST', body: { upload: { batch, name: String(i + 1).padStart(2, '0') + '.jpg', data } } });
          photos = r.path;
        }
      }
      await api('run', { method: 'POST', body: { site: $('#site').value, topic: $('#topic').value, notes: $('#cnotes').value, view: $('#view')?.value || '', photos } });
      toast('만들기 시작! 5~10분 뒤 승인 대기를 확인하세요'); setTimeout(() => viewCreate(), 4000);
    } catch (e2) { if (e2.message !== 'login') toast(e2.message); }
  };
}

// 사진을 긴 쪽 1600px JPEG로 줄여 base64로 (휴대폰 사진 회전 정보 반영)
async function shrink(file) {
  const bmp = await createImageBitmap(file, { imageOrientation: 'from-image' });
  const k = Math.min(1, 1600 / Math.max(bmp.width, bmp.height));
  const c = document.createElement('canvas');
  c.width = Math.round(bmp.width * k); c.height = Math.round(bmp.height * k);
  c.getContext('2d').drawImage(bmp, 0, 0, c.width, c.height);
  const url = c.toDataURL('image/jpeg', 0.85);
  return url.split(',')[1];
}

// ---------- 글감 ----------
async function viewIdeas(siteId) {
  shell('ideas', loading());
  const st = (await sites()).filter((s) => s.enabled && !s.legacy && !s.id.startsWith('_'));
  siteId = siteId || st[0]?.id;
  const one = siteId ? (await api(`sites?ideas=1&id=${siteId}`)).sites.find((s) => s.id === siteId) : null;
  const ideas = one?._ideas?.ideas || [];
  $('#main').innerHTML = `<div class="page-h"><h1>글감</h1><button class="btn" id="more">새로 추천받기</button></div>
  <div class="seg">${st.map((s) => `<button class="${s.id === siteId ? 'on' : ''}" data-id="${s.id}">${esc(s.name)}</button>`).join('')}</div>
  <div class="card"><p class="small muted">${one?._ideas?.updated ? `추천 시각 ${fmt(one._ideas.updated)} · ${one.opinion ? `${esc(one._ideas.basis || '최근 보도')} 기준으로 골랐어요${one._ideas.cost ? ` (비용 ${costLine(one._ideas.cost)})` : ''}. 하나 골라 견해를 쓰면 그걸 바탕으로 글을 만들어요` : '웹 검색과 네이버 검색량을 보고 골랐어요'}` : '아직 추천받은 글감이 없어요. [새로 추천받기]를 눌러 주세요 (2~3분).'}</p>
  ${one ? `<form class="card" id="myf" style="margin-bottom:12px"><label class="f"><span>${one.opinion ? '내 글감으로 조사받기 (주제나 이슈를 한 줄로 적으면 관련 기사와 근거를 찾아 아래 목록 맨 위에 넣어요, 2~4분)' : '내 글감 넣기 (주제를 한 줄로 적으면 검색어와 자료를 찾아 맨 위에 넣고, 다음 정기 글에 먼저 써요. 바로 만들려면 그 글감의 [이걸로 만들기], 2~4분)'}</span><input type="text" id="mytopic" placeholder="${one.opinion ? '예: 의대 정원 다시 늘린다는데 이번엔 뭐가 다른가' : one.id === 'woodenjoy' ? '예: 타카 처음 살 때 핀 규격 고르는 법' : '예: 겨울철 실내 습도 몇 %가 적당한지'}"></label><button class="btn primary">${one.opinion ? '근거 찾아오기' : '글감 넣기'}</button></form>` : ''}
  <div class="list">${ideas.map((x, i) => `<div class="item"><div class="t"><b>${x.mine ? `<span class="chip ok">내 글감</span> ${x.used_at ? '<span class="chip">사용함</span> ' : one?.opinion ? '' : '<span class="chip">다음 정기 글</span> '}` : ''}${esc(x.title)}</b><span class="small muted">${esc(x.keyword)} · ${esc(x.why)}</span>${x.facts ? `<span class="small" style="margin-top:4px">${esc(x.facts)}</span><span class="small muted">${esc(x.sides || '')}</span>` : ''}${(x.links || []).length ? `<span class="small">${x.links.map((l) => `<a href="${esc(l.url)}" target="_blank" rel="noopener">${esc(l.title)}</a>`).join('<br>')}</span>` : ''}</div><button class="btn" data-i="${i}">${one?.opinion ? '고르고 견해 쓰기' : '이걸로 만들기'}</button></div>`).join('')}</div></div>`;
  $('.seg').onclick = (e) => { const b = e.target.closest('button'); if (b) viewIdeas(b.dataset.id); };
  $('#main').querySelectorAll('[data-i]').forEach((b) => { b.onclick = () => viewCreate({ site: siteId, topic: ideas[b.dataset.i].title, idea: ideas[b.dataset.i] }); });
  if ($('#myf')) $('#myf').onsubmit = async (e) => { e.preventDefault(); const t = $('#mytopic').value.trim(); if (!t) return; try { await api('run', { method: 'POST', body: { site: siteId, mode: 'ideas', topic: t } }); toast(one?.opinion ? '근거 찾는 중이에요. 2~4분 뒤 새로고침하세요' : '글감 조사 중이에요. 2~4분 뒤 새로고침하세요'); $('#mytopic').value = ''; } catch (e2) { if (e2.message !== 'login') toast(e2.message); } };
  $('#more').onclick = async () => { try { await api('run', { method: 'POST', body: { site: siteId, mode: 'ideas' } }); toast('추천 받는 중이에요. 2~3분 뒤 새로고침하세요'); } catch (e) { if (e.message !== 'login') toast(e.message); } };
}

// ---------- 트렌드 메모 (네이버 크리에이터 어드바이저) ----------
async function viewTrends() {
  shell('trends', loading());
  const d = await api('trends');
  const fresh = (e) => (Date.now() - new Date(e.at)) / 864e5 <= 7;
  const st = await sites();
  const name = (id) => (st.find((x) => x.id === id) || {}).name || id;
  const a = d.auto;
  const autoHtml = a ? `<div class="card"><h2>자동 감지 (매일 아침 5시)</h2><p class="small muted">${fmt(a.updated)} 기준 · 네이버 검색광고 키워드 도구로 사이트별 분야 검색어의 최근 30일 검색 수를 매일 재서 7일 전보다 크게 는 것, 그리고 구글 실시간 인기 검색어예요. 글감 추천과 글쓰기에 자동으로 들어가요. 기록이 7일 쌓이기 전에는 쌓인 날짜끼리 비교해요.</p>
    ${Object.entries(a.sites || {}).map(([id, v]) => `<h3 style="margin-top:14px">${esc(name(id))}</h3><p class="small">${(v.rising || []).length ? v.rising.slice(0, 12).map((x) => `<b>${esc(x.keyword)}</b> ${x.before ? `${x.before.toLocaleString()}→${x.now.toLocaleString()} (+${Math.round(x.change * 100)}%)` : `${x.now.toLocaleString()} (새로 등장)`}`).join(' / ') : '<span class="muted">아직 급등 없음 (기록 ' + (v.days || 1) + '일째)</span>'}</p><p class="small muted">검색 많은 말: ${(v.top || []).slice(0, 10).map((x) => esc(x.keyword) + ' ' + x.now.toLocaleString()).join(', ')}</p>`).join('')}
    <h3 style="margin-top:14px">구글 실시간 인기 검색어</h3><p class="small">${(a.google || []).slice(0, 15).map((x) => `${esc(x.keyword)} <span class="muted">${esc(x.traffic)}</span>`).join(' / ') || '<span class="muted">못 읽음</span>'}</p></div>` : '<div class="card"><p class="small muted">자동 감지 결과가 아직 없어요. 매일 아침 5시에 만들어져요.</p></div>';
  const rk = d.ranks;
  const rankRows = rk ? Object.entries(rk.posts || {}).slice(-30).reverse().map(([url, p]) => { const c = p.checks || []; const last = c[c.length - 1] || {}; const best = Math.min(...c.filter((x) => x.rank).map((x) => x.rank), 99); return `<div class="item"><div class="t"><b><a href="${esc(url)}" target="_blank" rel="noopener">${esc(p.title)}</a></b><span class="small muted">${esc(name(p.site))} · 검색어 '${esc(p.keyword)}' · ${c.map((x) => `${x.day}일째 ${x.read === false ? '못 읽음' : x.rank ? x.rank + '위' : '10위 밖'}`).join(' / ')}</span></div><span class="chip ${best <= 5 ? 'ok' : best <= 10 ? '' : 'warn'}">${best < 99 ? '최고 ' + best + '위' : '노출 없음'}</span></div>`; }).join('') : '';
  const rankHtml = `<div class="card"><h2>발행 글 네이버 순위</h2><p class="small muted">${rk ? fmt(rk.updated) + ' 확인 · ' : ''}매일 오후 2시 43분, 발행 1·3·7·14·30일째 글을 핵심 검색어로 네이버 통합검색에서 찾아요 (uplika 확장이 켜진 PC가 있어야 해요). 결과는 다음 글감 고르기에 참고해요. 구글 순위는 서치콘솔 연결이 필요해서 아직 없어요.${rk && rk.last_error ? `<br><span style="color:#b42318">최근 실패: ${esc(rk.last_error)}</span>` : ''}</p><div class="list">${rankRows || '<p class="muted small">아직 확인한 글이 없어요</p>'}</div></div>`;
  $('#main').innerHTML = `<div class="page-h"><h1>트렌드 · 순위</h1></div>${autoHtml}${rankHtml}
  <div class="grid g2"><form class="card" id="tf"><h2>직접 추가 (선택)</h2>
    <p class="small muted">크리에이터 어드바이저에서 눈에 띄는 검색어가 있을 때만 붙여넣어 주세요. 자동 감지와 함께 참고해요. 한 줄에 하나, 순위 숫자는 있어도 괜찮아요. 최근 7일 안에 넣은 검색어를 모든 사이트의 글감 고르기와 글쓰기에 참고해요 (글과 관련 있을 때만 자연스럽게).</p>
    <label class="f"><span>어디서 본 검색어인지 (선택)</span><input type="text" id="tlabel" placeholder="예: 생활·건강 인기유입 / 급등"></label>
    <label class="f"><span>검색어</span><textarea id="ttext" rows="10" placeholder="1 독감 예방접종\n2 수능 도시락\n3 김장 김치"></textarea></label>
    <button class="btn primary">저장</button>
  </form>
  <div class="card"><h2>저장된 검색어</h2><div class="list">${(d.entries || []).map((e) => `<div class="item"><div class="t"><b>${fmt(e.at)}${e.label ? ' · ' + esc(e.label) : ''}</b><span class="small ${fresh(e) ? '' : 'muted'}">${e.keywords.map(esc).join(', ')}</span>${fresh(e) ? '' : '<span class="small muted">7일 지나서 이제 참고하지 않아요</span>'}</div><button class="btn" data-at="${esc(e.at)}">지우기</button></div>`).join('') || '<p class="muted small">아직 없어요</p>'}</div></div></div>`;
  $('#tf').onsubmit = async (e) => { e.preventDefault(); try { const r = await api('trends', { method: 'POST', body: { text: $('#ttext').value, label: $('#tlabel').value } }); toast(`검색어 ${r.count}개 저장했어요`); viewTrends(); } catch (e2) { if (e2.message !== 'login') toast(e2.message); } };
  $('#main').querySelectorAll('[data-at]').forEach((b) => { b.onclick = async () => { try { await api('trends', { method: 'DELETE', body: { at: b.dataset.at } }); viewTrends(); } catch (e2) { if (e2.message !== 'login') toast(e2.message); } }; });
}

// ---------- 사용량 (Claude 토큰·웹 검색·사진, 추정 비용) ----------
async function viewUsage(month) {
  shell('usage', loading());
  const d = await api('usage');
  const ms = Object.keys(d.months || {}).sort().reverse();
  if (!ms.length) { $('#main').innerHTML = '<div class="empty">아직 기록이 없어요. 다음 자동 실행부터 쌓여요.</div>'; return; }
  const m = month && d.months[month] ? month : ms[0];
  const mo = d.months[m], k = d.usd_krw || 1400;
  const n = (x) => Number(x || 0).toLocaleString();
  const cu = (b) => (b.claude_usd != null ? b.claude_usd : (b.usd || 0));   // Claude: 달러
  const gk = (b) => (b.google_krw != null ? b.google_krw : 0);              // Google AI Studio: 원화
  const usd = (v) => '$' + Number(v || 0).toFixed(2);
  const krw = (v) => Math.round(v || 0).toLocaleString() + '원';
  const oth = (b) => (b.other_usd ? `<br><span class="small muted">그 밖 ${usd(b.other_usd)}</span>` : '');
  const tok = (b) => (b.input || 0) + (b.cache_write || 0) + (b.cache_read || 0) + (b.output || 0);
  const max = (obj) => Math.max(...Object.values(obj).map((b) => b.usd || 0), 0.0001);
  const table = (title, obj, desc) => { const mx = max(obj); return `<div class="card"><h2>${title}</h2>${desc ? `<p class="small muted">${desc}</p>` : ''}<div style="overflow-x:auto"><table class="tbl"><thead><tr><th>항목</th><th>Claude (달러)</th><th>Google AI Studio (원)</th><th>Claude 호출</th><th>입력 토큰</th><th>출력 토큰</th><th>웹 검색</th><th>사진</th></tr></thead><tbody>${Object.entries(obj).map(([name, b]) => `<tr><td>${esc(name)}<div style="height:4px;background:#2f6b57;border-radius:2px;margin-top:4px;width:${Math.max(2, Math.round((b.usd || 0) / mx * 100))}%"></div></td><td><b>${usd(cu(b))}</b>${oth(b)}</td><td><b>${krw(gk(b))}</b></td><td>${n(b.calls)}</td><td>${n((b.input || 0) + (b.cache_write || 0) + (b.cache_read || 0))}</td><td>${n(b.output)}</td><td>${n(b.web_searches)}</td><td>${n(b.images)}</td></tr>`).join('')}</tbody></table></div></div>`; };
  const t = mo.total;
  const days = Object.keys(mo.by_day).length || 1;
  const runs = (d.recent_runs || []).map((r) => `<tr><td>${fmt(r.t)}</td><td>${esc(siteName(r.site) || r.site)}</td><td>${esc(r.task)}</td><td>${esc(r.workflow)}${r.event === 'schedule' ? ' (자동)' : r.event === 'workflow_dispatch' ? ' (버튼)' : ''}</td><td>${n(r.calls)}</td><td>${n(r.images)}</td><td><b>${usd(cu(r))}</b>${oth(r)}</td><td><b>${krw(gk(r))}</b></td></tr>`).join('');
  await sites();
  $('#main').innerHTML = `<div class="page-h"><h1>사용량</h1><select id="um">${ms.map((x) => `<option ${x === m ? 'selected' : ''}>${x}</option>`).join('')}</select></div>
  <div class="card"><h2>${m} 합계</h2>
    <p style="font-size:26px;margin:6px 0">Claude <b>${usd(cu(t))}</b> <span class="small muted">(하루 평균 ${usd(cu(t) / days)})</span></p>
    <p style="font-size:26px;margin:6px 0">Google AI Studio <b>${krw(gk(t))}</b> <span class="small muted">(하루 평균 ${krw(gk(t) / days)}, 환율 ${n(k)}원 기준)</span></p>${t.other_usd ? `<p class="small">그 밖(OpenAI 등) ${usd(t.other_usd)}</p>` : ''}
    <p class="small">Claude 호출 ${n(t.calls)}회 · 토큰 ${n(tok(t))} (입력 ${n(t.input)}, 캐시 저장 ${n(t.cache_write)}, 캐시 읽기 ${n(t.cache_read)}, 출력 ${n(t.output)}) · 웹 검색 ${n(t.web_searches)}회 · 사진 ${n(t.images)}장</p>
    <p class="small muted">${esc(d.note)} 마지막 갱신 ${fmt(d.updated)}</p></div>
  ${table('사이트별', mo.by_site)}
  ${table('작업별', mo.by_task, '실행한 일 단위 (글 만들기, 속보 감지, 업로드, 글감 추천 등)')}
  ${table('용도별', mo.by_purpose, '한 작업 안에서 Claude를 어디에 썼는지 (본문 쓰기, 점검 고치기, AI 티 다듬기, 검색어 뽑기 등)')}
  ${table('모델별', mo.by_model)}
  ${table('사이트 / 작업', mo.by_site_task)}
  ${table('날짜별', Object.fromEntries(Object.entries(mo.by_day).reverse()))}
  <div class="card"><h2>작업별 기록 (최근 ${(d.recent_runs || []).length}건)</h2><p class="small muted">작업이 한 번 끝날 때마다 한 줄씩 쌓여요</p><div style="overflow-x:auto"><table class="tbl"><thead><tr><th>시각</th><th>사이트</th><th>작업</th><th>워크플로</th><th>호출</th><th>사진</th><th>Claude (달러)</th><th>Google AI Studio (원)</th></tr></thead><tbody>${runs || '<tr><td colspan="8" class="muted">아직 없어요</td></tr>'}</tbody></table></div></div>`;
  $('#um').onchange = (e) => { location.hash = '#/usage/' + e.target.value; };
}

// ---------- 일정 ----------
async function viewSchedule() {
  shell('schedule', loading());
  const sc = await api('schedule');
  const pad = (n) => String(n).padStart(2, '0');
  const dkey = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  const today = dkey(new Date());
  const by = {};
  (sc.items || []).forEach((x) => { const k = dkey(new Date(x.at)); (by[k] = by[k] || []).push(x); });
  Object.values(by).forEach((l) => l.sort((a, b) => a.at.localeCompare(b.at)));
  const row = (x) => `<div class="item"><span class="pf">${PF[x.platform]}</span><div class="t"><b>${esc(x.title)}</b><span class="small muted">${esc(x.site_name)} · ${fmt(x.at).split(' ')[1]}</span></div>${x.state === 'done' ? (x.url ? `<a class="chip ok" href="${esc(x.url)}" target="_blank" rel="noopener">올라감 ↗</a>` : '<span class="chip ok">올라감</span>') : '<span class="chip brand">예정</span>'}</div>`;
  const day = (k) => `<div class="day-h">${fmt(k + 'T00:00').split(' ')[0]}${k === today ? ' 오늘' : ''}</div><div class="list">${by[k].map(row).join('')}</div>`;
  // 지난 날짜는 주(월~일) 단위로 묶어 접어 둬요. 'n주차'는 그 주 목요일이 속한 달 기준
  const weekOf = (k) => {
    const d = new Date(k + 'T00:00'); const mon = new Date(d); mon.setDate(d.getDate() - ((d.getDay() + 6) % 7));
    const thu = new Date(mon); thu.setDate(mon.getDate() + 3); const sun = new Date(mon); sun.setDate(mon.getDate() + 6);
    return { id: dkey(mon), label: `${thu.getFullYear()}년 ${thu.getMonth() + 1}월 ${Math.ceil(thu.getDate() / 7)}주차`, range: `${mon.getMonth() + 1}/${mon.getDate()}~${sun.getMonth() + 1}/${sun.getDate()}` };
  };
  const keys = Object.keys(by).sort();
  const upcoming = keys.filter((k) => k >= today);
  const weeks = {};
  keys.filter((k) => k < today).forEach((k) => { const w = weekOf(k); (weeks[w.id] = weeks[w.id] || { ...w, days: [] }).days.push(k); });
  const past = Object.values(weeks).sort((a, b) => b.id.localeCompare(a.id));
  const count = (ds) => ds.reduce((n, k) => n + by[k].length, 0);
  $('#main').innerHTML = `<div class="page-h"><h1>일정</h1><span class="small muted">${sc.updated ? '갱신 ' + fmt(sc.updated) : ''}</span></div>
  <div class="card"><div class="sec">오늘과 다가오는 일정</div>${upcoming.map(day).join('') || '<p class="muted small">예정된 일정이 없어요. 글을 승인하면 여기에 보여요.</p>'}</div>
  ${past.length ? `<div class="card"><div class="sec">지난 일정</div>${past.map((w) => `<details class="week"><summary><b>${w.label}</b><span class="small muted">${w.range} · ${count(w.days)}건</span></summary>${w.days.slice().reverse().map(day).join('')}</details>`).join('')}</div>` : ''}`;
}

// ---------- 사이트 ----------
async function viewSites() {
  shell('sites', loading());
  const st = await sites(true);
  $('#main').innerHTML = `<div class="page-h"><h1>사이트</h1><a class="btn" href="#/sites/_new">사이트 추가</a></div>
  <div class="grid g2">${st.filter((s) => !s.id.startsWith('_')).map((s) => `<a class="card" href="#/sites/${s.id}" style="color:inherit"><div class="btns" style="justify-content:space-between"><h2>${esc(s.name)}</h2>${s.legacy ? '<span class="chip warn">기존 방식</span>' : s.enabled ? '<span class="chip ok">사용</span>' : '<span class="chip">꺼짐</span>'}</div>
    <p class="small muted">${esc(s.url || '')}</p><p class="small">${platforms(s).map((x) => `<span class="chip">${x}</span>`).join(' ')}</p>
    <p class="small muted">글 만들기: ${daysText(s.schedule?.generate)}</p></a>`).join('')}</div>`;
}
const daysText = (g) => g ? `${g.days.map((d) => DAYS.find((x) => x[0] === d)?.[1]).join('·')} ${g.time}` : '-';
const daysPicker = (name, sel = []) => `<div class="days">${DAYS.map(([k, v]) => `<label class="${sel.includes(k) ? 'on' : ''}"><input type="checkbox" name="${name}" value="${k}" ${sel.includes(k) ? 'checked' : ''}>${v}</label>`).join('')}</div>`;

async function viewSite(id) {
  shell('sites', loading());
  const st = await sites(true);
  const isNew = id === '_new';
  const s = JSON.parse(JSON.stringify(isNew ? st.find((x) => x.id === '_template') || {} : st.find((x) => x.id === id)));
  if (!s) { $('#main').innerHTML = '<div class="empty">없는 사이트예요</div>'; return; }
  s.blog = s.blog || { platform: 'none' }; s.blog.wordpress = s.blog.wordpress || {}; s.instagram = s.instagram || {}; s.threads = s.threads || {};
  s.schedule = s.schedule || {}; s.schedule.generate = s.schedule.generate || { days: [], time: '20:00' }; s.schedule.slots = s.schedule.slots || {};
  ['blog', 'threads', 'instagram'].forEach((p) => { s.schedule.slots[p] = s.schedule.slots[p] || { days: ['mon', 'wed', 'fri'], time: p === 'blog' ? '07:00' : p === 'threads' ? '12:30' : '21:00' }; });
  s.monetization = s.monetization || { coupang: {} }; s.monetization.coupang = s.monetization.coupang || {}; s.app = s.app || {}; s.llm = s.llm || {}; s.images = s.images || { hero: {} }; s.images.hero = s.images.hero || {}; s.brand = s.brand || { colors: {} }; s.brand.colors = s.brand.colors || {}; s.rules = s.rules || {};
  const v = (x) => esc(x ?? '');
  $('#main').innerHTML = `<div class="page-h"><h1>${isNew ? '사이트 추가' : esc(s.name)}</h1>${s.legacy ? '<span class="chip warn">기존 우드엔조이 방식으로 운영 중</span>' : ''}</div>
  <form id="sf" class="grid g2">
  <div class="card"><div class="sec">기본</div>
    ${isNew ? `<label class="f"><span>사이트 id (영문, 예: forsmartlife)</span><input type="text" id="sid" required pattern="[a-z0-9][a-z0-9-]{1,30}"></label>` : ''}
    <label class="f"><span>이름</span><input type="text" data-k="name" value="${v(s.name)}"></label>
    <label class="f"><span><input type="checkbox" data-k="enabled" ${s.enabled ? 'checked' : ''}> 이 사이트 자동화 사용</span></label>
    ${s.legacy !== undefined ? `<label class="f"><span><input type="checkbox" data-k="legacy" ${s.legacy ? 'checked' : ''}> 기존 우드엔조이 자동화로 계속 운영 (체크를 풀면 스튜디오로 전환)</span></label>` : ''}
    <label class="f"><span>사이트 주소 (SNS 링크로도 써요)</span><input type="text" data-k="url" value="${v(s.url)}"></label>
    <label class="f"><span>주제</span><textarea data-k="topic">${v(s.topic)}</textarea></label>
    <label class="f"><span>독자</span><input type="text" data-k="audience" value="${v(s.audience)}"></label>
    <label class="f"><span>말투</span><input type="text" data-k="tone" value="${v(s.tone)}"></label>
    <label class="f"><span>추가 지시 (글쓰기 규칙·운영자 경험 등)</span><textarea data-k="writing_guide">${v(s.writing_guide)}</textarea></label>
    <label class="f"><span>글감 후보 키워드 (쉼표로)</span><input type="text" data-k="seeds" data-type="list" value="${v((s.seeds || []).join(', '))}"></label>
  </div>
  <div class="card"><div class="sec">기본 채널</div>
    <label class="f"><span>기본 채널 (여기에 인스타·스레드를 더할지 아래에서 골라요)</span><select data-k="blog.platform"><option value="none">블로그 없음 (커먼센스처럼 앱·사이트로 유입)</option><option value="wordpress" ${s.blog.platform === 'wordpress' ? 'selected' : ''}>워드프레스</option><option value="naver" ${s.blog.platform === 'naver' ? 'selected' : ''}>네이버 (uplika)</option><option value="appblog" ${s.blog.platform === 'appblog' ? 'selected' : ''}>앱 안의 블로그 (커먼센스 /blog)</option><option value="static" ${s.blog.platform === 'static' ? 'selected' : ''}>독립 블로그 (GitHub → Cloudflare)</option></select></label>
    <label class="f"><span>블로그 주소</span><input type="text" data-k="blog.url" value="${v(s.blog.url)}"></label>
    <div class="row2"><label class="f"><span>워드프레스 사용자명</span><input type="text" data-k="blog.wordpress.user" value="${v(s.blog.wordpress.user)}"></label>
    <label class="f"><span>앱 비밀번호의 비밀키 이름</span><input type="text" data-k="blog.wordpress.app_password_secret" value="${v(s.blog.wordpress.app_password_secret)}"></label></div>
    <div class="row2"><label class="f"><span>카테고리</span><input type="text" data-k="blog.wordpress.category" value="${v(s.blog.wordpress.category)}"></label>
    <label class="f"><span>발행 상태</span><select data-k="blog.wordpress.status"><option value="publish">바로 공개</option><option value="draft" ${s.blog.wordpress.status === 'draft' ? 'selected' : ''}>임시글로</option></select></label></div>
    <div class="row2"><label class="f"><span>최소 글자</span><input type="number" data-k="rules.min_chars" data-type="num" value="${v(s.rules.min_chars)}"></label><label class="f"><span>최대 글자</span><input type="number" data-k="rules.max_chars" data-type="num" value="${v(s.rules.max_chars)}"></label></div>
    <div class="sec">더할 SNS (선택)</div>
    <label class="f"><span><input type="checkbox" data-k="instagram.enabled" ${s.instagram.enabled ? 'checked' : ''}> 인스타 사용</span></label>
    <div class="row2"><label class="f"><span>인스타 계정</span><input type="text" data-k="instagram.handle" value="${v(s.instagram.handle)}"></label><label class="f"><span>토큰 비밀키 이름</span><input type="text" data-k="instagram.token_secret" value="${v(s.instagram.token_secret)}"></label></div>
    <label class="f"><span><input type="checkbox" data-k="threads.enabled" ${s.threads.enabled ? 'checked' : ''}> 스레드 사용</span></label>
    <div class="row2"><label class="f"><span>스레드 계정</span><input type="text" data-k="threads.handle" value="${v(s.threads.handle)}"></label><label class="f"><span>토큰 비밀키 이름</span><input type="text" data-k="threads.token_secret" value="${v(s.threads.token_secret)}"></label></div>
  </div>
  <div class="card"><div class="sec">일정 (한국 시간)</div>
    <label class="f"><span>글 만들기 (만들어서 승인 요청)</span>${daysPicker('g', s.schedule.generate.days)}<input type="time" id="gt" value="${v(s.schedule.generate.time)}" style="margin-top:8px;max-width:140px"></label>
    ${['blog', 'threads', 'instagram'].map((p) => `<label class="f"><span>${PF[p]} 업로드</span>${daysPicker('d_' + p, s.schedule.slots[p].days)}<input type="time" id="t_${p}" value="${v(s.schedule.slots[p].time)}" style="margin-top:8px;max-width:140px"></label>`).join('')}
    <label class="f"><span><input type="checkbox" data-k="approval" ${s.approval !== false ? 'checked' : ''}> 올리기 전에 승인 받기</span></label>
  </div>
  <div class="card"><div class="sec">글·이미지 엔진</div>
    <label class="f"><span>글 모델</span><select data-k="llm.model"><option value="claude-opus-5-5">Claude Opus 5.5 (품질 우선)</option><option value="claude-sonnet-5-5" ${s.llm.model === 'claude-sonnet-5-5' ? 'selected' : ''}>Claude Sonnet 5.5 (빠르고 저렴)</option></select></label>
    <label class="f"><span><input type="checkbox" data-k="llm.web_search" ${s.llm.web_search !== false ? 'checked' : ''}> 쓰기 전에 웹 검색으로 최신 자료 확인</span></label>
    <label class="f"><span>대표 사진 만들기</span><select data-k="images.hero.provider"><option value="openai">OpenAI 이미지</option><option value="gemini" ${s.images.hero.provider === 'gemini' ? 'selected' : ''}>Google Gemini 이미지</option><option value="none" ${s.images.hero.provider === 'none' ? 'selected' : ''}>만들지 않음</option></select></label>
    <div class="sec">카드 디자인</div>
    <div class="row2"><label class="f"><span>카드 위쪽 문구</span><input type="text" data-k="brand.cardLabel" value="${v(s.brand.cardLabel)}"></label><label class="f"><span>카드 아래 계정</span><input type="text" data-k="brand.handle" value="${v(s.brand.handle)}"></label></div>
    <div class="row2"><label class="f"><span>배경색</span><input type="text" data-k="brand.colors.bg" value="${v(s.brand.colors.bg)}" placeholder="#EEF3FB"></label><label class="f"><span>강조색</span><input type="text" data-k="brand.colors.pine" value="${v(s.brand.colors.pine)}" placeholder="#3182F6"></label></div>
    <div class="row2"><label class="f"><span>제목색</span><input type="text" data-k="brand.colors.deep" value="${v(s.brand.colors.deep)}"></label><label class="f"><span>배지색</span><input type="text" data-k="brand.colors.amber" value="${v(s.brand.colors.amber)}"></label></div>
  </div>
  <div class="card"><div class="sec">수익화</div>
    <label class="f"><span>단계</span><select data-k="monetization.stage">
      <option value="pre_adsense">애드센스 승인 전 (신뢰·독창성 우선, 제휴 링크 없음)</option>
      <option value="adsense" ${s.monetization.stage === 'adsense' ? 'selected' : ''}>애드센스 운영 중 (클릭률·체류시간·내부 링크)</option>
      <option value="adpost" ${s.monetization.stage === 'adpost' ? 'selected' : ''}>네이버 애드포스트 (훅·체류·이미지 많이)</option></select></label>
    <label class="f"><span><input type="checkbox" data-k="monetization.internal_links" ${s.monetization.internal_links !== false ? 'checked' : ''}> 관련 글 내부 링크 넣기</span></label>
    <label class="f"><span><input type="checkbox" data-k="monetization.humanize" ${s.monetization.humanize !== false ? 'checked' : ''}> AI 티 다듬기 (im-not-ai 규칙으로 한 번 더 윤문)</span></label>
    <label class="f"><span><input type="checkbox" data-k="monetization.coupang.enabled" ${s.monetization.coupang?.enabled ? 'checked' : ''}> 쿠팡 파트너스 링크 넣기 (승인 전 단계에서는 자동으로 빠져요)</span></label>
    <label class="f"><span>쿠팡 링크 목록 파일</span><input type="text" data-k="monetization.coupang.links_file" value="${v(s.monetization.coupang?.links_file)}" placeholder="sites/아이디/coupang.json"></label>
  </div>
  <div class="card"><div class="sec">이미지</div>
    <label class="f"><span>블로그 본문 이미지</span><select data-k="images.blog_inline">
      <option value="cards">정보 카드 (코드로 그린 도표·단계)</option>
      <option value="photos" ${s.images.blog_inline === 'photos' ? 'selected' : ''}>AI 사진 (사람·현실 장면)</option>
      <option value="mixed" ${s.images.blog_inline === 'mixed' ? 'selected' : ''}>섞어서 (카드 + 사진)</option>
      <option value="none" ${s.images.blog_inline === 'none' ? 'selected' : ''}>대표 사진만</option></select></label>
    <label class="f"><span>인스타 이미지</span><select data-k="images.instagram">
      <option value="cards">정보 카드뉴스 (지금 방식)</option>
      <option value="photo_cards" ${s.images.instagram === 'photo_cards' ? 'selected' : ''}>사진 카드뉴스 (사진 위에 글자 + 정보 카드 섞기)</option></select></label>
    <label class="f"><span>사진 스타일 (영어로 쓰면 더 정확해요)</span><textarea data-k="images.photo_style" placeholder="예: Realistic documentary photo of Korean adults in everyday life, natural light">${v(s.images.photo_style)}</textarea></label>
    <label class="f"><span>글 한 편당 사진 수</span><input type="number" data-k="images.photos" data-type="num" value="${v(s.images.photos ?? 3)}" min="0" max="6"></label>
  </div>
  <div class="card"><div class="sec">앱 카드 (커먼센스)</div>
    <label class="f"><span>앱 종류</span><select data-k="app.kind"><option value="">없음</option><option value="commonsense" ${s.app.kind === 'commonsense' ? 'selected' : ''}>커먼센스 (사회 이슈로 투표 카드 늘리기)</option></select></label>
    <div class="row2"><label class="f"><span>DB 주소 비밀키 이름</span><input type="text" data-k="app.supabase_url_secret" value="${v(s.app.supabase_url_secret || 'SUPABASE_URL')}"></label>
    <label class="f"><span>DB 키 비밀키 이름</span><input type="text" data-k="app.supabase_key_secret" value="${v(s.app.supabase_key_secret || 'SUPABASE_SERVICE_KEY')}"></label></div>
    <div class="row2"><label class="f"><span>카드 표 이름</span><input type="text" data-k="app.table" value="${v(s.app.table || 'cards')}"></label>
    <label class="f"><span>한 번에 만들 후보 수</span><input type="number" data-k="app.count" data-type="num" value="${v(s.app.count || 10)}"></label></div>
    <details><summary class="small muted">고급: 설정 JSON 직접 고치기</summary><textarea id="raw" style="min-height:220px;font-family:monospace;font-size:12px">${esc(JSON.stringify(s, null, 2))}</textarea><button type="button" class="btn" id="rawsave" style="margin-top:8px">JSON으로 저장</button></details>
  </div>
  <div class="sticky-actions" style="grid-column:1/-1"><div class="btns"><button class="btn primary">저장</button><a class="btn" href="#/sites">취소</a></div></div>
  </form>`;
  $('#sf').querySelectorAll('.days input').forEach((i) => { i.onchange = () => i.parentElement.classList.toggle('on', i.checked); });
  const save = async (obj, sid) => { try { await api('sites', { method: 'PUT', body: { id: sid, site: obj } }); SITES = null; toast('저장했어요'); location.hash = '#/sites'; } catch (e) { if (e.message !== 'login') toast(e.message); } };
  $('#rawsave').onclick = () => { try { save(JSON.parse($('#raw').value), isNew ? $('#sid').value : id); } catch { toast('JSON 형식이 잘못됐어요'); } };
  $('#sf').onsubmit = (e) => {
    e.preventDefault();
    $('#sf').querySelectorAll('[data-k]').forEach((el) => {
      const keys = el.dataset.k.split('.');
      let o = s; keys.slice(0, -1).forEach((k) => { o = o[k] = o[k] || {}; });
      const last = keys[keys.length - 1];
      o[last] = el.type === 'checkbox' ? el.checked : el.dataset.type === 'list' ? el.value.split(',').map((x) => x.trim()).filter(Boolean) : el.dataset.type === 'num' ? Number(el.value) || undefined : el.value;
    });
    const picked = (name) => [...$('#sf').querySelectorAll(`input[name="${name}"]:checked`)].map((x) => x.value);
    s.schedule.generate = { days: picked('g'), time: $('#gt').value };
    ['blog', 'threads', 'instagram'].forEach((p) => { s.schedule.slots[p] = { days: picked('d_' + p), time: $('#t_' + p).value }; });
    if (isNew) delete s.id;
    save(s, isNew ? $('#sid').value : id);
  };
}


// ---------- 쿠팡 링크 ----------
async function viewCoupang() {
  shell('coupang', loading());
  const { items } = await api('coupang');
  const need = items.filter((x) => !x.url), have = items.filter((x) => x.url);
  $('#main').innerHTML = `<div class="page-h"><h1>쿠팡 파트너스 링크</h1></div>
  <p class="muted small">쿠팡 파트너스 → <b>링크 생성</b>(상품 주소 붙여넣기)으로 만든 <b>https://link.coupang.com/…</b> 주소를 넣어 주세요. 링크가 필요한 상품은 글을 만들 때 프로그램이 골라서 여기에 올려요. 아직 안 올라간 글이면 링크를 넣는 순간 그 글 본문에도 들어가요.</p>
  <div class="card"><h2>링크 필요 (${need.length})</h2><div class="list">${need.map((x) => `<div class="item" style="align-items:flex-start;flex-wrap:wrap"><div class="t"><b>${esc(x.name)}</b><span class="small muted">쿠팡 검색어: ${esc(x.search || x.name)} · ${esc(x.status || '')}</span></div>
    <div style="display:flex;gap:6px;width:100%;margin-top:6px"><input type="url" placeholder="https://link.coupang.com/a/..." data-key="${esc(x.key)}" style="flex:1"><button class="btn primary small" data-save="${esc(x.key)}">넣기</button><a class="btn small" href="https://www.coupang.com/np/search?q=${encodeURIComponent(x.search || x.name)}" target="_blank" rel="noopener">쿠팡에서 찾기</a></div></div>`).join('') || '<p class="muted small">지금은 필요한 링크가 없어요</p>'}</div></div>
  <div class="card" style="margin-top:14px"><h2>상품 직접 추가</h2><div class="row2"><label class="f"><span>상품 이름(쇼핑몰 이름 그대로)</span><input id="nn"></label><label class="f"><span>쿠팡 파트너스 링크</span><input id="nu" type="url" placeholder="https://link.coupang.com/a/..."></label></div><div class="btns"><button class="btn primary" id="add">추가</button></div></div>
  <div class="card" style="margin-top:14px"><h2>등록된 링크 (${have.length})</h2><div class="list">${have.map((x) => `<div class="item"><div class="t"><b>${esc(x.name)}</b><span class="small muted">${esc(x.url)}</span></div><button class="ghost small" data-del="${esc(x.key)}">빼기</button></div>`).join('')}</div></div>`;
  const post = async (b) => { try { const r = await api('coupang', { method: 'POST', body: b }); toast(r.message || '저장했어요'); setTimeout(viewCoupang, 1200); } catch (e) { if (e.message !== 'login') toast(e.message); } };
  $('#main').querySelectorAll('[data-save]').forEach((b) => { b.onclick = () => { const v = $(`input[data-key="${b.dataset.save}"]`).value.trim(); if (!v) return toast('링크를 넣어 주세요'); post({ action: 'set', key: b.dataset.save, url: v }); }; });
  $('#main').querySelectorAll('[data-del]').forEach((b) => { b.onclick = () => { if (confirm('목록에서 뺄까요?')) post({ action: 'remove', key: b.dataset.del }); }; });
  $('#add').onclick = () => post({ action: 'add', name: $('#nn').value.trim(), url: $('#nu').value.trim() });
}

// ---------- 네이버 키우기: 서이추 후보 + 구매 가이드 링크 ----------
async function viewGrow(sec = 'naver') {
  shell(sec, loading());
  const { neighbors: nb, backlinks: bl, followback: fbAll = [], index: ix = {}, gsc = {}, sseol = {}, engage = {} } = await api('grow');
  const fb = fbAll.filter((x) => !['woodenjoy', 'sisibibi'].includes(x.site)); // 12/17: 우드엔조이, 시시비비는 자동 반하리
  const eg = engage.woodenjoy || {};
  const egItems = (eg.items || []).filter((x) => x.status === '후보');
  const egDone = (eg.items || []).filter((x) => x.status === '승인' || x.status === '달음').slice(-3).reverse();
  const ssItems = ((sseol.woodenjoy || {}).items || []).filter((x) => !x.used_at && !x.skipped);
  const ssUsed = ((sseol.woodenjoy || {}).items || []).filter((x) => x.used_at).slice(-3).reverse();
  const cand = (nb.candidates || []).filter((x) => x.status === '후보');
  const wait = (nb.candidates || []).filter((x) => x.status === '신청 대기');
  const hist = (nb.history || []).slice(-15).reverse();
  const links = (bl.items || []).filter((x) => x.status === '확인 대기');
  const ldone = (bl.items || []).filter((x) => x.status !== '확인 대기').slice(-10).reverse();
  $('#main').innerHTML = `${sec === 'naver' ? `<div class="page-h"><h1>네이버</h1></div>
  <p class="muted small">매일 저녁 8시 43분 예약 작업이 기준에 맞는 블로그 10곳을 골라 자동으로 서로이웃 신청해요. 기준: 최근 2주 안에 집수리, 인테리어, 목공, 육아, 살림 글을 쓴 블로그(대형 포함), 업체, 시공 광고, 체험단 위주 블로그만 제외. 메시지는 사이트 설정의 고정 소개 문구. ${nb.updated ? '후보 갱신 ' + esc(nb.updated) : ''}</p>` : `<div class="page-h"><h1>${sec === 'threads' ? '스레드' : '검색 성적'}</h1></div>${sec === 'threads' ? `<p class="muted small">우드엔조이 스레드는 하루 4개(수다 2, 쿠팡 수다 2)와 구매 가이드 연결 주 2편이 자동으로 나가요. 반하리는 우드엔조이(밤 9시 43분, Claude 앱 브라우저)와 시시비비(밤 10시 13분, 크롬 스하리 참여)가 자동이라, 여기엔 사장님 손이 필요한 것만 보여요.</p>` : `<p class="muted small">구글 성적은 매일, 지난주 요약은 월요일 아침 휴대폰으로 가요. 사장님 할 일은 맨 아래 검색 색인 요청뿐이에요.</p>`}`}
  ${sec === 'naver' ? `<div class="card"><h2>직접 더 보낼 후보 (${cand.length})</h2><div class="list">${cand.map((x) => `<div class="item" style="align-items:flex-start;flex-wrap:wrap"><label style="display:flex;gap:8px;align-items:flex-start;flex:1"><input type="checkbox" data-pick="${esc(x.blog)}" checked><span class="t"><b><a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(x.name || x.blog)}</a></b><span class="small muted">${esc(x.why || '')} · 마지막 글 ${esc(x.lastPostDate || '')}</span>${(x.posts || []).slice(0, 2).map((p) => `<span class="small"><a href="${esc(p.url)}" target="_blank" rel="noopener">${esc(p.title)}</a></span>`).join('')}</span></label>
    <textarea data-msg="${esc(x.blog)}" rows="2" maxlength="400" style="width:100%;margin-top:6px">${esc(x.message || '')}</textarea><button class="ghost small" data-skip="${esc(x.blog)}">건너뛰기</button></div>`).join('') || '<p class="muted small">오늘 후보가 아직 없어요 (매일 저녁 갱신)</p>'}</div>
    ${cand.length ? '<div class="btns" style="margin-top:12px"><button class="btn primary" id="pick">체크한 곳 신청 대기로</button></div>' : ''}</div>` : ''}
  ${sec === 'naver' ? `<div class="card" style="margin-bottom:14px"><h2>신청 대기 (${wait.length}) · 최근 결과</h2><div class="list">${wait.map((x) => `<div class="item"><div class="t"><b>${esc(x.name || x.blog)}</b><span class="small muted">다음 예약 때 보내요</span></div></div>`).join('')}${hist.map((x) => `<div class="item"><div class="t"><b>${esc(x.name || x.blog)}</b><span class="small muted">${esc(x.at || '')} · ${esc(x.result || '')}</span></div></div>`).join('') || (wait.length ? '' : '<p class="muted small">아직 보낸 신청이 없어요</p>')}</div></div>` : ''}
  ${sec === 'naver' ? `<div class="card" style="margin-bottom:14px"><h2>예전 글에 구매 가이드 링크 (${links.length})</h2><p class="muted small">구매 가이드 글이 올라가면, 같은 품목을 다룬 예전 정보 글 끝에 한 줄을 넣어 손님을 보내요. 처음 한 건은 꼭 여기서 확인해 주세요. 그 뒤로는 자동으로 넣어요(사이트 설정의 자동 여부 따름).</p><div class="list">${links.map((x) => `<div class="item" style="align-items:flex-start;flex-wrap:wrap"><div class="t"><b><a href="${esc(x.from_url)}" target="_blank" rel="noopener">${esc(x.from_title)}</a></b><span class="small muted">→ ${esc(x.buy_title)}</span></div>
    <input data-line="${esc(x.id)}" value="${esc(x.line)}" style="width:100%;margin-top:6px"><div class="btns" style="margin-top:6px"><button class="btn primary small" data-ok="${esc(x.id)}">이대로 넣기</button><button class="ghost small" data-no="${esc(x.id)}">안 넣기</button></div></div>`).join('') || '<p class="muted small">확인할 항목이 없어요</p>'}${ldone.map((x) => `<div class="item"><div class="t"><b>${esc(x.from_title)}</b><span class="small muted">${esc(x.status)} ${esc(x.done_at || '')}</span></div></div>`).join('')}</div></div>` : ''}
  ${sec === 'threads' ? `<div class="card" style="margin-bottom:14px" id="engage"><h2 style="display:flex;justify-content:space-between;align-items:center">스레드 댓글 후보 (우드엔조이)<button class="ghost small" id="egre">지금 다시 찾기</button></h2><p class="muted small">하루 한 번 10시 넘어 키워드(${esc(((eg.items || [])[0] || {}).keyword ? [...new Set((eg.items || []).map((x) => x.keyword))].join(', ') : '원목가구, 원목 식탁, 셀프 인테리어, 가구 주문제작, 집수리')})로 스레드 최근 글을 찾아 댓글 초안을 붙여 둬요. 고칠 건 고치고 [이 댓글 달기]를 누른 것만 20분 안에 달려요. 안 누르면 아무것도 안 올라가요.${eg.searched_at ? ' 마지막으로 찾은 때 ' + esc(eg.searched_at) : ''}</p>${eg.error ? `<p class="small" style="color:var(--bad,#b42318)">검색이 안 됐어요: ${esc(eg.error)} (키워드 검색 권한 검수가 끝나면 풀려요)</p>` : ''}<div class="list">${egItems.map((x) => `<div class="item" style="flex-wrap:wrap;align-items:flex-start"><div class="t" style="flex:1 1 100%"><b>@${esc(x.username || '')}</b><span class="small">${esc(x.text)}</span><span class="small muted">키워드 ${esc(x.keyword)} · <a href="${esc(x.permalink || '#')}" target="_blank" rel="noopener">글 보기</a></span></div><textarea data-eg="${esc(x.id)}" rows="2" maxlength="500" style="width:100%;margin-top:6px">${esc(x.draft)}</textarea><div class="btns" style="margin-top:6px"><button class="btn primary small" data-egok="${esc(x.id)}">이 댓글 달기</button><button class="ghost small" data-egskip="${esc(x.id)}">건너뛰기</button></div></div>`).join('') || '<p class="muted small">지금은 후보가 없어요</p>'}</div>${egDone.length ? `<p class="small muted" style="margin-top:8px">최근 단 댓글: ${egDone.map((x) => '@' + esc(x.username) + ' ' + esc(x.reply || x.draft) + (x.status === '승인' ? ' (곧 달림)' : '')).join(' / ')}</p>` : ''}</div>` : ''}
  ${sec === 'threads' ? `<div class="card" style="margin-bottom:14px" id="sseol"><h2 style="display:flex;justify-content:space-between;align-items:center">스레드 썰 소재 (우드엔조이)${ssItems.length ? '<button class="btn primary small" id="takeall">적은 한마디 전부 저장</button>' : ''}</h2><p class="muted small">화제가 된 가구, 집수리 썰을 모아 둬요(한마디 안 단 게 3개 아래로 줄면 8개씩 새로 찾아요). 몇 개든 한마디를 적고 [전부 저장]을 누르면 줄을 서서 하루 하나씩 수다 글 차례(9시나 21시)에 '이런 글 봤어' + 사장님 한마디로 올라가요. 원글 링크는 댓글에 달고, 남의 이야기를 사장님 경험처럼 바꾸지 않아요.</p>${(() => { const q = ssItems.filter((x) => x.take).sort((a, b) => String(a.take_at).localeCompare(String(b.take_at))); return q.length ? `<p class="small" style="margin:8px 0 2px"><b>올라갈 줄 (${q.length})</b> ${q.map((x, i) => `${i + 1}. ${esc(x.title)}`).join(' / ')}</p>` : ''; })()}<div class="list">${ssItems.map((x) => `<div class="item" style="flex-wrap:wrap;align-items:flex-start"><div class="t" style="flex:1 1 100%"><b>${x.take ? '<span class="chip ok">줄 섬</span> ' : ''}${esc(x.title)}</b><span class="small">${esc(x.summary)}</span><span class="small muted">${esc(x.source || '')} · <a href="${esc(x.url)}" target="_blank" rel="noopener">원글 보기</a>${x.why ? ' · ' + esc(x.why) : ''}</span></div><textarea data-take="${esc(x.id)}" rows="2" maxlength="600" placeholder="예: 15년 해 보니까 이건 나무 탓보다 말리는 기간 탓이야" style="width:100%;margin-top:6px">${esc(x.take || '')}</textarea><div class="btns" style="margin-top:6px"><button class="ghost small" data-takeskip="${esc(x.id)}">빼기</button></div></div>`).join('') || '<p class="muted small">아직 소재가 없어요. 아침 8시 넘어 찾아 둬요</p>'}</div>${ssUsed.length ? `<p class="small muted" style="margin-top:8px">최근 올린 것: ${ssUsed.map((x) => esc(x.title)).join(', ')}</p>` : ''}</div>` : ''}
  ${sec === 'threads' ? `<div class="card" style="margin-bottom:14px"><h2 style="display:flex;justify-content:space-between;align-items:center">인포베이 반하리 명단 (${fb.length})${fb.length ? '<button class="btn small" id="fball">전부 완료</button>' : ''}</h2><p class="muted small">인포베이 스하리 모집 글(월, 수, 금, 일)에 댓글 단 사람들이에요. 우드엔조이와 시시비비는 밤에 자동으로 맞팔해서 여기 안 나와요. 이름을 눌러 앱에서 팔로우와 하트 → 완료.</p>${(() => {
    if (!fb.length) return '<p class="muted small">지금은 반하리할 사람이 없어요</p>';
    const acct = { infobay: 'infobay_kr', woodenjoy: 'woodenjoy00', sisibibi: 'sisibibi.note' };
    return [...new Set(fb.map((x) => x.site))].map((sid) => { const xs = fb.filter((x) => x.site === sid); return `<div style="display:flex;align-items:center;gap:10px;margin:14px 0 4px"><h3 style="margin:0">${esc(siteName(sid))} <span class="small muted">@${esc(acct[sid] || sid)} 으로 로그인해서 · ${xs.length}명</span></h3><button class="ghost small" data-fbcopy="${esc(sid)}">피클용 복사</button><button class="btn small" data-fbsite="${esc(sid)}">이 계정 전부 완료</button></div><div class="list">${xs.map((x) => `<div class="item"><div class="t"><b><a href="https://www.threads.com/@${esc(x.user)}" target="_blank" rel="noopener">@${esc(x.user)}</a></b><span class="small muted">${esc(x.at)}</span></div><button class="btn small" data-fb="${esc(x.site)}|${esc(x.user)}">완료</button></div>`).join('')}</div>`; }).join('');
  })()}</div>` : ''}
  ${sec === 'search' ? `<div class="card" style="margin-bottom:14px" id="gsc"><h2>구글 검색 성적 (최근 4주)</h2><p class="muted small">서치 콘솔 자료로 매일 계산해요. 매주 월요일 아침엔 지난주 성적이 휴대폰으로 가요. ${gsc.updated ? '확인 ' + esc(gsc.updated) : ''}</p><div class="small" style="background:var(--soft,#f4f6f8);border-radius:8px;padding:8px 10px;margin:6px 0 4px"><b>누가 뭘 하나</b><br>사장님: 성적은 보기만, '색인 안 된 글'은 아래 검색 색인 카드에서 요청, 사이트맵 알림이 오면 Rank Math 저장<br>Claude: '클릭 적은 글'은 새 제목, '2페이지 글'은 본문 보강본을 만들어 승인 대기에 올려요 → 사장님은 승인만<br><span class="muted">12/18 시시비비 두 글 효과를 보고, 효과가 있으면 매주 월요일 사이트마다 최대 2편씩 자동으로 올려요</span></div>${Object.entries(gsc.sites || {}).map(([sid, g]) => g.error ? `<p class="small">${esc(siteName(sid))}: 불러오기 실패</p>` : `<h3 style="margin:14px 0 4px">${esc(siteName(sid))} <span class="small muted">노출 ${g.impressions28} · 클릭 ${g.clicks28} · 지난주 클릭 ${g.week ? g.week.clicks : 0} (그 전주 ${g.week ? g.week.prev_clicks : 0})</span></h3><p class="small" style="margin:4px 0"><b>먼저 고칠 것</b></p><ol class="small">${(g.fix || []).map((x) => `<li>${esc(x)}</li>`).join('') || '<li>없음</li>'}</ol>${(g.page2 || []).length ? `<p class="small" style="margin:6px 0 2px"><b>2페이지 글 (11~20위)</b></p>${g.page2.map((x) => `<div class="small">· <a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(x.title || x.url)}</a> ${x.position}위, 검색어 '${esc(x.top_query)}'</div>`).join('')}` : ''}${(g.low_ctr || []).length ? `<p class="small" style="margin:6px 0 2px"><b>노출 많은데 클릭 적은 글 (제목 후보)</b></p>${g.low_ctr.map((x) => `<div class="small">· <a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(x.title || x.url)}</a> ${x.position}위, 노출 ${x.impressions} 클릭 ${x.clicks}${x.top_query ? `, 검색어 '${esc(x.top_query)}'` : ''}</div>`).join('')}` : ''}${(g.cannibal || []).length ? `<p class="small" style="margin:6px 0 2px"><b>같은 검색어에 우리 글 여러 편 (클릭 나눠 먹기)</b></p>${g.cannibal.slice(0, 5).map((x) => `<div class="small">· '${esc(x.query)}' 노출 ${x.impressions}: ${x.pages.map((y) => `<a href="${esc(y.url)}" target="_blank" rel="noopener">${esc(y.title || y.url)}</a> ${y.position}위`).join(' / ')}</div>`).join('')}` : ''}${(g.losers || []).length ? `<p class="small" style="margin:6px 0 2px"><b>순위 떨어진 검색어 (전 4주 → 최근 4주)</b></p>${g.losers.slice(0, 5).map((x) => `<div class="small">· '${esc(x.query)}' ${x.before}위 → ${x.after}위, 클릭 ${x.clicks_before} → ${x.clicks_after}</div>`).join('')}` : ''}${(g.decay || []).length ? `<p class="small" style="margin:6px 0 2px"><b>클릭이 30% 넘게 줄어든 글</b></p>${g.decay.slice(0, 5).map((x) => `<div class="small">· <a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(x.title || x.url)}</a> 클릭 ${x.clicks_before} → ${x.clicks_after}</div>`).join('')}` : ''}${(g.new_queries || []).length ? `<p class="small" style="margin:6px 0 2px"><b>새로 노출되기 시작한 검색어</b></p><div class="small">${g.new_queries.slice(0, 8).map((x) => `'${esc(x.query)}' ${x.position}위`).join(', ')}</div>` : ''}`).join('') || '<p class="muted small">아직 자료가 없어요</p>'}</div>` : ''}
  ${sec === 'search' ? `<div class="card" style="margin-bottom:14px" id="idx"><h2>검색 색인 (${(ix.late || []).length})</h2><p class="muted small">발행 4일이 지나도 검색에 안 들어간 글이에요. 주소 복사 → 구글은 서치 콘솔 맨 위 검색창에 붙여 넣고 '색인 생성 요청', 네이버는 서치어드바이저 → 요청 → 웹 페이지 수집에 붙여 넣기 → 요청함을 눌러 주세요. 네이버는 먼저 IndexNow로 한 번 더 자동 알림을 보낸 뒤에만 여기 떠요. ${ix.google_on ? '' : '<b>구글 확인은 아직 꺼져 있어요 (서비스 계정 연결 전)</b>'} ${ix.updated ? '확인 ' + esc(ix.updated) : ''}</p><div class="list">${(() => {
    const late = ix.late || [];
    if (!late.length) return '<p class="muted small">지금은 요청할 글이 없어요</p>';
    const sites = [...new Set(late.map((x) => x.site))];
    const row = (x) => `<div class="item" style="flex-wrap:wrap"><div class="t"><span class="small"><a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(x.title)}</a></span><span class="small muted">${esc(x.state)}</span></div><div class="btns"><button class="ghost small" data-cp="${esc(x.url)}">주소 복사</button><button class="btn small" data-ix="${esc(x.engine)}|${esc(x.url)}">요청함</button></div></div>`;
    return sites.map((sid) => `<h3 style="margin:16px 0 4px">${esc(siteName(sid))}</h3>${[['google', '구글 (서치 콘솔 → 색인 생성 요청)'], ['naver', '네이버 (서치어드바이저 → 웹 페이지 수집)']].map(([eng, label]) => { const xs = late.filter((x) => x.site === sid && x.engine === eng); return xs.length ? `<div style="display:flex;align-items:center;gap:10px;margin:8px 0 2px"><p class="small" style="margin:0"><b>${label}</b> ${xs.length}편</p><button class="btn small" data-ixall="${esc(sid)}|${eng}">전부 요청함</button></div>${xs.map(row).join('')}` : ''; }).join('')}`).join('');
  })()}${(ix.blog_missing || []).length ? `<p class="small muted" style="margin-top:10px">우드엔조이 블로그 글 중 네이버 블로그 검색에 제목으로 안 나오는 글 ${ix.blog_missing.length}편 (블로그는 직접 요청 방법이 없어 참고만): ${ix.blog_missing.slice(0, 5).map((x) => `<a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(x.title)}</a>`).join(', ')}</p>` : ''}</div></div>` : ''}`;
  const post = async (b) => { try { const r = await api('grow', { method: 'POST', body: b }); toast(r.message || '저장했어요'); setTimeout(() => viewGrow(sec), 1200); } catch (e) { if (e.message !== 'login') toast(e.message); } };
  const pk = $('#pick');
  if (pk) pk.onclick = () => post({ action: 'pick', picks: [...$('#main').querySelectorAll('[data-pick]:checked')].map((c) => ({ blog: c.dataset.pick, message: $(`textarea[data-msg="${c.dataset.pick}"]`).value })) });
  $('#main').querySelectorAll('[data-skip]').forEach((b) => { b.onclick = () => post({ action: 'skip', blog: b.dataset.skip }); });
  if ($('#takeall')) $('#takeall').onclick = () => post({ action: 'sseol_takes', site: 'woodenjoy', takes: [...$('#main').querySelectorAll('textarea[data-take]')].map((t) => ({ id: t.dataset.take, take: t.value })) });
  if ($('#egre')) $('#egre').onclick = () => post({ action: 'eg_research', site: 'woodenjoy' });
  $('#main').querySelectorAll('[data-egok]').forEach((b) => { b.onclick = () => post({ action: 'eg_ok', site: 'woodenjoy', id: b.dataset.egok, reply: $('#main').querySelector(`textarea[data-eg="${b.dataset.egok}"]`).value }); });
  $('#main').querySelectorAll('[data-egskip]').forEach((b) => { b.onclick = () => post({ action: 'eg_skip', site: 'woodenjoy', id: b.dataset.egskip }); });
  $('#main').querySelectorAll('[data-takeskip]').forEach((b) => { b.onclick = () => post({ action: 'sseol_skip', site: 'woodenjoy', id: b.dataset.takeskip }); });
  $('#main').querySelectorAll('[data-ok]').forEach((b) => { b.onclick = () => post({ action: 'approve_link', id: b.dataset.ok, message: $(`input[data-line="${b.dataset.ok}"]`).value }); });
  $('#main').querySelectorAll('[data-no]').forEach((b) => { b.onclick = () => post({ action: 'reject_link', id: b.dataset.no }); });
  $('#main').querySelectorAll('[data-fbcopy]').forEach((b) => { b.onclick = async () => {
    const site = b.dataset.fbcopy; const acct = { infobay: 'infobay_kr', woodenjoy: 'woodenjoy00', sisibibi: 'sisibibi.note' }[site] || site;
    const users = fb.filter((x) => x.site === site).map((x) => '@' + x.user);
    const text = `스레드 반하리 작업을 부탁해.\n\n[계정]\n스레드 앱에서 @${acct} 계정으로 바꾼 뒤에 해. 다른 계정으로는 절대 하지 마.\n\n[명단] (내 스하리 글에 먼저 댓글 단 사람들, 총 ${users.length}명)\n${users.join('\n')}\n\n[할 일] 명단의 사람마다 순서대로\n1. 프로필에 들어가서 팔로우 (이미 팔로우 중이면 건너뛰기)\n2. 가장 최근 글 1개에 좋아요\n\n[지킬 것]\n- 명단에 없는 사람은 팔로우, 좋아요 하지 마\n- 댓글, 메시지, 리포스트, 언팔로우는 하지 마\n- 사람마다 30초~1분 쉬고, 한 번에 20명까지만. 남으면 오늘은 멈춰\n- '활동이 제한됐어요', '나중에 다시 시도' 같은 안내가 한 번이라도 뜨면 바로 멈추고 알려줘\n- 계정이 없거나 비공개면 건너뛰어\n\n[끝나면]\n팔로우한 사람, 건너뛴 사람(이유), 못 한 사람을 나눠서 알려줘`;
    try { await navigator.clipboard.writeText(text); toast(`${siteName(site)} 명단 ${users.length}명을 피클 지시문으로 복사했어요`); } catch { prompt('복사하세요', text); }
  }; });
  $('#main').querySelectorAll('[data-fbsite]').forEach((b) => { b.onclick = () => { const site = b.dataset.fbsite; const n = fb.filter((x) => x.site === site).length; if (confirm(`${siteName(site)} 반하리 명단 ${n}명을 모두 완료로 바꿀까요?`)) post({ action: 'fb_all', site }); }; });
  const fa = $('#fball'); if (fa) fa.onclick = () => { if (confirm(`반하리 명단 ${fb.length}명을 모두 완료로 표시할까요? 앱에서 팔로우·하트를 다 누른 뒤에 눌러 주세요.`)) post({ action: 'fb_all' }); };
  $('#main').querySelectorAll('[data-cp]').forEach((b) => { b.onclick = async () => { try { await navigator.clipboard.writeText(b.dataset.cp); toast('주소를 복사했어요'); } catch { prompt('주소를 복사하세요', b.dataset.cp); } }; });
  $('#main').querySelectorAll('[data-ixall]').forEach((b) => { b.onclick = () => { const [site, engine] = b.dataset.ixall.split('|'); if (confirm(`${siteName(site)} ${engine === 'google' ? '구글' : '네이버'} 목록을 전부 요청함으로 바꿀까요?`)) post({ action: 'idx_all', site, engine }); }; });
  $('#main').querySelectorAll('[data-ix]').forEach((b) => { b.onclick = () => { const [engine, ...u] = b.dataset.ix.split('|'); post({ action: 'idx_done', engine, url: u.join('|') }); }; });
  $('#main').querySelectorAll('[data-fb]').forEach((b) => { b.onclick = () => { const [site, user] = b.dataset.fb.split('|'); post({ action: 'fb_done', site, user }); }; });
}

function viewMore() {
  shell('more', `<div class="page-h"><h1>더보기</h1></div><p class="muted small">자주 볼 필요 없는 화면이에요. 필요할 때만 들어오세요.</p>
  <div class="grid g2">${MORE.map(([k, v, d]) => `<a class="card" href="#/${k}" style="color:inherit"><h2>${v}</h2><p class="muted small">${d}</p></a>`).join('')}</div>`);
}

// ---------- 앱 카드 (커먼센스) ----------
async function viewCards(siteId) {
  shell('cards', loading());
  const st = (await sites()).filter((s) => s.app?.kind === 'commonsense');
  if (!st.length) { $('#main').innerHTML = '<div class="empty">앱 카드를 쓰는 사이트가 없어요 (사이트 설정 → 앱 카드)</div>'; return; }
  siteId = siteId || st[0].id;
  const { files } = await api('cards?site=' + siteId);
  const pend = files.flatMap((f) => f.items.map((it, i) => ({ ...it, file: f.name, i }))).filter((x) => x.status === 'pending');
  const done = files.flatMap((f) => f.items).filter((x) => x.status !== 'pending').slice(-20).reverse();
  const txt = (row) => Object.entries(row).map(([k, v]) => `<span class="small muted">${esc(k)}</span> ${esc(v)}`).join('<br>');
  $('#main').innerHTML = `<div class="page-h"><h1>앱 카드 후보</h1><button class="btn" id="collect">이슈 모아서 새 후보 만들기</button></div>
  <p class="muted small">최근 사회 이슈에서 의견이 갈릴 만한 생활 상황을 골라 카드 후보로 만들어요 (월·목 오전 자동). 승인한 카드만 앱에 추가돼요.</p>
  <div class="card"><div class="list">${pend.map((x, k) => `<div class="item" style="align-items:flex-start"><div class="t">${txt(x.row)}<br><span class="small muted">이슈: ${esc(x.issue)} ${x.source?.url ? `· <a href="${esc(x.source.url)}" target="_blank" rel="noopener">출처</a>` : ''} · ${esc(x.why)}</span></div>
    <div class="seg" style="margin:0" data-k="${k}"><button type="button" data-v="approved">추가</button><button type="button" data-v="rejected">빼기</button></div></div>`).join('') || '<div class="empty">승인 기다리는 후보가 없어요</div>'}</div>
    ${pend.length ? '<div class="btns" style="margin-top:12px"><button class="btn" id="allAdd">모두 추가</button><button class="btn primary" id="save">고른 대로 앱에 반영</button></div>' : ''}</div>
  <div class="card" style="margin-top:14px"><h2>최근 처리</h2><div class="list">${done.map((x) => `<div class="item"><div class="t small">${txt(x.row)}</div>${x.status === 'inserted' ? '<span class="chip ok">앱에 추가됨</span>' : x.status === 'approved' ? '<span class="chip brand">추가 대기</span>' : x.status === 'error' ? `<span class="chip bad" title="${esc(x.error)}">오류</span>` : '<span class="chip">뺌</span>'}</div>`).join('') || '<p class="muted small">없음</p>'}</div></div>`;
  const pick = {};
  $('#main').querySelectorAll('.seg[data-k]').forEach((sg) => { sg.onclick = (e) => { const b = e.target.closest('button'); if (!b) return; [...sg.children].forEach((c) => c.classList.toggle('on', c === b)); pick[sg.dataset.k] = b.dataset.v; }; });
  if ($('#allAdd')) $('#allAdd').onclick = () => {
    $('#main').querySelectorAll('.seg[data-k]').forEach((sg) => { [...sg.children].forEach((c) => c.classList.toggle('on', c.dataset.v === 'approved')); pick[sg.dataset.k] = 'approved'; });
    toast(`${pend.length}개 모두 '추가'로 골랐어요. 뺄 것만 '빼기'로 바꾸고 '고른 대로 앱에 반영'을 눌러 주세요`);
  };
  if ($('#save')) $('#save').onclick = async () => {
    const decisions = Object.entries(pick).map(([k, v]) => ({ file: pend[k].file, i: pend[k].i, status: v }));
    if (!decisions.length) return toast('추가/빼기를 골라 주세요');
    try { await api('cards', { method: 'POST', body: { site: siteId, decisions } }); toast('반영 중이에요. 1~2분 뒤 앱에 추가돼요'); setTimeout(() => viewCards(siteId), 2500); } catch (e) { if (e.message !== 'login') toast(e.message); }
  };
  $('#collect').onclick = async () => { try { await api('cards', { method: 'POST', body: { site: siteId, mode: 'collect' } }); toast('이슈를 모으는 중이에요. 3~5분 뒤 새로고침하세요'); } catch (e) { if (e.message !== 'login') toast(e.message); } };
}

// ---------- 연결 가이드 ----------
function viewGuide() {
  shell('guide', `<div class="page-h"><h1>연결 가이드</h1></div><div class="grid g2 guide">
  <div class="card"><h2>0. 비밀키 넣는 곳</h2><ol><li>GitHub 저장소 → <b>Settings</b> → <b>Secrets and variables</b> → <b>Actions</b></li><li><b>New repository secret</b> → 이름(Name)과 값(Secret) 넣고 <b>Add secret</b></li><li>사이트 설정에는 <b>비밀키 이름</b>만 적어요. 값은 GitHub에만 있어요</li></ol></div>
  <div class="card"><h2>1. Claude API 키 (글쓰기)</h2><ol><li>console.anthropic.com 가입 → <b>Billing</b>에서 결제 수단 등록</li><li><b>API Keys</b> → <b>Create Key</b> → 복사</li><li>GitHub 비밀키 이름 <code>ANTHROPIC_API_KEY</code></li></ol><p class="small muted">글 한 편에 대략 수십~수백 원 (모델·웹 검색 횟수에 따라)</p></div>
  <div class="card"><h2>2. 이미지 API 키 (대표 사진)</h2><ol><li><b>OpenAI</b>: platform.openai.com → Billing 등록 → API keys → 비밀키 이름 <code>OPENAI_API_KEY</code></li><li>또는 <b>Gemini</b>: aistudio.google.com → Get API key → 비밀키 이름 <code>GEMINI_API_KEY</code></li><li>사이트 설정 → 글·이미지 엔진에서 고르기</li></ol></div>
  <div class="card"><h2>3. 워드프레스 연결</h2><ol><li>워드프레스 관리자 → <b>사용자 → 프로필</b> 맨 아래 <b>애플리케이션 비밀번호</b></li><li>이름에 <code>studio</code> 입력 → <b>새 애플리케이션 비밀번호 추가</b> → 나온 비밀번호 복사 (띄어쓰기 포함 그대로)</li><li>GitHub 비밀키 이름 예: <code>WP_FORSMARTLIFE_PASS</code></li><li>사이트 설정 → 블로그: 종류 워드프레스, 사용자명(로그인 아이디), 비밀키 이름 적기</li></ol><p class="small muted">보안 플러그인이 REST API를 막으면 연결이 안 돼요. 그때 화면을 캡처해 주세요.</p></div>
  <div class="card"><h2>4. 인스타 토큰 (계정마다)</h2><ol><li>developers.facebook.com → 내 앱 → 인스타용 앱 → <b>앱 역할 → 역할</b> → <b>Instagram 테스터</b>로 계정 추가</li><li>instagram.com 그 계정 로그인 → 설정 → 앱 및 웹사이트 → 테스터 초대 수락</li><li>앱 → Instagram API 설정 → <b>계정 추가</b> → <b>토큰 생성</b> → 복사</li><li>GitHub 비밀키 이름 예: <code>IG_TOKEN_INFOBAY</code> (사이트 설정의 이름과 같게)</li></ol></div>
  <div class="card"><h2>5. 스레드 토큰 (계정마다)</h2><ol><li>스레드용 앱 → 앱 역할 → <b>Threads 테스터</b>로 계정 추가 → threads.com 설정 → 웹사이트 권한 → 초대 수락</li><li>GitHub Actions → <b>스레드 토큰 발급</b> 순서대로 (code 붙여넣기)</li><li>계정이 여러 개면 비밀키 이름을 계정별로: 예 <code>THREADS_TOKEN_INFOBAY</code></li></ol><p class="small muted">토큰은 60일마다 자동 연장돼요 (토큰 연장 작업)</p>
    <h3 style="margin-top:12px">스레드 로그인 주소 만들기</h3><p class="small muted">Meta 개발자 앱 → 사용 사례 → Threads API 액세스 → 설정에 있는 <b>Threads 앱 ID</b>(숫자)를 넣으면 성과 보기 권한까지 들어간 로그인 주소가 열려요. 먼저 threads.com에 연결할 계정으로 로그인해 두세요.</p>
    <div style="display:flex;gap:6px"><input id="thapp" placeholder="Threads 앱 ID" style="flex:1"><button class="btn primary small" id="thgo">로그인 주소 열기</button></div></div>
  <div class="card"><h2>6. 네이버 블로그 (uplika)</h2><ol><li>uplika.com → 연결 → Naver Blog → 크롬 확장 설치</li><li>API 키 → GitHub 비밀키 <code>UPLIKA_API_KEY</code></li><li>네이버 글은 크롬이 켜져 있을 때 올라가요</li></ol></div>
  <div class="card"><h2>7. 이 관리화면 (Vercel)</h2><ol><li>vercel.com → <b>Add New → Project</b> → GitHub 저장소 선택</li><li><b>Root Directory</b>를 <code>studio</code>로</li><li><b>Environment Variables</b>: <code>ADMIN_PASSWORD</code>(로그인 비밀번호), <code>GITHUB_TOKEN</code>(저장소 권한 토큰), <code>GITHUB_REPO</code></li><li>Deploy</li></ol></div>
  <div class="card"><h2>9. 커먼센스 앱 DB (카드 늘리기)</h2><ol><li>supabase.com → 커먼센스 프로젝트 → <b>Project Settings → API</b></li><li><b>Project URL</b> → GitHub 비밀키 <code>SUPABASE_URL</code></li><li><b>service_role</b> 키 → 비밀키 <code>SUPABASE_SERVICE_KEY</code> (이 키는 절대 다른 곳에 붙여넣지 마세요)</li></ol></div>
  <div class="card"><h2>8. GitHub 설정 한 가지</h2><ol><li>저장소 → Settings → Actions → General</li><li>맨 아래 <b>Workflow permissions</b> → <b>Allow GitHub Actions to create and approve pull requests</b> 체크 → Save</li></ol><p class="small muted">이게 꺼져 있으면 '승인 대기'가 만들어지지 않아요</p></div>
  <div class="card"><h2>10. 휴대폰 알림 (ntfy)</h2><ol><li>휴대폰에 <b>ntfy</b> 앱 설치 → + 버튼 → 남이 짐작 못 할 주제 이름으로 구독 (서버는 기본 ntfy.sh)</li><li>같은 이름을 GitHub 비밀키 <code>NTFY_TOPIC</code> 에 저장</li><li>오는 알림: 작업 실패, 아침 8시 할 일 요약, 저녁 8시 컴퓨터 켜 두기, 반하리 명단, 서이추 결과</li></ol><p class="small muted">주제 이름을 아는 사람은 누구나 알림을 볼 수 있어서 비밀번호처럼 다뤄요</p></div>
  <div class="card"><h2>11. 매일 켜 둘 것</h2><ol><li><b>20:43</b> 네이버 서이추 자동 신청: 크롬 + 업리카 확장</li><li><b>21:43</b> 우드엔조이 반하리: Claude 데스크톱 앱, <b>22:13</b> 시시비비 스하리: 크롬</li><li>네이버 블로그 글 올리기도 크롬 업리카 확장이 켜져 있을 때 나가요</li></ol><p class="small muted">꺼져 있으면 그날은 건너뛰고 다음 날 다시 해요</p></div>
  <div class="card"><h2>12. 스레드 자동화 (12/17 기준)</h2><ol><li>우드엔조이: 하루 수다 2(09:00, 21:00) + 쿠팡 수다 2(12:40, 19:40) + 구매 가이드 연결 주 2편, 반하리는 밤 21:43 Claude 앱 브라우저로 자동</li><li>시시비비: 밤 22:13 크롬에서 스하리 모집 글 참여 + 맞팔 자동 (하루 10명)</li><li>인포베이: 사건형 블로그 연결 글, 반하리는 스레드 화면 명단 보고 직접</li><li>성적은 월요일 주간 성적표에 팔로워 증감으로 와요</li></ol></div>
  <div class="card"><h2>13. 네이버 (서이추, 클립, 구매 가이드)</h2><ol><li>서이추: 매일 20:43 기준에 맞는 블로그 10곳 자동 신청 (육아·살림·대형 포함, 업체·광고·체험단 제외). 소개 문구는 사이트 설정 <code>neighbors.message</code></li><li>네이버 클립: 인스타 릴스가 올라가면 같은 영상이 클립에도 올라가고 블로그 글 링크가 붙어요 (업리카에 클립 연결됨)</li><li>구매 가이드 링크: 구매 가이드 글이 올라가면 같은 품목 예전 글 끝에 한 줄. 첫 1건만 네이버 화면에서 확인</li></ol></div>
  <div class="card"><h2>14. 경험 기록과 사진</h2><ol><li>글에 들어가는 현장 경험은 <code>topics/experience.md</code> 에 사장님이 맞다고 한 것만 써요</li><li>새 경험 문장이 생기면 '내가 할 일'에 확인 요청이 떠요. Claude 에게 맞는지만 알려 주세요</li><li>현장 사진이 생기면 <b>만들기</b> → 사진으로 글쓰기 (없으면 생성 이미지 + AI 표시로 발행)</li></ol></div>
  <div class="card"><h2>15. 검색 색인 자동 확인 (구글)</h2><ol><li>console.cloud.google.com → 위쪽 프로젝트 선택 (Gemini 키 만든 프로젝트도 괜찮아요)</li><li>API 및 서비스 → 라이브러리 → <b>Google Search Console API</b> → 사용</li><li>IAM 및 관리자 → 서비스 계정 → <b>서비스 계정 만들기</b> → 이름 <code>gsc-checker</code> → 역할은 비워 두고 완료</li><li>만든 계정 → <b>키</b> 탭 → 키 추가 → 새 키 만들기 → JSON → 파일이 내려받아져요</li><li>그 파일을 메모장으로 열어 전체 내용을 GitHub 비밀키 <code>GSC_SA_JSON</code> 에 붙여 넣기 (다른 곳엔 붙여 넣지 마세요)</li><li>서치 콘솔 → 사이트마다(시시비비, myinfobay, forsmartlife) 설정 → 사용자 및 권한 → 사용자 추가 → 파일 안 <code>client_email</code> 주소 → 권한 <b>전체</b></li></ol><p class="small muted">구글은 조회만 자동이에요. 안 들어간 글은 검색 성적 → 검색 색인에 떠요</p></div>
  <div class="card"><h2>16. 관리화면 배포 연결 (Vercel)</h2><ol><li>vercel.com → 관리화면 프로젝트 → Settings → Git</li><li>Deploy Hooks → 이름 <code>studio</code>, 브랜치 <code>main</code> → Create Hook</li><li>나온 주소를 복사해 GitHub 비밀키 <code>VERCEL_DEPLOY_HOOK</code> 에 붙여 넣기 (다른 곳엔 붙여 넣지 마세요)</li></ol><p class="small muted">관리화면이 바뀐 때만 배포해서 하루 배포 한도를 넘지 않아요</p></div>
  </div>`);
  const ta = $('#thapp'), tg = $('#thgo');
  if (ta && tg) {
    try { ta.value = localStorage.getItem('thapp') || ''; } catch (e) { /* 저장 안 돼도 괜찮아요 */ }
    tg.onclick = () => {
      const id = ta.value.trim();
      if (!/^\d{6,}$/.test(id)) return toast('숫자로 된 Threads 앱 ID를 넣어 주세요');
      try { localStorage.setItem('thapp', id); } catch (e) { /* 무시 */ }
      window.open(`https://threads.net/oauth/authorize?client_id=${id}&redirect_uri=${encodeURIComponent('https://example.com/')}&scope=threads_basic,threads_content_publish,threads_read_replies,threads_manage_replies,threads_manage_insights&response_type=code`, '_blank', 'noopener');
    };
  }
}

// ---------- 라우터 ----------
async function route() {
  const h = location.hash.replace(/^#\/?/, '') || 'home';
  const [page, arg] = [h.split('/')[0], decodeURIComponent(h.split('/').slice(1).join('/'))];
  try {
    if (!(await (await fetch('/api/auth')).json()).ok) return renderLogin();
    if (page === 'review') return arg ? viewReview(arg) : viewReviewList();
    if (page === 'create') return viewCreate();
    if (page === 'ideas') return viewIdeas(arg || undefined);
    if (page === 'trends') return viewTrends();
    if (page === 'schedule') return viewSchedule();
    if (page === 'cards') return viewCards(arg);
    if (page === 'coupang') return viewCoupang();
    if (page === 'grow' || page === 'naver') return viewGrow('naver');
    if (page === 'threads') return viewGrow('threads');
    if (page === 'search') return viewGrow('search');
    if (page === 'more') return viewMore();
    if (page === 'sites') return arg ? viewSite(arg) : viewSites();
    if (page === 'usage') return viewUsage(arg);
    if (page === 'guide') return viewGuide();
    return viewHome();
  } catch (e) { if (e.message !== 'login') { const m = $('#main'); if (m) m.innerHTML = `<div class="empty">문제가 생겼어요: ${esc(e.message)}</div>`; } }
}
window.addEventListener('hashchange', route);
route();
