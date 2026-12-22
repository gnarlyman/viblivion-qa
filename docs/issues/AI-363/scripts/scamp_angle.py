"""With a summoning Caitiff and its Scamp both within 300: HP lost per 100 ticks by the angle between them."""
import collections
import json
import os

root = 'E:/ViblivionQA/ai_sessions'
sep = collections.defaultdict(lambda: [0, 0.0, set()])
beh = collections.defaultdict(lambda: [0, 0.0, set()])
for n in range(58, 80):
    d = f'{root}/sig_c{n}'
    if not os.path.exists(f'{d}/duel_trace.jsonl'):
        continue
    base = {}
    for line in open(f'{d}/turns.jsonl', encoding='utf-8'):
        if '92D9A' not in line and 'C8924' not in line:
            continue
        for e in (json.loads(line).get('after') or {}).get('nearby') or []:
            b = str(e.get('base'))[-6:].upper()
            if b in ('092D9A', '0C8924'):
                base[str(e['ref'])[-4:].upper()] = b
    prev = None
    duel = 0
    for line in open(f'{d}/duel_trace.jsonl', encoding='utf-8'):
        t = json.loads(line)
        if 'end' in t:
            prev, duel = None, duel + 1
            continue
        foes = [(t['opp'][-4:].upper(), t['d'], t.get('b'))]
        foes += [(o[0][-4:].upper(), o[1], o[5]) for o in t.get('others') or [] if len(o) > 5]
        ca = [f for f in foes if base.get(f[0]) == '092D9A' and f[1] < 300 and f[2] is not None]
        sc = [f for f in foes if base.get(f[0]) == '0C8924' and f[1] < 300 and f[2] is not None]
        if ca and sc and t['hp'] is not None:
            c, s = min(ca, key=lambda f: f[1]), min(sc, key=lambda f: f[1])
            loss = max(0.0, prev - t['hp']) if prev is not None else 0.0
            a = abs((c[2] - s[2] + 180) % 360 - 180)
            w = max(abs((f[2] + 180) % 360 - 180) for f in (c, s))
            for tab, k in ((sep, int(a // 45) * 45), (beh, 'both within 60 of facing' if w <= 60 else 'one beyond 60')):
                tab[k][0] += 1
                tab[k][1] += loss
                tab[k][2].add((n, duel))
        prev = t['hp']
for name, tab in (('angle between them', sep), ('facing', beh)):
    print(name)
    for k in sorted(tab, key=str if name == 'facing' else int):
        a, c, ds = tab[k]
        print(f'  {k!s:26} ticks {a:5} duels {len(ds):3} lost {c:7.1f} per100 {100 * c / a:.1f}')
