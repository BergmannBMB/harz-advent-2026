# -*- coding: utf-8 -*-
"""Harz im Advent – dynamische Tagesplanung (Marc, 16.12.2026).

Läuft 06:00 und 17:00 (Europe/Berlin) sowie nach jedem Haken auf dem Hetzner-Server:
  1. Wetter von Open-Meteo (Tal Wernigerode, Schierke, Brocken-Gipfel)
  2. Haken lesen (erledigt / fällt aus) aus dem nginx-WebDAV-Ordner
  3. Programmblöcke nach festen Regeln neu auf die Tage verteilen
  4. lage.json schreiben (die Seite liest sie per JavaScript)
Keine KI, keine Kosten. Regeln (Marc 16.12.2026 20:12 „Ja, so bauen“):
  Brocken-Gipfel nur bei Böen Gipfel < 60 km/h und ohne Eisregen,
  Wanderungen nur bei Böen < 50 km/h und ohne Glätte,
  ab 60 % Regenwahrscheinlichkeit Schlechtwetterziele vorziehen.
  Lichterzauber (18.–20.12., Schierke) immer mit einem Schierke-Tag kombinieren (Marc 20:13).
Überarbeitung 16.12.2026 21:10 (Marc): jeder Programmpunkt trägt ein Wetter-Etikett.
  Schlechtwetter-Tagesevent (Therme) → schlechtester Tag, Museum/Höhle → zweitschlechtester,
  Brocken → bester Sicht-Tag (wenig Wind, wenig tiefe Wolken, gute Sicht), Wanderung → bestes Draußen-Wetter,
  gemischte Ziele neutral. Öffnung: Therme, Höhle, Harzkristall täglich; Schloss+Tetzner nicht sonntags.
"""
from __future__ import annotations
import itertools, json, os, sys, urllib.request, urllib.parse, datetime as dt
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Berlin")
TAGE = [f"2026-12-{d}" for d in range(17, 25)]
WOCHENTAG = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]

ORTE = {  # Name: (Breite, Länge, Höhe m)
    "tal": (51.8355, 10.7854, 240),
    "schierke": (51.7663, 10.6667, 600),
    "gipfel": (51.7991, 10.6156, 1141),
}

