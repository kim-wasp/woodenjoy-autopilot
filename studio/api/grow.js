// 네이버 키우기: 서이추 후보 고르기 + 예전 글에 구매 가이드 링크 달기 승인
// 후보와 링크 목록은 매일 저녁 Claude 예약 작업이 채우고, 사장님이 고른 것만 다음 예약 때 실제로 보내요
const { guard, send, body, readJson, writeFile } = require('./_lib');

const NB = 'status/neighbors.json';
const BL = 'status/backlinks.json';
const TR = 'status/threads_replied.json';
const IX = 'status/index.json';
const GR = 'status/gsc_report.json';
const SS = 'status/threads_sseol.json';
const EG = 'status/threads_engage.json';

module.exports = guard(async (req, res) => {
  const nb = (await readJson(NB)) || { candidates: [], history: [] };
  const bl = (await readJson(BL)) || { items: [] };
  const tr = (await readJson(TR)) || {};
  if (req.method === 'GET') {
    const fb = Object.entries(tr).flatMap(([site, r]) => Object.entries((r && r.follow_back) || {}).map(([user, at]) => ({ site, user, at })));
    const ix = (await readJson(IX)) || {};
    const gr = (await readJson(GR)) || {};
    const ss = (await readJson(SS)) || {};
    const eg = (await readJson(EG)) || {};
    return send(res, 200, { engage: eg, sseol: ss, gsc: gr, index: { late: ix.late || [], blog_missing: ix.blog_missing || [], updated: ix.updated, google_on: ix.google_on }, neighbors: nb, backlinks: bl, followback: fb.sort((a, b) => String(b.at).localeCompare(String(a.at))) });
  }
  const body0 = await body(req);
  const { action, blog, message, picks = [], id, site, user } = body0;
  const now = new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 16).replace('T', ' ');
  if (action === 'sseol_takes') {
    // 12/12: 여러 소재의 한마디를 한 번에 저장 (하루 하나씩 올라가요)
    const ss = (await readJson(SS)) || {};
    let n = 0;
    for (const { id: iid, take } of body0.takes || []) {
      const it = ((ss[site] || {}).items || []).find((x) => x.id === iid);
      const t = String(take || '').trim();
      if (!it || it.used_at || t === (it.take || '')) continue;
      if (t) { it.take = t.slice(0, 600); it.take_at = it.take_at || now; } else { delete it.take; delete it.take_at; }
      n++;
    }
    if (n) await writeFile(SS, JSON.stringify(ss, null, 2) + '\n', `썰 소재 한마디 ${n}개`);
    const q = ((ss[site] || {}).items || []).filter((x) => x.take && !x.used_at && !x.skipped).length;
    return send(res, 200, { ok: true, message: `${n}개 저장했어요. 올라갈 줄에 ${q}개, 하루 하나씩 올라가요` });
  }
  if (action === 'sseol_take' || action === 'sseol_skip') {
    // 12/12 스레드 썰 소재: 사장님 한마디 저장 (다음 수다 글 차례에 먼저 올라가요) 또는 빼기
    const ss = (await readJson(SS)) || {};
    const it = ((ss[site] || {}).items || []).find((x) => x.id === id);
    if (!it) return send(res, 404, { error: '소재를 못 찾았어요. 새로고침해 주세요' });
    if (action === 'sseol_skip') it.skipped = now; else { const t = String(body0.take || '').trim(); if (!t) return send(res, 400, { error: '한마디를 적어 주세요' }); it.take = t.slice(0, 600); it.take_at = now; }
    await writeFile(SS, JSON.stringify(ss, null, 2) + '\n', action === 'sseol_skip' ? '썰 소재 빼기' : '썰 소재 한마디');
    return send(res, 200, { ok: true, message: action === 'sseol_skip' ? '뺐어요' : '저장했어요. 다음 수다 글 차례(9시나 21시)에 올라가요' });
  }
  if (action === 'eg_research') {
    // 12/13 검수 녹화용: 오늘 찾은 기록을 지워 다음 차례(20분 안)에 다시 찾게
    const eg = (await readJson(EG)) || {};
    eg[site] = eg[site] || { items: [] };
    delete eg[site].searched_at;
    await writeFile(EG, JSON.stringify(eg, null, 2) + '\n', '댓글 후보 다시 찾기');
    return send(res, 200, { ok: true, message: '20분 안에 다시 찾아요' });
  }
  if (action === 'eg_ok' || action === 'eg_skip') {
    // 12/13 스레드 댓글 후보: 사장님이 누른 것만 다음 차례(20분 안)에 달아요
    const eg = (await readJson(EG)) || {};
    const it = ((eg[site] || {}).items || []).find((x) => x.id === id);
    if (!it || it.status !== '후보') return send(res, 404, { error: '후보를 못 찾았어요. 새로고침해 주세요' });
    if (action === 'eg_skip') it.status = '건너뜀';
    else { const t = String(body0.reply || '').trim(); if (!t) return send(res, 400, { error: '댓글을 적어 주세요' }); it.reply = t.slice(0, 500); it.status = '승인'; it.approved_at = now; }
    await writeFile(EG, JSON.stringify(eg, null, 2) + '\n', action === 'eg_skip' ? '댓글 후보 건너뜀' : '댓글 후보 승인');
    return send(res, 200, { ok: true, message: action === 'eg_skip' ? '건너뛰었어요' : '승인했어요. 20분 안에 달려요' });
  }
  if (action === 'fb_done') {
    // 반하리 끝낸 사람은 명단에서 빼고 기록만 남겨요
    const r = tr[site] || {};
    if (r.follow_back && r.follow_back[user]) {
      r.followed_back = r.followed_back || {};
      r.followed_back[user] = now;
      delete r.follow_back[user];
      await writeFile(TR, JSON.stringify(tr, null, 2) + '\n', `반하리 완료 @${user}`);
    }
    return send(res, 200, { ok: true, message: `@${user} 반하리 완료로 표시했어요` });
  }
  if (action === 'idx_all') {
    // 한 사이트의 구글 또는 네이버 목록을 한 번에 요청함으로
    const ix = (await readJson(IX)) || {};
    const key = body0.engine === 'naver' ? 'n_requested' : 'g_requested';
    const hit = (ix.late || []).filter((x) => x.site === body0.site && x.engine === body0.engine);
    for (const x of hit) { const r = (ix.posts || {})[x.url]; if (r) r[key] = now; }
    ix.late = (ix.late || []).filter((x) => !(x.site === body0.site && x.engine === body0.engine));
    if (hit.length) await writeFile(IX, JSON.stringify(ix, null, 2) + '\n', `색인 요청함 ${hit.length}편 표시`);
    return send(res, 200, { ok: true, message: `${hit.length}편을 요청함으로 표시했어요. 며칠 뒤 다시 확인해요` });
  }
  if (action === 'idx_done') {
    // 사장님이 서치 콘솔/서치어드바이저에서 요청한 글: 할 일에서 빼고 다음 확인 때 결과만 봐요
    const ix = (await readJson(IX)) || {};
    const r = (ix.posts || {})[body0.url];
    if (r) {
      r[body0.engine === 'naver' ? 'n_requested' : 'g_requested'] = now;
      ix.late = (ix.late || []).filter((x) => !(x.url === body0.url && x.engine === body0.engine));
      await writeFile(IX, JSON.stringify(ix, null, 2) + '\n', '색인 요청함 표시');
    }
    return send(res, 200, { ok: true, message: '요청함으로 표시했어요. 며칠 뒤 다시 확인해요' });
  }
  if (action === 'fb_all') {
    // 반하리 명단 전부 완료 (12/2 사장님 요청). site 를 주면 그 계정만
    let n = 0;
    for (const [sid, r] of Object.entries(tr)) {
      if (!r || !r.follow_back || (site && sid !== site)) continue;
      r.followed_back = r.followed_back || {};
      for (const u of Object.keys(r.follow_back)) { r.followed_back[u] = now; n++; }
      r.follow_back = {};
    }
    if (n) await writeFile(TR, JSON.stringify(tr, null, 2) + '\n', `반하리 ${n}명 한꺼번에 완료`);
    return send(res, 200, { ok: true, message: n ? `${n}명 모두 완료로 표시했어요` : '완료할 사람이 없어요' });
  }
  if (action === 'pick') {
    // picks: [{blog, message}] 체크한 블로그만 '신청 대기'로
    let n = 0;
    for (const p of picks) {
      const c = (nb.candidates || []).find((x) => x.blog === p.blog);
      if (!c || c.status !== '후보') continue;
      const msg = String(p.message || c.message || '').trim().slice(0, 400);
      if (!msg) continue;
      c.message = msg; c.status = '신청 대기'; c.picked_at = now; n++;
    }
    await writeFile(NB, JSON.stringify(nb, null, 2) + '\n', `서이추 ${n}곳 신청 대기`);
    return send(res, 200, { ok: true, message: `${n}곳을 신청 대기로 올렸어요. 오늘 저녁 예약 작업 때 한 곳씩 보내요` });
  }
  if (action === 'skip') {
    const c = (nb.candidates || []).find((x) => x.blog === blog);
    if (c) c.status = '건너뜀';
    await writeFile(NB, JSON.stringify(nb, null, 2) + '\n', '서이추 후보 건너뜀');
    return send(res, 200, { ok: true });
  }
  if (action === 'approve_link' || action === 'reject_link') {
    const it = (bl.items || []).find((x) => x.id === id);
    if (!it) return send(res, 404, { error: '항목을 못 찾았어요' });
    if (action === 'approve_link') {
      it.status = '승인'; it.approved_at = now;
      if (message) it.line = String(message).trim().slice(0, 200);
    } else it.status = '안 함';
    await writeFile(BL, JSON.stringify(bl, null, 2) + '\n', `구매 가이드 링크 ${it.status}`);
    return send(res, 200, { ok: true, message: action === 'approve_link' ? '승인했어요. 다음 예약 작업 때 그 글에 한 줄을 넣어요' : '이 글은 건드리지 않을게요' });
  }
  send(res, 400, { error: '알 수 없는 요청' });
});
