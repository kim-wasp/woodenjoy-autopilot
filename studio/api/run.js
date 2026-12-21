// 글 만들기·글감 추천 실행, 최근 실행 상태
const { REPO, MOCK, gh, guard, send, body } = require('./_lib');

const NAMES = { 'studio-generate.yml': '글 만들기', 'studio-publish.yml': '업로드' };
module.exports = guard(async (req, res) => {
  if (req.method === 'POST') {
    const b = await body(req);
    if (b.upload) {  // 사진으로 글쓰기: 브라우저에서 줄인 사진 한 장씩 저장소 uploads/ 에 올려요
      const { batch, name, data } = b.upload;
      if (!/^[0-9a-z-]{6,40}$/.test(batch || '') || !/^[0-9]{2}\.jpg$/.test(name || '')) return send(res, 400, { error: '사진 정보가 이상해요' });
      if (!data || data.length > 3_000_000) return send(res, 400, { error: '사진이 너무 커요' });
      if (!MOCK) await gh('PUT', `/repos/${REPO}/contents/uploads/${batch}/${name}`, { message: `사진 올리기 ${batch}/${name}`, content: data, branch: 'main' });
      return send(res, 200, { ok: true, path: `uploads/${batch}` });
    }
    const { site, topic = '', notes = '', mode = 'post', view = '', photos = '' } = b;
    if (!site) return send(res, 400, { error: '사이트를 고르세요' });
    const ph = /^uploads\/[0-9a-z-]+$/.test(photos) ? photos : '';
    // 12/21 사장님: 글감 골라 견해까지 썼는데 만들기에도 승인 대기에도 없음 → 요청을 먼저 저장소에 기록하고(견해 글이 사라지지 않게) 실행해요.
    //   실행이 안 붙거나 실패하면 tick 이 다시 시작해요 (최대 3번).
    let rid = '';
    if (mode === 'post' && !MOCK) {
      rid = `${new Date().toISOString().replace(/[-:T]/g, '').slice(0, 12)}-${site}-${Math.random().toString(36).slice(2, 6)}`;
      const rec = { id: rid, site, topic, notes, view, photos: ph, at: new Date().toISOString(), tries: 1 };
      await gh('PUT', `/repos/${REPO}/contents/requests/${rid}.json`, { message: `만들기 요청: ${site} ${topic.slice(0, 40)}`, content: Buffer.from(JSON.stringify(rec, null, 2)).toString('base64'), branch: 'main' });
    }
    try {
      if (!MOCK) await gh('POST', `/repos/${REPO}/actions/workflows/studio-generate.yml/dispatches`, { ref: 'main', inputs: { site, topic, notes, mode, redo_branch: '', view, photos: ph, req: rid } });
    } catch (e) {
      if (rid) return send(res, 200, { ok: true, message: `요청은 저장했어요. 실행 시작이 안 돼서(${e.message}) 잠시 뒤 자동으로 다시 시작해요` });
      throw e;
    }
    return send(res, 200, { ok: true, req: rid });
  }
  if (MOCK) return send(res, 200, { runs: [{ name: '글 만들기', status: 'completed', conclusion: 'success', created: new Date().toISOString(), url: '#' }] });
  const out = [];
  for (const wf of Object.keys(NAMES)) {
    const j = await gh('GET', `/repos/${REPO}/actions/workflows/${wf}/runs?per_page=6`).catch(() => ({ workflow_runs: [] }));
    for (const r of j.workflow_runs) out.push({ name: NAMES[wf], event: r.event, status: r.status, conclusion: r.conclusion, created: r.created_at, url: r.html_url });
  }
  out.sort((a, b) => b.created.localeCompare(a.created));
  const rq = await gh('GET', `/repos/${REPO}/contents/requests?ref=main`).catch(() => []);
  const pending = [];
  for (const f of (Array.isArray(rq) ? rq : []).filter((x) => x.name.endsWith('.json')).slice(-10)) {
    const j = await gh('GET', `/repos/${REPO}/contents/requests/${f.name}?ref=main`).catch(() => null);
    if (j && j.content) { try { const d = JSON.parse(Buffer.from(j.content, 'base64').toString('utf8')); pending.push({ id: d.id, site: d.site, topic: d.topic, at: d.at, tries: d.tries || 1, last_error: d.last_error || '' }); } catch (e) { /* 건너뜀 */ } }
  }
  send(res, 200, { runs: out.slice(0, 10), pending });
});
