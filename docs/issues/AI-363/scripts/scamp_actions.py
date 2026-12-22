import json, os, collections
root='E:/ViblivionQA/ai_sessions'
act=collections.defaultdict(lambda:[0,0.0]); rng=collections.defaultdict(lambda:[0,0.0]); doors=[]
for n in range(58,80):
    d=f'{root}/sig_c{n}'
    if not os.path.exists(f'{d}/duel_trace.jsonl'): continue
    base={}; prevcell=None; live={}; watch=None
    with open(f'{d}/turns.jsonl',encoding='utf-8') as f:
        for l in f:
            t=json.loads(l); a=t.get('after') or {}; c=a.get('cell_id'); wf=a.get('world_frame')
            near=a.get('nearby') or []
            now={}
            for e in near:
                b=str(e.get('base'))[-6:].upper(); r=str(e.get('ref'))[-4:].upper()
                if b in('092D9A','0C8924'): base[r]=b
                if b=='0C8924' and not e.get('dead') and e.get('pos') and a.get('pos'):
                    now[r]=sum((x-y)**2 for x,y in zip(e['pos'],a['pos']))**.5
            if watch and wf is not None:
                for r in list(watch['w']):
                    if r in now: watch['got'][r]=round((wf-watch['wf'])/60,1); watch['w'].discard(r)
                if c!=watch['cell'] or not watch['w'] or wf-watch['wf']>1200:
                    doors.append((n,watch['t'],watch['from'],watch['d'],watch['got'],round((wf-watch['wf'])/60,1))); watch=None
            if prevcell and c and c!=prevcell and live and wf is not None and not watch:
                watch=dict(t=t.get('turn'),cell=c,wf=wf,w=set(live),d={k:round(v) for k,v in live.items()},got={},**{'from':prevcell[-5:]})
            if c: prevcell=c
            live=now
    prev=None
    for l in open(f'{d}/duel_trace.jsonl',encoding='utf-8'):
        t=json.loads(l)
        if 'end' in t: prev=None; continue
        acts=[(t['opp'][-4:].upper(),t['d'])]+[(o[0][-4:].upper(),o[1]) for o in t.get('others') or []]
        ca=[x for r,x in acts if base.get(r)=='092D9A' and x<1200]; sc=[x for r,x in acts if base.get(r)=='0C8924']
        if ca and sc and min(sc)<300 and t['hp'] is not None:
            loss=max(0.0,prev-t['hp']) if prev is not None else 0
            act[t['k']][0]+=1; act[t['k']][1]+=loss
            k='caster in reach(<200)' if min(ca)<200 else 'caster 200-400' if min(ca)<400 else 'caster 400+'
            rng[k][0]+=1; rng[k][1]+=loss
        prev=t['hp']
print('scamp<300, by our action:')
for k,(a,c) in sorted(act.items(),key=lambda x:-x[1][0])[:14]: print(f'  {k:14} {a:5} lost {c:7.1f} per100 {100*c/a:.1f}')
print('scamp<300, by caster distance:')
for k,(a,c) in rng.items(): print(f'  {k:22} {a:5} lost {c:7.1f} per100 {100*c/a:.1f}')
print('cell changes with a live summoned Scamp near: (run, turn, from, dist at crossing, followed after s, watched s)')
for x in doors: print('  ',x)