# Programmblöcke. orig = Tag laut Reiseplan, fenster = erlaubte Tage, section = Anker auf der Seite
BLOECKE = {
    "schierke_wandern": dict(titel="Winterwanderung Elend–Schierke", section="d18", orig="2026-12-18",
                             fenster=TAGE[1:7], region="schierke", art="wandern", prio=2,
                             items=["wanderung", "feuerstein"],
                             etikett="Draußen-Tag", symbol="walk",
                             regel="Bestes Draußen-Wetter in Schierke: trocken, Böen unter 50 km/h, keine Glätte"),
    "glas_quedlinburg": dict(titel="Harzkristall und Quedlinburg", section="d19", orig="2026-12-19",
                             fenster=TAGE[1:6], region="nordost", art="markt", prio=3,
                             items=["harzkristall", "quedlinburg"],
                             etikett="Gemischt", symbol="cloudsun",
                             regel="Halb drinnen (Glasmanufaktur), halb draußen (Markt) – mittleres Wetter genügt; Quedlinburger Markt nur bis 22.12."),
    "brocken": dict(titel="Brockenbahn, Brockenhaus und Gipfel", section="d20", orig="2026-12-20",
                    fenster=TAGE[1:7], region="schierke", art="gipfel", prio=3, items=["brocken", "brockenhaus"],
                    etikett="Sicht-Tag", symbol="mountain",
                    regel="Bester Brocken-Tag: Böen am Gipfel unter 60 km/h, kein Eisregen, wenig tiefe Wolken, gute Fernsicht"),
    "schloss": dict(titel="Schloss, Holzkunst und Altstadt", section="d21", orig="2026-12-21",
                    fenster=["2026-12-18", "2026-12-19", "2026-12-21", "2026-12-22", "2026-12-23"],
                    region="wernigerode", art="stadt", prio=3, items=["schloss", "tetzner"],
                    etikett="Stadt-Tag", symbol="castle",
                    regel="Fast wetterunabhängig (Schloss drinnen, kurze Wege) – füllt die übrigen Tage; nicht sonntags (Tetzner-Laden)"),
    "therme": dict(titel="Saunatag in Thale", section="d22", orig="2026-12-22",
                   fenster=TAGE[1:7], region="thale", art="therme", prio=2, items=["therme"],
                   etikett="Schlechtwetter-Tagesevent", symbol="rain2",
                   regel="Ganzer Tag drinnen – kommt auf den voraussichtlich schlechtesten Tag"),
    "hoehle": dict(titel="Baumannshöhle und Kloster Michaelstein", section="d23", orig="2026-12-23",
                   fenster=TAGE[1:7], region="ruebeland", art="innen", prio=2, items=["hoehle", "kloster"],
                   etikett="Schlechtwetter-Tag", symbol="cave",
                   regel="Höhle und Kloster drinnen – kommt auf den zweitschlechtesten Tag"),
}
LICHTERZAUBER_TAGE = ["2026-12-18", "2026-12-19", "2026-12-20"]  # offiziell 28.11.2026–03.01.2027 jeweils Fr–So (Veranstaltungsseite, abgerufen 16.12.2026)
RESERVE_INNEN = ["Luftfahrtmuseum Wernigerode", "Zinnfigurenmuseum Goslar", "Meiers Wunder in Holz (Altenau)"]
RESERVE_DRAUSSEN = ["Ilsetal Ilsenburg", "Sandsteinhöhlen Blankenburg", "Panoramaweg Schierke"]
ALLE_ITEMS = [i for b in BLOECKE.values() for i in b["items"]] + ["lichterzauber", "altstadt17"]

GRENZE_GIPFEL = 60   # km/h Böen
GRENZE_WANDERN = 50  # km/h Böen
GRENZE_REGEN = 60    # % Regenwahrscheinlichkeit
EISCODES = {56, 57, 66, 67}

# ------------------------------------------------------------------ Wetter
def wetter_laden() -> dict:
    out = {}
    for name, (lat, lon, h) in ORTE.items():
        q = dict(latitude=lat, longitude=lon, elevation=h, timezone="Europe/Berlin",
                 start_date=TAGE[0], end_date=TAGE[-1], wind_speed_unit="kmh",
                 hourly="temperature_2m,apparent_temperature,precipitation_probability,precipitation,weather_code,"
                        "wind_speed_10m,wind_gusts_10m,cloud_cover_low,visibility",
                 daily="weather_code,temperature_2m_max,temperature_2m_min,apparent_temperature_max,"
                       "apparent_temperature_min,precipitation_probability_max,precipitation_sum,"
                       "wind_speed_10m_max,wind_gusts_10m_max")
        url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(q)
        req = urllib.request.Request(url, headers={"User-Agent": "HarzGuide/1.0"})
        out[name] = json.load(urllib.request.urlopen(req, timeout=30))
    return out

