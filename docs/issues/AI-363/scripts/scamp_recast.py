"""After a summoned Scamp goes, how soon does the next appear while the same single Caitiff lives? And its magicka."""
import json, os, statistics as st
root='E:/ViblivionQA/ai_sessions'
gaps=[];none=0;lives=[];mps=[]
for n in range(58,80):
    f=f'{root}/sig_c{n}/turns.jsonl'
    if not os.path.exists(f): continue
    first={};last={};cast={}
    cell=None
    for l in open(f,encoding='utf-8'):
        t=json.loads(l);a=t.get('after') or {};wf=a.get('world_frame')
        if wf is None: continue
        for e in a.get('nearby') or []:
            b=str(e.get('base'))[-6:].upper();r=str(e.get('ref'))[-4:].upper()
            if b=='0C8924' and not e.get('dead'):
                if r not in first:
                    first[r]=(wf,a.get('cell_id'),dict(cast))
                last[r]=wf
            if b=='092D9A':
                if e.get('dead'): cast.pop(r,None)
                else: cast[r]=(wf,e.get('mp'))
    # deaths of casters
    dead={}
    for l in open(f,encoding='utf-8'):
        if '92D9A' not in l: continue
        t=json.loads(l);a=t.get('after') or {}
        for e in a.get('nearby') or []:
            if str(e.get('base'))[-6:].upper()=='092D9A' and e.get('dead'):
                dead.setdefault(str(e['ref'])[-4:].upper(),a.get('world_frame'))
    order=sorted(first,key=lambda r:first[r][0])
    for i,r in enumerate(order):
        life=(last[r]-first[r][0])/60; lives.append(life)
        near=[c for c,(w,_) in first[r][2].items() if first[r][0]-w<=60]
        if len(near)!=1: continue
        c=near[0]; mp=first[r][2][c][1]
        if mp is not None: mps.append(mp)
        end=last[r]
        if dead.get(c) is not None and dead[c]<=end+30: continue   # caster died with it
        nxt=[q for q in order[i+1:] if first[q][0]>first[r][0]]
        if nxt and (first[nxt[0]][0]-end)/60<15 and (dead.get(c) is None or first[nxt[0]][0]<dead[c]): gaps.append((first[nxt[0]][0]-end)/60)
        else: none+=1
print('Scamp lifetimes s: n',len(lives),'median',round(st.median(lives),1),'max',round(max(lives),1))
print('single caster survived its Scamp: re-summoned within 15 s',len(gaps),'median gap s',round(st.median(gaps),1) if gaps else None,'| not',none)
print('caster magicka just after summoning: n',len(mps),'median',st.median(mps) if mps else None,'min',min(mps) if mps else None,'max',max(mps) if mps else None)
