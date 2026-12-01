// 승인 대기 목록·자세히 보기·승인/다시 만들기/버리기
const { REPO, MOCK, gh, guard, send, body, readJson, readFile, listDir, writeFile, rawUrl } = require('./_lib');

async function openPRs() {
  const prs = await gh('GET', `/repos/${REPO}/pulls?state=open&per_page=50`);
  return prs.filter((p) => p.head.ref.startsWith('studio/'));
}
function dirOfBranch(ref) { return 'content/' + ref.replace(/^studio\//, ''); }

async function detail(dir, ref) {
  const post = await readJson(`${dir}/post.json`, ref);
  if (!post) return null;
  const qa = await readJson(`${dir}/cards/qa.json`, ref);
  const files = await listDir(dir, ref);
  const has = (n) => files.some((f) => f.name === n);
  let html = has('article.html') ? await readFile(`${dir}/article.html`, ref) : null;
  if (html) html = html.replace(/src="(hero\.jpg|photo\d+\.jpg|cards\/\d+\.jpg)"/g, (_, f) => `src="${rawUrl(`${dir}/${f}`, ref)}"`);
  return {
    dir, post, html,
    hero: has('hero.jpg') ? rawUrl(`${dir}/hero.jpg`, ref) : null,
    cards: (qa && qa.files ? qa.files : []).map((f) => rawUrl(`${dir}/cards/${f}`, ref)),
    article_md: has('article.md') ? await readFile(`${dir}/article.md`, ref) : null,
  };
}

module.exports = guard(async (req, res) => {
  const q = req.query || {};
  if (req.method === 'GET' && !q.n) {
    if (MOCK) {
      const out = [];
      for (const s of await listDir('content')) for (const d of await listDir(`content/${s.name}`)) {
        const p = await readJson(`content/${s.name}/${d.name}/post.json`);
        if (p && p.status === 'draft') out.push({ n: `content/${s.name}/${d.name}`, site: s.name, title: p.title, ok: !!(p.checks && p.checks.ok), issues: (p.checks || {}).issues || [], created: p.created_at });
      }
      return send(res, 200, { items: out });
    }
    const items = (await openPRs()).map((p) => ({ n: p.number, site: p.head.ref.split('/')[1], title: p.title.replace(/^\[[^\]]+\]\s*\[[^\]]+\]\s*/, ''), ok: !p.title.startsWith('[점검 실패]'), created: p.created_at, url: p.html_url }));
    return send(res, 200, { items });
  }
  if (req.method === 'GET') {
    if (MOCK) return send(res, 200, await detail(q.n, 'main'));
    const pr = await gh('GET', `/repos/${REPO}/pulls/${Number(q.n)}`);
    const d = await detail(dirOfBranch(pr.head.ref), pr.head.sha);
    return send(res, 200, { ...d, pr: { n: pr.number, url: pr.html_url, branch: pr.head.ref } });
  }
  // POST: approve | reject | redo | opinion
  const { n, action, notes = '', topic = '' } = await body(req);
  if (MOCK) return send(res, 200, { ok: true, mock: true, action });
  const pr = await gh('GET', `/repos/${REPO}/pulls/${Number(n)}`);
  const ref = pr.head.ref, dir = dirOfBranch(ref);
  if (action === 'approve') {
    const post = await readJson(`${dir}/post.json`, ref);
    const already = post.status === 'ready' && !notes;  // 지난번에 승인 표시까지는 됐고 병합만 실패한 경우
    post.status = 'ready';
    if (notes) post.approve_note = notes;
    if (!already) await writeFile(`${dir}/post.json`, JSON.stringify(post, null, 2) + '\n', `승인: ${post.title}`, ref);
    // 방금 고친 내용을 GitHub가 확인하는 데 몇 초 걸려요 → 잠깐 기다렸다 다시 시도
    for (let i = 0; ; i++) {
      try { await gh('PUT', `/repos/${REPO}/pulls/${pr.number}/merge`, { merge_method: 'squash', commit_title: `승인: ${post.title}` }); break; }
      // GitHub 쪽 일시 오류(502·503 등)도 다시 시도해요 (12/1 승인 2건이 GitHub 502 로 병합만 안 됨)
      catch (e) {
        if (i >= 5 || !/405|409|50\d/.test(e.message)) {
          // 12/1: PR 병합이 'merge already in progress' 로 계속 막힘 → 가지를 main 에 바로 합치는 다른 길로
          // (이미 같은 내용이 main 에 들어갔으면 204 로 끝나요)
          try { await gh('POST', `/repos/${REPO}/merges`, { base: 'main', head: ref, commit_message: `승인: ${post.title}` }); break; }
          catch (e2) { throw new Error(`승인 병합 실패: ${e.message} / 다른 길도 실패: ${e2.message}`); }
        }
        await new Promise((r) => setTimeout(r, 2500));
      }
    }
    await gh('DELETE', `/repos/${REPO}/git/refs/heads/${ref}`).catch(() => {});
    // 다음 글 이슈 후보는 자동으로 받지 않아요 (사장님이 글감 화면에서 [새로 추천받기]를 누를 때만, 토큰 절약)
    return send(res, 200, { ok: true });
  }
  if (action === 'reject') {
    await gh('PATCH', `/repos/${REPO}/pulls/${pr.number}`, { state: 'closed' });
    await gh('DELETE', `/repos/${REPO}/git/refs/heads/${ref}`).catch(() => {});
    return send(res, 200, { ok: true });
  }
  if (action === 'opinion') {
    const site = ref.split('/')[1];
    await gh('POST', `/repos/${REPO}/actions/workflows/studio-generate.yml/dispatches`, { ref: 'main', inputs: { site, topic, notes, redo_branch: ref, mode: 'opinion' } });
    return send(res, 200, { ok: true });
  }
  if (action === 'redo') {
    const site = ref.split('/')[1];
    await gh('POST', `/repos/${REPO}/actions/workflows/studio-generate.yml/dispatches`, { ref: 'main', inputs: { site, topic, notes, redo_branch: ref, mode: 'post' } });
    return send(res, 200, { ok: true });
  }
  send(res, 400, { error: '알 수 없는 동작' });
});
