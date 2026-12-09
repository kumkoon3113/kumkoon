/**
 * kumkoon 오락실 장부 (Arcade ledger)
 * 구글 시트에 붙여 쓰는 Apps Script예요. 댓글과 방문자 수를 이 시트에 기록해요.
 *
 * 시트 탭 3개가 자동으로 만들어져요.
 *  - comments : 댓글. hidden 칸에 아무 글자나 적으면 사이트에서 숨겨져요.
 *               reply 칸에 적은 글은 kumkoon(P1)의 답글로 보여요.
 *  - plays    : 게시글별 조회수
 *  - stats    : 전체 플레이어 수, 날짜별 방문 수
 *  - scores   : Arena 랠리 미니게임 명예의 전당. hidden 칸에 아무 글자나 적으면 순위표에서 빠져요.
 *  - reactions: 게시글별 반응 버튼(하트, GG, Nice shot, +EXP) 숫자. key는 '게시글|반응' 모양이에요.
 *
 * 새 댓글이 달리면 이 시트 주인에게 메일로 알려줘요. 끄려면 NOTIFY를 false로 바꾸세요.
 */
const NOTIFY = true;
const TZ = 'Asia/Seoul';
const BLOCKED_NAMES = ['kumkoon', '검군', 'enee', 'admin', '관리자'];

function book_() { return SpreadsheetApp.getActiveSpreadsheet(); }
function tab_(name, headers) {
  let s = book_().getSheetByName(name);
  if (!s) { s = book_().insertSheet(name); s.appendRow(headers); s.setFrozenRows(1); }
  return s;
}
function comments_() { return tab_('comments', ['time', 'post', 'name', 'message', 'player', 'hidden', 'reply']); }
function plays_() { return tab_('plays', ['post', 'count']); }
function stats_() { return tab_('stats', ['key', 'value']); }
function scores_() { return tab_('scores', ['time', 'name', 'rally', 'player', 'hidden']); }
function reactions_() { return tab_('reactions', ['key', 'count']); }
function setup() { comments_(); plays_(); stats_(); scores_(); reactions_(); }

function out_(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }
function today_() { return Utilities.formatDate(new Date(), TZ, 'yyyy-MM-dd'); }

function readMap_(sheet) {
  const v = sheet.getDataRange().getValues(), m = {};
  for (let i = 1; i < v.length; i++) if (v[i][0] !== '') m[String(v[i][0])] = { row: i + 1, value: Number(v[i][1]) || 0 };
  return m;
}
function bump_(sheet, key, by) {
  const m = readMap_(sheet);
  if (m[key]) { const n = m[key].value + by; sheet.getRange(m[key].row, 2).setValue(n); return n; }
  sheet.appendRow([key, by]); return by;
}
function locked_(fn) {
  const lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try { return fn(); } finally { lock.releaseLock(); }
}

function allComments_() {
  const v = comments_().getDataRange().getValues(), list = [];
  for (let i = 1; i < v.length; i++) {
    const r = v[i];
    if (!r[1] || String(r[5]).trim()) continue;
    list.push({ post: String(r[1]), n: String(r[2]), m: String(r[3]), p: Number(r[4]) || 0, t: r[0] instanceof Date ? r[0].toISOString() : String(r[0]), r: String(r[6] || '') });
  }
  return list;
}
function listFor_(id) { return allComments_().filter(c => c.post === id).map(c => ({ n: c.n, m: c.m, p: c.p, t: c.t, r: c.r })); }

