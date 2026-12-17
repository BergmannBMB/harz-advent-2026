import datetime as dt, sys, time
sys.path.insert(0, '.')
import engine as E
def W(gip=20, sch=20, tal=20, regen=10, glaette=False, eis=False, wolken=30, mm=0.0, sicht=20.0, code=3):
    base = lambda b: dict(code=code, tmax=3, tmin=-1, gefuehlt_max=0, gefuehlt_min=-4, regen_prob=regen, regen_mm=mm,
                          wind=b // 2, boeen=b, wolken_tief=wolken, sicht_km=sicht, glaette=glaette, eis=eis)
    return dict(tal=base(tal), schierke=base(sch), gipfel=base(gip))
def wetter(**over):
    w = {t: W() for t in E.TAGE}
    w.update(over); return w
J = lambda s: dt.datetime.fromisoformat(s).replace(tzinfo=E.TZ)
def plan(r): return {t['datum'][-2:]: (t.get('block'), t.get('lichterzauber', False)) for t in r['tage']}
ok = 0
# 1 Ruhiges Wetter: Originalplan bleibt, Lichterzauber am 18.
t0=time.time(); r = E.lauf(J('2026-12-16T20:00'), wetter(), {}, None); print('Laufzeit', round(time.time()-t0,1),'s')
p = plan(r); bt = [k for k, v in p.items() if v[0] == 'brocken'][0]; assert bt not in ('19', '20'), p  # Werktag-Bonus (Marc 23:14)
lz = [k for k, v in p.items() if v[1]]; assert lz and p[lz[0]][0] in ('schierke_wandern', 'brocken'), p; ok += 1
# 2 Sturm am Brocken 20.12. -> Brocken weg vom 20., Lichterzauber trotzdem Schierke-Tag 18-20
r = E.lauf(J('2026-12-16T20:00'), wetter(**{'2026-12-20': W(gip=95)}), {}, None); p = plan(r)
assert p['20'][0] != 'brocken', p
lz = [k for k, v in p.items() if v[1]]; assert lz and p[lz[0]][0] in ('schierke_wandern', 'brocken') and lz[0] in ('18','19','20'), p; ok += 1
print('Sturm 20.:', p)
# 3 Sturm überall am Gipfel -> Brocken bleibt eingeplant (am Original), Hinweis
r = E.lauf(J('2026-12-16T20:00'), {t: W(gip=90) for t in E.TAGE}, {}, None); p = plan(r)
assert 'brocken' in [v[0] for v in p.values()]; d=[t for t in r['tage'] if t.get('block')=='brocken'][0]; assert any('kein Gipfelspaziergang' in n for n in d['notizen']); ok += 1
# 4 Therme (Tagesevent) auf den schlechtesten Tag, Höhle auf den zweitschlechtesten
r = E.lauf(J('2026-12-16T20:00'), wetter(**{'2026-12-19': W(regen=95, mm=9), '2026-12-21': W(regen=75, mm=3)}), {}, None); p = plan(r)
assert p['19'][0] == 'therme' and p['21'][0] == 'hoehle', p; ok += 1; print('Schlechtester Tag:', p)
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
p, p1 = plan(r2), plan(r1); assert all(p[k] [0] == p1[k][0] for k in ('18', '19', '20')), (p, p1); ok += 1
# 8 Glätte in Schierke am 18. -> Wanderung verschoben, aber Lichterzauber bleibt im Fenster
r = E.lauf(J('2026-12-16T20:00'), wetter(**{'2026-12-18': W(glaette=True)}), {}, None); p = plan(r)
lz=[k for k,v in p.items() if v[1]]; assert lz and lz[0] in ('18','19','20') and p[lz[0]][0] in ('schierke_wandern','brocken'), p; ok += 1; print('Glätte 18.:', p)
# 9 Brocken auf den Tag mit der besten Gipfelsicht
r = E.lauf(J('2026-12-16T20:00'), {t: (W(wolken=5, sicht=50) if t == '2026-12-19' else W(wolken=95, sicht=0.3, code=45)) for t in E.TAGE}, {}, None); p = plan(r)
assert p['19'][0] == 'brocken', p; lz=[k for k,v in p.items() if v[1]]; assert lz and p[lz[0]][0] in ('schierke_wandern','brocken'), p; ok += 1; print('Beste Sicht:', p)
# 10 Schloss/Tetzner nie am Sonntag 20.12.
for tag in E.TAGE[1:7]:
    r = E.lauf(J('2026-12-16T20:00'), wetter(**{t: W(regen=95, mm=9) for t in E.TAGE if t != '2026-12-20'}), {}, None)
    assert plan(r)['20'][0] != 'schloss'; break
ok += 1
# 11 Wanderung auf den besten Draußen-Tag (Brocken deckt den Lichterzauber)
r = E.lauf(J('2026-12-16T20:00'), {t: (W(regen=0, sch=10) if t == '2026-12-22' else W(regen=45, mm=0.8)) for t in E.TAGE}, {}, None); p = plan(r)
assert p['22'][0] == 'schierke_wandern', p; lz=[k for k,v in p.items() if v[1]]; assert lz and lz[0] in ('18','19','20'), p; ok += 1; print('Bester Draußen-Tag:', p)
# 12 Jeder Tag trägt ein Etikett mit Regel
r = E.lauf(J('2026-12-16T20:00'), wetter(), {}, None)
assert all(t.get('etikett') and t.get('regel') for t in r['tage'] if t.get('block')), r['tage']; assert len(r['etiketten']) == len(E.BLOECKE); ok += 1
# 13 DWD-Sturmwarnung am Tag -> kein Brocken, obwohl Wind-/Sichtwerte gut aussehen
def WD(boeen=40, wind=25, fern=4, sonne=120, warn=None, regen=10):
    w = W(gip=boeen); g = w['gipfel']; g.update(wind=wind, fernsicht_h=fern, sonne_min=sonne, nebel_h=0 if fern else 6, quelle='DWD')
    w['warnungen'] = warn or []; return w
r = E.lauf(J('2026-12-16T20:00'), {t: (WD(fern=6, sonne=300, warn=['STURMBÖEN']) if t == '2026-12-20' else WD(boeen=50, wind=33, fern=1, sonne=30)) for t in E.TAGE}, {}, None); p = plan(r)
assert p['20'][0] != 'brocken', p; ok += 1; print('Sturmwarnung 20.:', p)
# 14 Mittelwind 55 km/h (Böen nur 70) -> rot, Brocken auf ruhigeren Tag
r = E.lauf(J('2026-12-16T20:00'), {t: (WD(boeen=45, wind=30, fern=0, sonne=0) if t == '2026-12-22' else WD(boeen=70, wind=55, fern=3, sonne=200)) for t in E.TAGE}, {}, None); p = plan(r)
assert p['22'][0] == 'brocken', p; b = [t for t in r['tage'] if t['datum'] == '2026-12-20'][0]['brocken']; assert b['ampel'] == 'rot', b; ok += 1
# 15 Ampel grün nur bei wenig Wind UND Fernsicht/Sonne; Wochen-Ampel für jeden Programmtag
r = E.lauf(J('2026-12-16T20:00'), {t: (WD(boeen=40, wind=25, fern=4, sonne=180) if t == '2026-12-21' else WD(boeen=60, wind=40, fern=0, sonne=0)) for t in E.TAGE}, {}, None); p = plan(r)
amp = {t['datum'][-2:]: t['brocken']['ampel'] for t in r['tage'] if t.get('brocken')}
assert amp['21'] == 'gruen' and amp['18'] == 'gelb' and len(amp) == 6 and p['21'][0] == 'brocken', (amp, p); ok += 1
# 16 Alle Tage rot -> Brocken bleibt eingeplant (am wenigsten stürmischen Tag), klarer Hinweis
r = E.lauf(J('2026-12-16T20:00'), {t: WD(boeen=(80 if t != '2026-12-23' else 76), wind=55) for t in E.TAGE}, {}, None); p = plan(r)
assert 'brocken' in [v[0] for v in p.values()] and r.get('brocken_hinweis'), (p, r.get('brocken_hinweis')); ok += 1
# 17 Lichterzauber-Abend: stürmisch-nasser Abend am 18. -> Lichterzauber an anderem Schierke-Tag (19./20.)
def WA(abend_regen=10, abend_boeen=20, **kw):
    w = W(**kw); w['schierke']['abend'] = dict(regen_prob=abend_regen, regen_mm=abend_regen/20, boeen=abend_boeen, tmin=-1, glaette=False); return w
r = E.lauf(J('2026-12-16T20:00'), {t: (WA(abend_regen=95, abend_boeen=70) if t == '2026-12-18' else WA()) for t in E.TAGE}, {}, None); p = plan(r)
lz = [k for k, v in p.items() if v[1]]; assert lz and lz[0] in ('19', '20') and p[lz[0]][0] in ('schierke_wandern', 'brocken'), p
d = [x for x in r['tage'] if x.get('lichterzauber')][0]; assert d.get('lz_abend'), d; ok += 1; print('LZ-Abend:', p)
# 18 Werktag-Bonus: So 20. und Mo 21. gleich schlecht -> Therme am Montag
r = E.lauf(J('2026-12-16T20:00'), wetter(**{'2026-12-20': W(regen=85, mm=5), '2026-12-21': W(regen=85, mm=5)}), {}, None); p = plan(r)
assert p['21'][0] == 'therme', p; ok += 1; print('Werktag:', p)
# 19 Schnee statt Regen: Wanderung lieber im Schneefall als im Nieselregen
def WS(**kw):
    w = W(regen=45, mm=0.8, **kw)   # Tal wie die anderen Tage, nur in Schierke schneit es
    w['schierke'].update(regen_prob=80, regen_mm=3, tmax=-2, tmin=-5, regen_fl_mm=0.0, schnee_mm=3.0, schneedecke_cm=15)
    return w
r = E.lauf(J('2026-12-16T20:00'), {t: (WS() if t == '2026-12-21' else W(regen=45, mm=0.8)) for t in E.TAGE}, {}, None); p = plan(r)
assert p['21'][0] == 'schierke_wandern', p; ok += 1; print('Schnee:', p)
# 20 Gefühlte Kälte am Gipfel: -12 °C bei 30 km/h -> nicht grün
w = WD(boeen=40, wind=30, fern=4, sonne=180); w['gipfel'].update(tmin=-12, tmax=-10)
b = E.brocken_check(w); assert b['ampel'] == 'gelb' and b['gefuehlt'] <= -15, b
w['gipfel'].update(tmin=-22); assert E.brocken_check(w)['ampel'] == 'rot'; ok += 1
# 21 Heute bleibt stabil, außer bei Rot
r1 = E.lauf(J('2026-12-16T20:00'), wetter(), {}, None)
r = E.lauf(J('2026-12-18T06:00'), wetter(**{'2026-12-18': W(regen=80, mm=2)}), {}, r1)
assert plan(r)['18'][0] == 'schierke_wandern', plan(r)
r = E.lauf(J('2026-12-18T06:00'), wetter(**{'2026-12-18': W(sch=70, regen=80)}), {}, r1); d = [x for x in r['tage'] if x['datum'] == '2026-12-18'][0]
assert d.get('block') != 'schierke_wandern' and 'Heute umgestellt' in (d.get('grund') or ''), d; ok += 1
# 22 Glätte auf der Anfahrt -> Hinweis bei Höhle (Rübeland über Elbingerode)
w = wetter(); w['2026-12-23']['schierke']['glaette_fahrt'] = True
r = E.lauf(J('2026-12-16T20:00'), w, {}, None); d = [x for x in r['tage'] if x.get('block') == 'hoehle'][0]
if d['datum'] == '2026-12-23': assert any('Anfahrt' in n for n in d['notizen']), d
ok += 1
# 23 Modell meldet Niesel (Code 61, 0,3 mm), DWD sagt tagsüber 0,0 mm -> kein Regensymbol (Marc 17.12.)
tag = E.TAGE[2]; hrs = [f"{tag}T{h:02d}:00" for h in range(24)]
hz = {k: [0.0]*24 for k in ('temperature_2m','precipitation','snowfall','precipitation_probability','wind_gusts_10m','rain','showers',
      'apparent_temperature','wind_speed_10m','cloud_cover_low','visibility','snow_depth')}
hz.update(time=hrs, weather_code=[3]*24, temperature_2m=[4.0]*24, visibility=[20000.0]*24)
hz['weather_code'][11] = 61; hz['precipitation'][11] = 0.3; hz['rain'][11] = 0.3; hz['precipitation_probability'] = [16]*24
roh = {'tal': {'hourly': hz, 'daily': {}}}
dwd = {'tal': [dict(timestamp=f"{tag}T{h:02d}:00:00+01:00", temperature=4.0, precipitation=0.0, precipitation_probability=16,
                    wind_speed=10, wind_gust_speed=20, cloud_cover=80, visibility=20000, sunshine=0) for h in range(24)]}
w = E.tageswetter(roh)[tag]['tal']; assert w['code'] == 61, w            # ohne DWD: Modell sieht Niesel
w = E.tageswetter(roh, dwd)[tag]['tal']; assert w['code'] == 3 and w['regen_mm'] == 0.0, w; ok += 1
print('Tests grün:', ok, 'von 23')
