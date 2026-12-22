"""Gross HP lost per 100 ticks with a summoning Caitiff engaged: alone, vs with its summoned Scamp near."""
import json, sys, os, collections
root='E:/ViblivionQA/ai_sessions'
tot=collections.defaultdict(lambda:[0,0.0])
per=[]
hpb=collections.Counter()
for n in range(58,80):
    d=f'{root}/sig_c{n}'
    if not os.path.exists(f'{d}/duel_trace.jsonl'): continue
    base={}
    with open(f'{d}/turns.jsonl',encoding='utf-8') as f:
        for l in f:
            if '92D9A' not in l and 'C8924' not in l: continue
            t=json.loads(l)
            for e in (t.get('after') or {}).get('nearby') or []:
                b=str(e.get('base'))[-6:].upper(); r=str(e.get('ref'))[-4:].upper()
                if b=='092D9A' or b=='0C8924':
                    if r not in base and b=='0C8924': hpb[e.get('hp_base')]+=1
                    base[r]=b
    cur=[]
    for l in open(f'{d}/duel_trace.jsonl',encoding='utf-8'):
        r=json.loads(l)
        if 'end' in r:
            b=collections.defaultdict(lambda:[0,0.0]); prev=None
            for t in cur:
                acts=[(t['opp'][-4:].upper(),t['d'],t.get('los'))]+[(o[0][-4:].upper(),o[1],o[3]) for o in t.get('others') or []]
                cast=any(base.get(a)=='092D9A' and dd<1200 for a,dd,_ in acts)
                sc=[(dd,los) for a,dd,los in acts if base.get(a)=='0C8924' and dd<1200]
                if cast and t['hp'] is not None:
                    k='alone' if not sc else ('scamp<300' if min(x[0] for x in sc)<300 else ('scamp far, sees us' if any(x[1]==1 for x in sc) else 'scamp far, no sight'))
                    b[k][0]+=1
                    if prev is not None: b[k][1]+=max(0.0,prev-t['hp'])
                prev=t['hp']
            for k,(a,c) in b.items(): tot[k][0]+=a; tot[k][1]+=c
            if any(k!='alone' for k in b): per.append((n,r['ref'][-4:],r['end'],{k:(v[0],round(v[1],1)) for k,v in b.items()}))
            cur=[]
        else: cur.append(r)
print('summoned Scamp hp_base:',dict(hpb))
for k,(a,c) in sorted(tot.items()): print(f'{k:22} ticks {a:6} lost {c:8.1f} per100 {100*c/max(a,1):.1f}')
for p in sorted(per,key=lambda p:-sum(v[1] for k,v in p[3].items() if k!='alone'))[:12]: print(p)