def tageswetter(roh: dict) -> dict:
    """Je Tag und Ort: Anzeige- und Entscheidungswerte (Tageszeit 09–16 Uhr)."""
    res = {}
    for tag in TAGE:
        res[tag] = {}
        for ort, d in roh.items():
            hz = d["hourly"]; dl = d["daily"]
            idx = [i for i, t in enumerate(hz["time"]) if t.startswith(tag) and 9 <= int(t[11:13]) <= 16]
            fr = [i for i, t in enumerate(hz["time"]) if t.startswith(tag) and 7 <= int(t[11:13]) <= 16]
            if not idx:
                continue
            g = lambda k: [hz[k][i] for i in idx if hz[k][i] is not None]
            glaette = any((hz["temperature_2m"][i] is not None and hz["temperature_2m"][i] <= 1.0 and
                           (hz["precipitation"][i] or 0) > 0.1) or hz["weather_code"][i] in EISCODES for i in fr)
            eis = any(hz["weather_code"][i] in EISCODES for i in fr)
            codes = [hz["weather_code"][i] for i in idx if hz["weather_code"][i] is not None]
            mm_tag = sum(g("precipitation"))
            if mm_tag < 0.2:  # tagsüber praktisch trocken: häufigste Bewölkungsstufe
                trocken = [c for c in codes if c <= 48] or [3]
                code_tag = max(set(trocken), key=trocken.count)
            else:             # tagsüber Niederschlag: kräftigste Stunde
                code_tag = max(codes)
            res[tag][ort] = dict(
                code=code_tag, tmax=max(g("temperature_2m")), tmin=min(g("temperature_2m")),
                gefuehlt_max=max(g("apparent_temperature")), gefuehlt_min=min(g("apparent_temperature")),
                regen_prob=max(g("precipitation_probability") or [0]),
                regen_mm=round(mm_tag, 1),
                wind=round(max(g("wind_speed_10m") or [0])), boeen=round(max(g("wind_gusts_10m") or [0])),
                wolken_tief=round(sum(g("cloud_cover_low")) / max(len(g("cloud_cover_low")), 1)),
                sicht_km=round(sorted(g("visibility"))[len(g("visibility")) // 2] / 1000, 1) if g("visibility") else None,
                glaette=glaette, eis=eis)
    return res

# ------------------------------------------------------------------ Bewertung
def draussen_note(w: dict) -> float:
    """0 (scheußlich) bis 10 (ideal) für einen Ort, Tageszeit 9–16 Uhr."""
    if not w:
        return 5.0
    n = 10.0
    n -= w["regen_prob"] / 15.0                       # 90 % → −6
    n -= min(w.get("regen_mm") or 0, 6) * 0.6         # 5 mm → −3
    n -= max(0, w["boeen"] - 30) / 8.0                # 70 km/h → −5
    n -= 2.0 if w["glaette"] else 0
    n -= 1.0 if (w.get("gefuehlt_max") is not None and w["gefuehlt_max"] < -5) else 0
    return round(max(0.0, min(10.0, n)), 1)

def sicht_note(w: dict) -> float:
    """0–10: Fernsicht am Brocken-Gipfel (tiefe Wolken, Sichtweite, Nebel)."""
    if not w:
        return 5.0
    n = 10.0 - w["wolken_tief"] / 12.0                # 100 % → −8,3
    sk = w.get("sicht_km")
    if sk is not None:
        n -= 3.0 if sk < 1 else (1.5 if sk < 5 else 0)
    n -= 2.0 if w.get("code") in (45, 48) else 0
    n -= w["regen_prob"] / 40.0
    return round(max(0.0, min(10.0, n)), 1)

def passung(block: str, w: dict) -> int:
    """1–5 Sterne: wie gut passt der Programmpunkt zum Wetter dieses Tages (Marc 16.12.2026 21:11)."""
    art = BLOECKE[block]["art"]
    tal, sch, gip = w.get("tal", {}), w.get("schierke", {}), w.get("gipfel", {})
    q = draussen_note(tal)
    if art == "wandern":
        v = 1 if (sch and (sch["boeen"] >= GRENZE_WANDERN or sch["glaette"])) else draussen_note(sch) / 2
    elif art == "gipfel":
        v = 1 if (gip and (gip["boeen"] >= GRENZE_GIPFEL or gip["eis"])) else (0.75 * sicht_note(gip) + 0.25 * draussen_note(gip)) / 2
    elif art == "markt":
        v = 2.5 + q * 0.25
    elif art == "stadt":
        v = 3 + q * 0.2
    else:  # therme, innen: je schlechter das Wetter draußen, desto besser die Wahl
        v = 2 + (10 - q) * 0.3
    return int(max(1, min(5, round(v))))

def bewerte(block: str, tag: str, w: dict) -> tuple[float, list[str]]:
    b = BLOECKE[block]; s = 0.0; notes = []
    tal, sch, gip = w.get("tal", {}), w.get("schierke", {}), w.get("gipfel", {})
    q_tal = draussen_note(tal)
    if b["art"] == "gipfel":
        sn = sicht_note(gip)
        s += sn + 0.3 * draussen_note(gip)
        if gip and (gip["boeen"] >= GRENZE_GIPFEL or gip["eis"]):
            s -= 8; notes.append(f"Gipfel: Böen bis {gip['boeen']} km/h{' und Eisregen' if gip['eis'] else ''} – kein Gipfelspaziergang")
        if sn < 4:
            notes.append("Gipfel vermutlich in Wolken – Sicht schlecht, Brockenhaus im Fokus")
        if gip and gip["regen_prob"] >= GRENZE_REGEN:
            notes.append(f"Regen-/Schneerisiko {gip['regen_prob']} % am Gipfel")
    elif b["art"] == "wandern":
        s += draussen_note(sch)
        if sch and (sch["boeen"] >= GRENZE_WANDERN or sch["glaette"]):
            s -= 6; notes.append(f"Wanderung: {'Glättegefahr' if sch['glaette'] else ''}{' und ' if sch['glaette'] and sch['boeen'] >= GRENZE_WANDERN else ''}{'Böen bis %d km/h' % sch['boeen'] if sch['boeen'] >= GRENZE_WANDERN else ''} – kürzen oder verschieben")
        if sch and sch["regen_prob"] >= GRENZE_REGEN:
            notes.append(f"Regenrisiko {sch['regen_prob']} %")
    elif b["art"] == "markt":
        s += 0.4 * q_tal
        if tal and tal["regen_prob"] >= GRENZE_REGEN:
            notes.append(f"Regenrisiko {tal['regen_prob']} % – Markt eher kurz")
        if tal and tal["glaette"]:
            notes.append("Glätte möglich – vorsichtig fahren")
    elif b["art"] == "stadt":
        s += 0.2 * q_tal
    elif b["art"] == "therme":
        s += 1.0 * (10 - q_tal)
    elif b["art"] == "innen":
        s += 0.6 * (10 - q_tal)
    return s, notes

def plane(wetter: dict, status: dict, fix: dict, start: str) -> dict:
    """fix: {tag: block|None} für Tage vor start (bleiben). Gibt {tag: block|None} zurück."""
    frei = [t for t in TAGE[1:7] if t >= start]
    erledigt = {b for b, B in BLOECKE.items() if B["items"] and all(status.get(i) == "done" for i in B["items"][:1])}
    vergeben = {b for b in fix.values() if b}
    # Ausgefallene Blöcke aus der Vergangenheit kommen zurück in den Pool
    for t, b in list(fix.items()):
        if b and status.get(BLOECKE[b]["items"][0]) == "skip":
            vergeben.discard(b)
    pool = [b for b in BLOECKE if b not in vergeben and b not in erledigt]
    lz_erledigt = status.get("lichterzauber") == "done"
    best, best_s = None, -1e9
    cache = {}
    def sc(b, t):
        if (b, t) not in cache:
            cache[(b, t)] = bewerte(b, t, wetter.get(t, {}))[0]
        return cache[(b, t)]
    slots = frei + [None] * len(pool)
    for perm in set(itertools.permutations(slots, len(pool))):
        if any(perm[i] is not None and perm[i] not in BLOECKE[b]["fenster"] for i, b in enumerate(pool)):
            continue
        tagbel = [p for p in perm if p]
        if len(tagbel) != len(set(tagbel)):
            continue
        s = 0.0
        for b, t in zip(pool, perm):
            if t is None:
                s -= BLOECKE[b]["prio"] * 5
                continue
            s += sc(b, t)
            if t != BLOECKE[b]["orig"]:
                s -= 0.8   # leichte Treue zum Originalplan, damit kleine Prognoseschwankungen nichts umwerfen
        plan = dict(fix); plan.update({t: None for t in frei})
        plan.update({t: b for b, t in zip(pool, perm) if t})
        if not lz_erledigt and status.get("lichterzauber") != "skip":
            if not any(plan.get(t) and BLOECKE[plan[t]]["region"] == "schierke" for t in LICHTERZAUBER_TAGE if t >= start):
                s -= 10
        if s > best_s:
            best_s, best = s, plan
    return best

def lichterzauber_tag(plan: dict, start: str, status: dict) -> str | None:
    if status.get("lichterzauber") in ("done", "skip"):
        return None
    kand = [t for t in LICHTERZAUBER_TAGE if t >= start and plan.get(t) and BLOECKE[plan[t]]["region"] == "schierke"]
    pref = [t for t in kand if plan[t] == "schierke_wandern"]
    return (pref or kand or [None])[0]

# ------------------------------------------------------------------ Ablauf
def tagname(t: str) -> str:
    d = dt.date.fromisoformat(t)
    return f"{WOCHENTAG[d.weekday()]} {d.day}.12."

def lauf(jetzt: dt.datetime, wetter: dict, status: dict, vorher: dict | None) -> dict:
    heute = jetzt.date().isoformat()
    start = heute if jetzt.hour < 12 else (jetzt.date() + dt.timedelta(days=1)).isoformat()
    alt = (vorher or {}).get("plan_roh") or {t: b for b, B in BLOECKE.items() for t in [B["orig"]]}
    fix = {t: alt.get(t) for t in TAGE[1:7] if t < start}
    plan = plane(wetter, status, fix, start)
    lz = lichterzauber_tag(plan, start, status)
    tage = []
    for t in TAGE:
        b = plan.get(t)
        eintrag = dict(datum=t, name=tagname(t), wetter=wetter.get(t, {}), vergangen=t < start)
        if t == TAGE[0]:
            eintrag.update(titel="Ankommen in Wernigerode", section="d17")
        elif t == TAGE[-1]:
            eintrag.update(titel="Abreise", section="d24")
        elif b:
            B = BLOECKE[b]
            score, notes = bewerte(b, t, wetter.get(t, {}))
            w_t = wetter.get(t, {})
            q = draussen_note(w_t.get("schierke" if B["art"] == "wandern" else "tal", {}))
            sn = sicht_note(w_t.get("gipfel", {}))
            kand = [x for x in TAGE[1:7] if x >= start]
            qs = sorted(kand, key=lambda x: draussen_note(wetter.get(x, {}).get("tal", {})))
            rang = qs.index(t) + 1 if t in qs else None
            if B["art"] == "therme":
                warum = f"Draußen-Note {q}/10" + (" – schlechtester Tag der verbleibenden Woche" if rang == 1 else f" – {rang}.-schlechtester Tag")
            elif B["art"] == "innen":
                warum = f"Draußen-Note {q}/10" + (f" – {rang}.-schlechtester Tag" if rang and rang > 1 else " – schlechtester Tag")
            elif B["art"] == "gipfel":
                warum = f"Brocken-Sicht {sn}/10, Böen Gipfel {w_t.get('gipfel', {}).get('boeen', '–')} km/h"
            elif B["art"] == "wandern":
                warum = f"Draußen-Note Schierke {q}/10, Böen {w_t.get('schierke', {}).get('boeen', '–')} km/h"
            else:
                warum = f"Draußen-Note {q}/10 – passt"
            grund = None
            if t != B["orig"]:
                grund = f"Verlegt vom {tagname(B['orig'])} ({B['etikett']}): {warum}"
            eintrag.update(block=b, titel=B["titel"], section=B["section"], notizen=notes,
                           verschoben=(t != B["orig"]), urspruenglich=tagname(B["orig"]), grund=grund,
                           etikett=B["etikett"], symbol=B["symbol"], regel=B["regel"], warum=warum,
                           sterne=passung(b, w_t))
        else:
            eintrag.update(titel="Freier Tag – Reserve", section="reserve", notizen=[])
        if t == lz:
            eintrag["lichterzauber"] = True
        if wetter.get(t):
            eintrag["noten"] = dict(draussen=draussen_note(wetter[t].get("tal", {})), sicht=sicht_note(wetter[t].get("gipfel", {})))
        w = wetter.get(t, {}).get("tal")
        if w and t not in (TAGE[0], TAGE[-1]) and not eintrag.get("vergangen"):
            if w["regen_prob"] >= GRENZE_REGEN:
                eintrag["reserve_tipp"] = "Schlechtwetter-Alternativen: " + ", ".join(RESERVE_INNEN)
            elif w["boeen"] < 40 and w["regen_prob"] < 30 and not w["glaette"]:
                eintrag["reserve_tipp"] = "Gutes Draußen-Wetter – Reserve: " + ", ".join(RESERVE_DRAUSSEN)
        tage.append(eintrag)
    kuenftig = {plan.get(t) for t in TAGE[1:7] if t >= start}
    offen = [BLOECKE[b]["titel"] for b in BLOECKE if b not in kuenftig
             and status.get(BLOECKE[b]["items"][0]) != "done"
             and (b not in plan.values() or status.get(BLOECKE[b]["items"][0]) == "skip")]
    if status.get("lichterzauber") not in ("done", "skip") and not lz and heute <= LICHTERZAUBER_TAGE[-1]:
        offen.append("Lichterzauber Schierke (nur bis 20.12.)")
    return dict(stand=jetzt.isoformat(timespec="minutes"), planung_ab=start, tage=tage,
                plan_roh={t: plan.get(t) for t in TAGE[1:7]}, nicht_eingeplant=offen, status=status,
                regeln=dict(gipfel_boeen=GRENZE_GIPFEL, wandern_boeen=GRENZE_WANDERN, regen=GRENZE_REGEN),
                etiketten=[dict(titel=B["titel"], etikett=B["etikett"], symbol=B["symbol"], regel=B["regel"]) for B in BLOECKE.values()],
                quelle="Open-Meteo (Wernigerode 240 m, Schierke 600 m, Brockengipfel 1141 m) · alle Wetterwerte für die Tageszeit 9–16 Uhr")

def haken_lesen(ordner: str) -> dict:
    st = {}
    if os.path.isdir(ordner):
        for f in os.listdir(ordner):
            name, _, art = f.rpartition(".")
            if name in ALLE_ITEMS and art in ("done", "skip"):
                st[name] = art
    return st

def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--haken", default="/opt/bmb/harz/haken")
    ap.add_argument("--ausgabe", required=True)
    ap.add_argument("--jetzt", help="ISO-Zeit für Tests")
    a = ap.parse_args()
    jetzt = dt.datetime.fromisoformat(a.jetzt).replace(tzinfo=TZ) if a.jetzt else dt.datetime.now(TZ)
    if jetzt.date() > dt.date(2026, 12, 24):
        print("Reise vorbei – nichts zu tun"); return 0
    vorher = None
    if os.path.exists(a.ausgabe):
        vorher = json.load(open(a.ausgabe, encoding="utf-8"))
    roh = wetter_laden()
    erg = lauf(jetzt, tageswetter(roh), haken_lesen(a.haken), vorher)
    tmp = a.ausgabe + ".tmp"
    json.dump(erg, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, a.ausgabe)
    print(json.dumps({t["name"]: [t["titel"], t.get("verschoben"), t.get("lichterzauber")] for t in erg["tage"]},
                     ensure_ascii=False))
    return 0

if __name__ == "__main__":
    sys.exit(main())
