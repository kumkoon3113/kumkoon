"""Adds one party member to the Pages CMS roster (_crew/) with a random nickname.

Run by the '닉네임 뽑기' button in Pages CMS (.github/workflows/crew-new.yml).
Only the nickname and club go into the repository. Who it really is stays in the owner's
private Google Sheet, so real names never reach this public repo.
"""
import glob
import json
import os
import random
import re
from datetime import datetime, timedelta, timezone

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
CREW = os.path.join(ROOT, '_crew')
FIRST = ['번개', '철벽', '은빛', '강철', '그림자', '바람', '불꽃', '얼음', '천둥', '날쌘', '묵직한', '행운의',
         '전설의', '새벽', '한밤', '황금', '백전', '무쇠', '조용한', '끈질긴', '구름', '폭풍', '별빛', '바위']
SECOND = ['발리', '로브', '슬라이스', '스매시', '드롭샷', '서브', '리턴', '백핸드', '포핸드', '탑스핀', '랠리', '에이스',
          '네트', '라켓', '스윙', '스텝']


def used():
    out = set()
    for f in glob.glob(os.path.join(CREW, '*.md')):
        m = re.search(r'^nick:\s*"?(.*?)"?\s*$', open(f, encoding='utf-8').read(), re.M)
        if m:
            out.add(m.group(1))
    return out


def pick(taken):
    pool = [a + ' ' + b for a in FIRST for b in SECOND if a + ' ' + b not in taken]
    if not pool:
        raise SystemExit('nickname pool is empty')
    # prefer words nobody has yet, so nicknames are easy to tell apart
    w1 = {t.split(' ')[0] for t in taken}
    w2 = {t.split(' ')[-1] for t in taken}
    fresh = [x for x in pool if x.split(' ')[0] not in w1 and x.split(' ')[1] not in w2]
    half = [x for x in pool if x.split(' ')[0] not in w1 or x.split(' ')[1] not in w2]
    return random.choice(fresh or half or pool)


def add(club='', note='', sex='none'):
    os.makedirs(CREW, exist_ok=True)
    nick = pick(used())
    now = datetime.now(timezone(timedelta(hours=9)))
    name = now.strftime('%Y-%m-%d-%H%M%S')
    path = os.path.join(CREW, name + '.md')
    i = 0
    while os.path.exists(path):
        i += 1
        path = os.path.join(CREW, name + '-' + str(i) + '.md')
    lines = ['---', 'nick: ' + json.dumps(nick, ensure_ascii=False), 'club: ' + json.dumps(club, ensure_ascii=False), 'sex: ' + json.dumps(sex if sex in ('m', 'f') else 'none')]
    if note:
        lines.append('note: ' + json.dumps(note, ensure_ascii=False))
    lines += ['---', '']
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    print('added', nick, club, os.path.basename(path))
    return nick


if __name__ == '__main__':
    club, sex = '', 'none'
    try:  # Pages CMS sends a JSON payload; its inputs hold the club and sex chosen in the dialog
        inp = json.loads(os.environ.get('PAYLOAD') or '{}').get('inputs', {})
        club, sex = str(inp.get('club') or ''), str(inp.get('sex') or 'none')
    except Exception:
        pass
    club = re.sub(r'[^\w가-힣 ·-]', '', club)[:20]
    add(club, sex=sex)