function boot_(p) {
  const res = { ok: true };
  if (p.hello === '1') {
    locked_(() => {
      if (p.first === '1') res.pnum = bump_(stats_(), 'players', 1);
      bump_(stats_(), 'day:' + today_(), 1);
    });
  }
  const st = readMap_(stats_());
  res.total = (st.players || {}).value || 0;
  res.today = (st['day:' + today_()] || {}).value || 0;
  res.cc = {};
  allComments_().forEach(c => { res.cc[c.post] = (res.cc[c.post] || 0) + 1; });
  res.plays = {};
  const pm = readMap_(plays_());
  Object.keys(pm).forEach(k => { res.plays[k] = pm[k].value; });
  res.rc = {};
  const rm = readMap_(reactions_());
  Object.keys(rm).forEach(k => { const post = k.split('|')[0]; if (rm[k].value > 0) res.rc[post] = (res.rc[post] || 0) + rm[k].value; });
  return res;
}
/* One-tap reactions: tap to add, tap again to take it back */
const REACTS = ['heart', 'gg', 'nice', 'exp'];
function reactionsFor_(id) {
  const rm = readMap_(reactions_()), o = {};
  REACTS.forEach(r => { const v = rm[id + '|' + r]; o[r] = v ? Math.max(0, v.value) : 0; });
  return o;
}
function react_(d) {
  const id = String(d.id || '').slice(0, 80), r = String(d.r || ''), by = Number(d.on) === -1 ? -1 : 1;
  if (!/^(log|quest|place|box):[\w.-]+$/.test(id) || REACTS.indexOf(r) < 0) return { ok: false, err: 'id' };
  const cache = CacheService.getScriptCache();
  const k = 'rx:' + (Number(d.p) || 'anon') + ':' + id + ':' + r;
  if (cache.get(k)) return { ok: false, err: 'slow' };
  const hour = Number(cache.get('rxhour') || 0);
  if (hour >= 600) return { ok: false, err: 'slow' };
  locked_(() => {
    const sh = reactions_(), key = id + '|' + r, n = bump_(sh, key, by);
    if (n < 0) { const m = readMap_(sh); sh.getRange(m[key].row, 2).setValue(0); }
  });
  cache.put(k, '1', 2);
  cache.put('rxhour', String(hour + 1), 3600);
  return { ok: true, rx: reactionsFor_(id) };
}
function view_(p) {
  const id = String(p.id || '').slice(0, 80);
  if (!/^(log|quest|place|box):[\w.-]+$/.test(id)) return { ok: false, err: 'id' };
  return { ok: true, plays: locked_(() => bump_(plays_(), id, 1)) };
}
function comment_(d) {
  const id = String(d.id || '').slice(0, 80);
  const name = String(d.name || '').replace(/\s+/g, ' ').trim();
  const msg = String(d.msg || '').replace(/\r/g, '').trim();
  if (d.hp) return { ok: false, err: 'bot' };
  if (!/^(log|quest|place|box):[\w.-]+$/.test(id)) return { ok: false, err: 'id' };
  if (!name || name.length > 16 || !msg || msg.length > 300) return { ok: false, err: 'len' };
  if (BLOCKED_NAMES.indexOf(name.toLowerCase()) >= 0) return { ok: false, err: 'name' };
  if (/(https?:\/\/|www\.|\.(com|net|org|kr|io|co|me|ly|xyz)\b)/i.test(name + ' ' + msg)) return { ok: false, err: 'link' };
  const cache = CacheService.getScriptCache();
  let pnum = Number(d.p) || 0;
  const slowKey = 'slow:' + (pnum || name);
  if (cache.get(slowKey)) return { ok: false, err: 'slow' };
  const hour = Number(cache.get('hour') || 0);
  if (hour >= 60) return { ok: false, err: 'slow' };
  const res = { ok: true };
  locked_(() => {
    if (!pnum) { pnum = bump_(stats_(), 'players', 1); res.pnum = pnum; }
    comments_().appendRow([new Date(), id, name, msg, pnum, '', '']);
  });
  cache.put(slowKey, '1', 20);
  cache.put('hour', String(hour + 1), 3600);
  if (NOTIFY) {
    try { MailApp.sendEmail(Session.getEffectiveUser().getEmail(), '[kumkoon] 새 댓글 ' + id, name + ' (P' + pnum + ')\n\n' + msg + '\n\n숨기려면 시트의 hidden 칸에, 답글은 reply 칸에 적어주세요.\n' + book_().getUrl()); } catch (e) {}
  }
  res.list = listFor_(id);
  return res;
}

/* Rally hall of fame: 3-letter arcade names, top 10 by rally count (ties: the earlier record wins) */
function topScores_(n) {
  const v = scores_().getDataRange().getValues(), list = [];
  for (let i = 1; i < v.length; i++) {
    const r = v[i];
    if (!r[1] || String(r[4]).trim()) continue;
    list.push({ n: String(r[1]), s: Number(r[2]) || 0, p: Number(r[3]) || 0, t: r[0] instanceof Date ? r[0].toISOString() : String(r[0]) });
  }
  list.sort((a, b) => b.s - a.s || (a.t < b.t ? -1 : a.t > b.t ? 1 : 0));
  return { top: list.slice(0, n || 10), plays: list.length };
}
function score_(d) {
  const name = String(d.name || '').toUpperCase().trim();
  const s = Math.floor(Number(d.s)), ms = Number(d.ms) || 0;
  if (d.hp) return { ok: false, err: 'bot' };
  if (!/^[A-Z0-9]{1,3}$/.test(name)) return { ok: false, err: 'name' };
  if (!(s >= 1 && s <= 999)) return { ok: false, err: 'score' };
  if (ms < s * 500 || ms > 3600000) return { ok: false, err: 'score' };
  const cache = CacheService.getScriptCache();
  const pnum = Number(d.p) || 0;
  const slowKey = 'rslow:' + (pnum || name);
  if (cache.get(slowKey)) return { ok: false, err: 'slow' };
  const hour = Number(cache.get('rhour') || 0);
  if (hour >= 120) return { ok: false, err: 'slow' };
  const t = new Date();
  locked_(() => { scores_().appendRow([t, name, s, pnum, '']); });
  cache.put(slowKey, '1', 8);
  cache.put('rhour', String(hour + 1), 3600);
  const res = topScores_(10);
  res.ok = true;
  res.t = t.toISOString();
  return res;
}

function doGet(e) {
  const p = (e && e.parameter) || {};
  try {
    if (p.a === 'boot') return out_(boot_(p));
    if (p.a === 'view') return out_(view_(p));
    if (p.a === 'comments') { const id = String(p.id || ''); return out_({ ok: true, list: listFor_(id), rx: reactionsFor_(id) }); }
    if (p.a === 'scores') { const r = topScores_(10); r.ok = true; return out_(r); }
    return out_({ ok: true, hello: 'kumkoon arcade ledger' });
  } catch (err) { return out_({ ok: false, err: 'server' }); }
}
function doPost(e) {
  let d = {};
  try { d = JSON.parse(e.postData.contents); } catch (x) {}
  try {
    if (d.a === 'comment') return out_(comment_(d));
    if (d.a === 'score') return out_(score_(d));
    if (d.a === 'react') return out_(react_(d));
    return out_({ ok: false, err: 'unknown' });
  } catch (err) { return out_({ ok: false, err: 'server' }); }
}
