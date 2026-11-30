// 내가 할 일: status/todo.json (매시간 tools/todo.py 가 만들어요) + 한 번짜리 일 완료 처리 (config/todo_manual.json)
const { guard, send, body, readJson, writeFile } = require('./_lib');

const TODO = 'status/todo.json';
const MANUAL = 'config/todo_manual.json';

module.exports = guard(async (req, res) => {
  const t = (await readJson(TODO)) || { items: [], daily: [] };
  const m = (await readJson(MANUAL)) || { items: [] };
  const doneIds = new Set((m.items || []).filter((x) => x.done).map((x) => 'm:' + x.id));
  if (req.method === 'GET') {
    const items = (t.items || []).filter((x) => !doneIds.has(x.id));
    const have = new Set(items.map((x) => x.id));
    (m.items || []).filter((x) => !x.done && !have.has('m:' + x.id)).forEach((x) => items.push({ id: 'm:' + x.id, title: x.title, how: x.how, manual: true, added: x.added }));
    return send(res, 200, { ...t, items });
  }
  const { action, id, title, how } = await body(req);
  const now = new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 16).replace('T', ' ');
  if (action === 'done') {
    const it = (m.items || []).find((x) => 'm:' + x.id === id);
    if (!it) return send(res, 400, { error: '자동으로 생기는 일은 그 일을 끝내면 저절로 빠져요' });
    it.done = now;
    await writeFile(MANUAL, JSON.stringify(m, null, 2) + '\n', `할 일 완료: ${it.title}`);
    return send(res, 200, { ok: true, message: '완료로 표시했어요' });
  }
  if (action === 'add') {
    if (!title) return send(res, 400, { error: '할 일을 적어 주세요' });
    m.items = m.items || [];
    m.items.push({ id: 'u' + Date.now().toString(36), title: String(title).slice(0, 120), how: String(how || '').slice(0, 300), added: now.slice(0, 10), done: null });
    await writeFile(MANUAL, JSON.stringify(m, null, 2) + '\n', `할 일 추가: ${title}`);
    return send(res, 200, { ok: true, message: '추가했어요. 다음 정리 때(1시간 안) 알림에도 들어가요' });
  }
  send(res, 400, { error: '알 수 없는 요청' });
});
