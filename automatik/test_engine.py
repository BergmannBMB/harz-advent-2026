import datetime as dt, sys, time
sys.path.insert(0, '.')
import engine as E
def W(gip=20, sch=20, tal=20, regen=10, glaette=False, eis=False, wolken=30):
    base = lambda b: dict(code=3, tmax=3, tmin=-1, gefuehlt_max=0, gefuehlt_min=-4, regen_prob=regen, regen_mm=0,
                          wind=b // 2, boeen=b, wolken_tief=wolken, glaette=glaette, eis=eis)
    return dict(tal=base(tal), schierke=base(sch), gipfel=base(gip))
def wetter(**over):
    w = {t: W() for t in E.TAGE}
    w.update(over); return w
J = lambda s: dt.datetime.fromisoformat(s).replace(tzinfo=E.TZ)
def plan(r): return {t['datum'][-2:]: (t.get('block'), t.get('lichterzauber', False)) for t in r['tage']}
ok = 0
# 1 Ruhiges Wetter: Originalplan bleibt, Lichterzauber am 18.
t0=time.time(); r = E.lauf(J('2026-12-16T20:00'), wetter(), {}, None); print('Laufzeit', round(time.time()-t0,1),'s')
p = plan(r); assert p['18'] == ('schierke_wandern', True) and p['20'][0] == 'brocken' and p['23'][0] == 'hoehle', p; ok += 1
# 2 Sturm am Brocken 20.12. -> Brocken weg vom 20., Lichterzauber trotzdem Schierke-Tag 18-20
r = E.lauf(J('2026-12-16T20:00'), wetter(**{'2026-12-20': W(gip=95)}), {}, None); p = plan(r)
assert p['20'][0] != 'brocken', p
lz = [k for k, v in p.items() if v[1]]; assert lz and p[lz[0]][0] in ('schierke_wandern', 'brocken') and lz[0] in ('18','19','20'), p; ok += 1
print('Sturm 20.:', p)
# 3 Sturm überall am Gipfel -> Brocken bleibt eingeplant (am Original), Hinweis
r = E.lauf(J('2026-12-16T20:00'), {t: W(gip=90) for t in E.TAGE}, {}, None); p = plan(r)
assert 'brocken' in [v[0] for v in p.values()]; d=[t for t in r['tage'] if t.get('block')=='brocken'][0]; assert any('kein Gipfelspaziergang' in n for n in d['notizen']); ok += 1
# 4 Schloss und Therme bleiben fix, auch bei Regen
r = E.lauf(J('2026-12-16T20:00'), {t: W(regen=90) for t in E.TAGE}, {}, None); p = plan(r)
assert p['21'][0] == 'schloss' and p['22'][0] == 'therme', p; ok += 1
# 5 Quedlinburg nie nach 22.12.
r = E.lauf(J('2026-12-16T20:00'), wetter(**{t: W(regen=95) for t in ['2026-12-18','2026-12-19','2026-12-20']}), {}, None); p = plan(r)
assert [k for k,v in p.items() if v[0]=='glas_quedlinburg'][0] <= '22', p; ok += 1
# 6 Wanderung am 18. ausgefallen (abends 18.) -> kommt zurück, Lichterzauber 19/20 an Schierke-Tag
st = {'wanderung': 'skip'}
r = E.lauf(J('2026-12-18T20:00'), wetter(), st, None); p = plan(r)
assert p['18'][0] == 'schierke_wandern' and not p['18'][1]
assert 'schierke_wandern' in [v[0] for k, v in p.items() if k > '18'] or 'Winterwanderung Elend–Schierke' in r['nicht_eingeplant'], p
lz=[k for k,v in p.items() if v[1]]; assert lz and lz[0] in ('19','20'), p; ok += 1; print('Nachholen:', p)
# 7 Erledigtes bleibt stehen, Vergangenes wird nicht umgeplant
r1 = E.lauf(J('2026-12-16T20:00'), wetter(), {}, None)
r2 = E.lauf(J('2026-12-21T06:30'), wetter(**{'2026-12-23': W(regen=0)}), {'wanderung':'done','harzkristall':'done','brocken':'done','lichterzauber':'done'}, r1)
p = plan(r2); assert p['18'][0]=='schierke_wandern' and p['20'][0]=='brocken', p; ok += 1
# 8 Glätte in Schierke am 18. -> Wanderung verschoben, aber Lichterzauber bleibt im Fenster
r = E.lauf(J('2026-12-16T20:00'), wetter(**{'2026-12-18': W(glaette=True)}), {}, None); p = plan(r)
lz=[k for k,v in p.items() if v[1]]; assert lz and lz[0] in ('18','19','20') and p[lz[0]][0] in ('schierke_wandern','brocken'), p; ok += 1; print('Glätte 18.:', p)
print('Tests grün:', ok, 'von 8')
