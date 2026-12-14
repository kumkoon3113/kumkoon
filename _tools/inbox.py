"""Builds the Pages CMS inbox (_inbox/inbox.md): new comments, likes, visitors and rally records.

Runs in GitHub Actions every 30 minutes (.github/workflows/inbox.yml). It only reads:
- the ledger (Google Apps Script) through the same public calls the site makes (boot without
  counting a visit, comments per post, hall of fame),
- https://kumkoon.com/data.json for post titles.
What it saw last time is kept in _inbox/state.json, so it can tell what is new.
Nothing in _inbox is published on the site (Jekyll skips folders that start with _).
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
INBOX = os.path.join(ROOT, '_inbox')
STATE = os.path.join(INBOX, 'state.json')
OUT = os.path.join(INBOX, 'inbox.md')
SITE = os.environ.get('KK_SITE', 'https://kumkoon.com')
KST = timezone(timedelta(hours=9))
NOW = datetime.now(KST)
ROOMS = {'logs': 'Saves', 'tennis': 'Arena', 'places': 'Map', 'items': 'Item', 'journal': 'Journal'}


def get_json(url):
    fixture = os.environ.get('KK_FIXTURES')
    if fixture:  # local testing: answer from a folder of saved responses
        key = re.sub(r'[^\w]+', '_', url.split('?', 1)[-1] if '?' in url else url.rsplit('/', 1)[-1])
        with open(os.path.join(fixture, key + '.json'), encoding='utf-8') as f:
            return json.load(f)
    req = urllib.request.Request(url, headers={'User-Agent': 'kumkoon-inbox'})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read().decode('utf-8'))


def ledger_url():
    with open(os.path.join(ROOT, '_data', 'about.yml'), encoding='utf-8') as f:
        m = re.search(r'^ledger:\s*(\S+)', f.read(), re.M)
    if not m:
        sys.exit('ledger URL not found in _data/about.yml')
    return m.group(1).strip('\'"')


def call(base, **q):
    return get_json(base + '?' + urllib.parse.urlencode(q))


def safe(s):  # same as the site's pid(): anything but letters, digits, _ . - becomes -
    return re.sub(r'[^\w.-]', '-', str(s), flags=re.ASCII)


def titles():
    """post key -> (room, title)"""
    out = {'box:tavern': ('Tavern', '방명록')}
    try:
        d = get_json(SITE + '/data.json')
    except Exception as e:  # the inbox still works, just with raw ids
        print('data.json unavailable:', e)
        return out
    for x in d.get('logs', []):
        out['log:' + safe(x.get('id', ''))] = ('Saves', x.get('title', ''))
    for x in d.get('tennis', []):
        out['log:' + safe('tennis-' + str(x.get('id', '')))] = ('Arena', x.get('title', ''))
    for x in d.get('places', []):
        out['place:' + safe(x.get('id', ''))] = ('Map', x.get('title', ''))
    for x in d.get('items', []):
        out['quest:' + safe(x.get('id', ''))] = ('Item', x.get('title', ''))
    for x in d.get('journal', []):
        out['quest:' + safe('j-' + str(x.get('id', '')))] = ('Journal', x.get('title', ''))
    return out


def when(iso):
    try:
        t = datetime.fromisoformat(str(iso).replace('Z', '+00:00')).astimezone(KST)
        return t, t.strftime('%m.%d %H:%M')
    except Exception:
        return None, str(iso)[:16]


def esc(s):  # keep markdown from reading visitor text as formatting
    return re.sub(r'([\\`*_\[\]<>#|])', r'\\\1', str(s).replace('\n', ' ').strip())


def main():
    base = ledger_url()
    T = titles()
    name = lambda k: T.get(k, ('?', k))
    label = lambda k: '[' + name(k)[0] + '] ' + esc(name(k)[1] or k)

    boot = call(base, a='boot')
    if not boot.get('ok'):
        sys.exit('ledger boot failed')
    cc, rc, plays = boot.get('cc', {}), boot.get('rc', {}), boot.get('plays', {})
    comments = []
    for key in sorted(cc, key=lambda k: -cc[k])[:60]:
        r = call(base, a='comments', id=key)
        for c in r.get('list', []):
            c['post'] = key
            comments.append(c)
    comments.sort(key=lambda c: str(c.get('t', '')), reverse=True)
    hof = call(base, a='scores').get('top', [])

    first = not os.path.exists(STATE)
    st = {'seen': [], 'rc': {}, 'hof': [], 'log': []}
    if not first:
        with open(STATE, encoding='utf-8') as f:
            st.update(json.load(f))
    seen, log = set(st['seen']), st['log']
    stamp = NOW.isoformat(timespec='minutes')

    # new comments (keep their own time)
    for c in reversed(comments):
        k = c['post'] + '|' + str(c.get('t')) + '|' + str(c.get('n'))
        if k in seen:
            continue
        seen.add(k)
        if not first:
            t, _ = when(c.get('t'))
            log.append({'t': (t or NOW).isoformat(timespec='minutes'), 'k': 'c',
                        'x': label(c['post']) + ' — **' + esc(c.get('n')) + '**(Player ' + str(c.get('p') or '?') + '): ' + esc(c.get('m'))})
    # EXP that went up since the last look
    for key, v in rc.items():
        before = int(st['rc'].get(key, 0))
        if not first and int(v) > before:
            log.append({'t': stamp, 'k': 'x', 'n': int(v) - before, 'x': label(key) + ' EXP +' + str(int(v) - before) + ' (총 ' + str(v) + ')'})
    # new hall of fame entries
    hk = [str(h.get('n')) + '|' + str(h.get('s')) + '|' + str(h.get('t')) for h in hof]
    for i, h in enumerate(hof):
        if not first and hk[i] not in st['hof']:
            log.append({'t': stamp, 'k': 'h', 'x': '랠리 명예의 전당 ' + str(i + 1) + '위 진입: **' + esc(h.get('n')) + '** ' + str(h.get('s')) + '랠리'})
    if first:
        log.append({'t': stamp, 'k': 'i', 'x': '알림함을 열었어요. 지금부터 새 댓글과 EXP를 모아 보여줄게요.'})

    log.sort(key=lambda e: e['t'])
    log = log[-80:]
    day_ago = (NOW - timedelta(hours=24)).isoformat(timespec='minutes')
    recent = [e for e in log if e['t'] >= day_ago]
    new_c = sum(1 for e in recent if e['k'] == 'c')
    new_x = sum(e.get('n', 0) for e in recent if e['k'] == 'x')

    icon = {'c': '💬', 'x': '❤️', 'h': '🏆', 'i': '📮'}
    lines = ['**마지막 확인 ' + NOW.strftime('%m.%d %H:%M') + '** · 마지막 새 소식 ' + when(log[-1]['t'] if log else stamp)[1], '',
             '### 지난 24시간', '',
             '- 새 댓글 **' + str(new_c) + '**개 · 새 EXP **' + str(new_x) + '**개',
             '- 방문자: 오늘 **' + str(boot.get('today', 0)) + '**명 · 누적 ' + str(boot.get('total', 0)) + '명', '',
             '### 새 소식', '']
    shown = list(reversed(log))[:30]
    lines += ['- ' + when(e['t'])[1] + ' ' + icon.get(e['k'], '•') + ' ' + e['x'] for e in shown] or ['- 아직 새 소식이 없어요.']
    lines += ['', '### 최근 댓글', '']
    lines += ['- ' + when(c.get('t'))[1] + ' · ' + label(c['post']) + ' — **' + esc(c.get('n')) + '**: ' + esc(c.get('m'))
              + (' ✅ 답글 달림' if str(c.get('r', '')).strip() else ' ✏️ 답글 아직') for c in comments[:12]] or ['- 아직 댓글이 없어요.']
    lines += ['', '답글은 구글 시트 comments 탭의 reply 칸에 적으면 사이트에 KUMKOON 답글로 보여요.', '',
              '### 글별 EXP', '']
    ranked = sorted(rc, key=lambda k: (-int(rc[k]), k))
    lines += ['- ' + label(k) + ' · EXP ' + str(rc[k]) + ' · 댓글 ' + str(cc.get(k, 0)) + ' · 조회 ' + str(plays.get(k, 0)) for k in ranked[:30]] or ['- 아직 EXP가 없어요.']
    if hof:
        lines += ['', '### 랠리 명예의 전당', '']
        lines += [str(i + 1) + '. **' + esc(h.get('n')) + '** ' + str(h.get('s')) + '랠리 · ' + when(h.get('t'))[1] for i, h in enumerate(hof[:5])]
    lines += ['', '자동 확인은 GitHub 사정에 따라 30분~2시간 간격이에요. 바로 보고 싶으면 위의 \'지금 새로고침\' 버튼을 누르고 1분 뒤 다시 열어보세요. 이 페이지는 고쳐도 다음 확인 때 다시 덮어써요.']
    body = '\n'.join(lines) + '\n'

    md = '---\nupdated: "' + NOW.strftime('%m.%d %H:%M') + '"\n---\n' + body

    os.makedirs(INBOX, exist_ok=True)
    old = open(OUT, encoding='utf-8').read() if os.path.exists(OUT) else ''
    st = {'seen': sorted(seen), 'rc': {k: int(v) for k, v in rc.items()}, 'hof': hk, 'log': log}
    with open(STATE, 'w', encoding='utf-8') as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    if md != old:
        with open(OUT, 'w', encoding='utf-8') as f:
            f.write(md)
    print('inbox: comments', len(comments), 'new24h', new_c, 'exp24h', new_x)


if __name__ == '__main__':
    main()
