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
Überarbeitung 16.12.2026 23:10 (Marc: „30 km/h stimmen nie und nimmer, ich habe Sturmwarnung“):
  Open-Meteo-Gittermodell glättet den Gipfel weg (16.12. gemessen 50–60 km/h Mittelwind, Modell 24–29).
  Jetzt Hauptquelle DWD-Stationsprognose MOSMIX (Brocken 10453, Schierke N601, Wernigerode 10454) über
  Bright Sky + amtliche DWD-Warnungen (Warnzelle Stadt Wernigerode, umfasst Brocken und Schierke).
  Brocken-Ampel: rot bei DWD-Sturm-/Orkan-/Glatteiswarnung, Böen ≥ 75 km/h, Mittelwind ≥ 50 km/h oder Eisregen;
  grün bei Böen < 55 und Mittelwind < 35 km/h UND Fernsicht (≥ 10 km mind. 2 h oder ≥ 1 h Sonne); sonst gelb.
  Der Brocken hat höchste Priorität: er wird nie gestrichen, sondern auf den Tag mit der besten Ampel gelegt.
Feinschliff 16.12.2026 23:14 (Marc „Ja, alle einbauen“):
  1 Lichterzauber nach Abendwetter Schierke 17–20 Uhr, 2 Werktag-Bonus für Therme/Brocken (weniger Andrang),
  3 Schnee ist für die Wanderung ein Plus, Regen ein Minus, 4 gefühlte Kälte am Gipfel (Windchill) in der Ampel,
  5 Glätte auf der Anfahrt (8–10 und 15–18 Uhr) als Hinweis/Abzug, 6 Stabilität: heute nur bei Rot umplanen,
  Umplanen gegenüber dem letzten Plan kostet mehr, je weiter der Tag entfernt ist (unsichere Prognose).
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
                             regel="Bestes Draußen-Wetter in Schierke: Böen unter 50 km/h, keine Glätte, keine DWD-Sturm-/Glättewarnung. Schneefall und Schneedecke sind ein Plus, Regen ein Minus"),
    "glas_quedlinburg": dict(titel="Harzkristall und Quedlinburg", section="d19", orig="2026-12-19",
                             fenster=TAGE[1:6], region="nordost", art="markt", prio=3,
                             items=["harzkristall", "quedlinburg"],
                             etikett="Gemischt", symbol="cloudsun",
                             regel="Halb drinnen (Glasmanufaktur), halb draußen (Markt) – mittleres Wetter genügt; Quedlinburger Markt nur bis 22.12."),
    "brocken": dict(titel="Brockenbahn, Brockenhaus und Gipfel", section="d20", orig="2026-12-20",
                    fenster=TAGE[1:7], region="schierke", art="gipfel", prio=8, items=["brocken", "brockenhaus"],
                    etikett="Brocken-Ampel", symbol="mountain",
                    regel="Wichtigster Punkt, wird nie gestrichen: Tag mit der besten Brocken-Ampel (DWD-Station Brocken). Rot = Sturmwarnung, Böen ab 75 oder Mittelwind ab 50 km/h, Eisregen. Grün = Böen unter 55 und Mittelwind unter 35 km/h plus Fernsicht oder Sonne. Gefühlte Kälte ab −15 °C höchstens gelb, ab −28 °C rot. Werktage bevorzugt (Brockenbahn weniger voll)"),
    "schloss": dict(titel="Schloss, Holzkunst und Altstadt", section="d21", orig="2026-12-21",
                    fenster=["2026-12-18", "2026-12-19", "2026-12-21", "2026-12-22", "2026-12-23"],
                    region="wernigerode", art="stadt", prio=3, items=["schloss", "tetzner"],
                    etikett="Stadt-Tag", symbol="castle",
                    regel="Fast wetterunabhängig (Schloss drinnen, kurze Wege) – füllt die übrigen Tage; nicht sonntags (Tetzner-Laden)"),
    "therme": dict(titel="Saunatag in Thale", section="d22", orig="2026-12-22",
                   fenster=TAGE[1:7], region="thale", art="therme", prio=2, items=["therme"],
                   etikett="Schlechtwetter-Tagesevent", symbol="rain2",
                   regel="Ganzer Tag drinnen – kommt auf den voraussichtlich schlechtesten Tag; bei ähnlichem Wetter lieber werktags (weniger Andrang)"),
    "hoehle": dict(titel="Baumannshöhle und Kloster Michaelstein", section="d23", orig="2026-12-23",
                   fenster=TAGE[1:7], region="ruebeland", art="innen", prio=2, items=["hoehle", "kloster"],
                   etikett="Schlechtwetter-Tag", symbol="cave",
                   regel="Höhle und Kloster drinnen – kommt auf den zweitschlechtesten Tag; Hinweis bei Glätte auf der Anfahrt über Elbingerode"),
}
LICHTERZAUBER_TAGE = ["2026-12-18", "2026-12-19", "2026-12-20"]  # offiziell 28.11.2026–03.01.2027 jeweils Fr–So (Veranstaltungsseite, abgerufen 16.12.2026)
RESERVE_INNEN = ["Luftfahrtmuseum Wernigerode", "Zinnfigurenmuseum Goslar", "Meiers Wunder in Holz (Altenau)"]
RESERVE_DRAUSSEN = ["Ilsetal Ilsenburg", "Sandsteinhöhlen Blankenburg", "Panoramaweg Schierke"]
ALLE_ITEMS = [i for b in BLOECKE.values() for i in b["items"]] + ["lichterzauber", "altstadt17"]

GRENZE_GIPFEL = 75        # km/h Böen am Gipfel: ab hier rot (Sturm, Beaufort 9)
GIPFEL_WIND_ROT = 50      # km/h Mittelwind am Gipfel: ab hier rot
GIPFEL_BOEEN_GUT = 55     # km/h Böen: darunter Wind-Ampel grün
GIPFEL_WIND_GUT = 35      # km/h Mittelwind: darunter Wind-Ampel grün
DWD_STATIONEN = {"tal": "10454", "schierke": "N601", "gipfel": "10453"}
WARN_STURM = ("STURM", "ORKAN")
WARN_GLATT = ("GLATTEIS", "GLÄTTE", "EISREGEN")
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
                        "wind_speed_10m,wind_gusts_10m,cloud_cover_low,visibility,rain,showers,snowfall,snow_depth",
                 daily="weather_code,temperature_2m_max,temperature_2m_min,apparent_temperature_max,"
                       "apparent_temperature_min,precipitation_probability_max,precipitation_sum,"
                       "wind_speed_10m_max,wind_gusts_10m_max")
        url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(q)
        req = urllib.request.Request(url, headers={"User-Agent": "HarzGuide/1.0"})
        out[name] = json.load(urllib.request.urlopen(req, timeout=30))
    return out

def _json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "HarzGuide/1.0"})
    return json.load(urllib.request.urlopen(req, timeout=30))

def dwd_laden() -> dict:
    """DWD-Stationsprognosen (MOSMIX) stündlich je Ort; bei Ausfall eines Orts fehlt er (Fallback Open-Meteo)."""
    out = {}
    for ort, st in DWD_STATIONEN.items():
        try:
            q = dict(wmo_station_id=st, date=TAGE[0], last_date=TAGE[-1] + "T23:00", tz="Europe/Berlin")
            d = _json("https://api.brightsky.dev/weather?" + urllib.parse.urlencode(q))
            fc = {s["id"] for s in d.get("sources", []) if s.get("observation_type") == "forecast"}
            out[ort] = [r for r in d.get("weather", []) if r.get("source_id") in fc]
        except Exception as ex:  # noqa: BLE001
            print(f"DWD {ort} nicht erreichbar: {ex}", file=sys.stderr)
    return out

def warnungen_laden() -> list | None:
    """Amtliche DWD-Warnungen für die Warnzelle Stadt Wernigerode (inkl. Brocken, Schierke)."""
    try:
        d = _json("https://api.brightsky.dev/alerts?lat=51.7991&lon=10.6156&tz=Europe/Berlin")
        return [dict(event=a.get("event_de") or "", onset=a.get("onset"), expires=a.get("expires"),
                     headline=a.get("headline_de") or "", severity=a.get("severity")) for a in d.get("alerts", [])]
    except Exception as ex:  # noqa: BLE001
        print(f"DWD-Warnungen nicht erreichbar: {ex}", file=sys.stderr)
        return None

def tageswetter(roh: dict, dwd: dict | None = None, warn: list | None = None) -> dict:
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
            hh = lambda a, b: [i for i, t in enumerate(hz["time"]) if t.startswith(tag) and a <= int(t[11:13]) <= b]
            fahrt = hh(8, 10) + hh(15, 18)
            glaette_fahrt = any((hz["temperature_2m"][i] is not None and hz["temperature_2m"][i] <= 1.0 and
                                 (hz["precipitation"][i] or 0) > 0.1) or (hz["snowfall"][i] or 0) > 0.3 or
                                hz["weather_code"][i] in EISCODES for i in fahrt)
            ab = hh(17, 20)
            abend = dict(regen_prob=max([hz["precipitation_probability"][i] or 0 for i in ab] or [0]),
                         regen_mm=round(sum(hz["precipitation"][i] or 0 for i in ab), 1),
                         boeen=round(max([hz["wind_gusts_10m"][i] or 0 for i in ab] or [0])),
                         tmin=min([hz["temperature_2m"][i] for i in ab if hz["temperature_2m"][i] is not None] or [0]),
                         glaette=any((hz["temperature_2m"][i] or 9) <= 1.0 and (hz["precipitation"][i] or 0) > 0.1 for i in ab)) if ab else None
            fl = round(sum((hz["rain"][i] or 0) + (hz["showers"][i] or 0) for i in idx), 1)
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
                glaette=glaette, eis=eis, quelle="Open-Meteo",
                regen_fl_mm=fl, schnee_mm=round(max(0.0, mm_tag - fl), 1),
                schneedecke_cm=round(max([x or 0 for x in g("snow_depth")] or [0]) * 100),
                glaette_fahrt=glaette_fahrt, abend=abend)
            # DWD-Stationsprognose überschreibt, wo vorhanden (Marc 16.12. 23:04)
            hs = [r for r in (dwd or {}).get(ort, []) if r["timestamp"].startswith(tag) and 9 <= int(r["timestamp"][11:13]) <= 16]
            if len(hs) >= 4:
                v = lambda k: [r[k] for r in hs if r.get(k) is not None]
                w = res[tag][ort]
                if v("wind_speed"): w["wind"] = round(max(v("wind_speed")))
                if v("wind_gust_speed"): w["boeen"] = round(max(v("wind_gust_speed")))
                if v("temperature"): w["tmax"], w["tmin"] = max(v("temperature")), min(v("temperature"))
                if v("precipitation"): w["regen_mm"] = round(sum(v("precipitation")), 1)
                if v("precipitation_probability"): w["regen_prob"] = max(v("precipitation_probability"))
                if v("cloud_cover"): w["wolken"] = round(sum(v("cloud_cover")) / len(v("cloud_cover")))
                vis = sorted(v("visibility"))
                if vis:
                    w["sicht_km"] = round(vis[len(vis) // 2] / 1000, 1)
                    w["fernsicht_h"] = sum(1 for x in vis if x >= 10000)
                    w["nebel_h"] = sum(1 for x in vis if x < 1000)
                w["sonne_min"] = round(sum(v("sunshine")))
                w["glaette"] = w["glaette"] or any((r.get("temperature") or 9) <= 1.0 and (r.get("precipitation") or 0) > 0.1 for r in hs)
                fl_d = sum(r.get("precipitation") or 0 for r in hs if (r.get("temperature") if r.get("temperature") is not None else 9) > 0.5)
                w["regen_fl_mm"] = round(fl_d, 1); w["schnee_mm"] = round(max(0.0, w["regen_mm"] - fl_d), 1)
                hf = [r for r in (dwd or {}).get(ort, []) if r["timestamp"].startswith(tag) and (8 <= int(r["timestamp"][11:13]) <= 10 or 15 <= int(r["timestamp"][11:13]) <= 18)]
                w["glaette_fahrt"] = w["glaette_fahrt"] or any((r.get("temperature") or 9) <= 1.0 and (r.get("precipitation") or 0) > 0.1 for r in hf)
                ha = [r for r in (dwd or {}).get(ort, []) if r["timestamp"].startswith(tag) and 17 <= int(r["timestamp"][11:13]) <= 20]
                if len(ha) >= 3:
                    w["abend"] = dict(regen_prob=max(r.get("precipitation_probability") or 0 for r in ha),
                                      regen_mm=round(sum(r.get("precipitation") or 0 for r in ha), 1),
                                      boeen=round(max(r.get("wind_gust_speed") or 0 for r in ha)),
                                      tmin=min(r.get("temperature") if r.get("temperature") is not None else 0 for r in ha),
                                      glaette=any((r.get("temperature") or 9) <= 1.0 and (r.get("precipitation") or 0) > 0.1 for r in ha))
                if w["code"] > 48 and w["regen_mm"] < 0.2:
                    # DWD: tagsüber trocken -> kein Regen-/Schneesymbol aus dem Gittermodell (Marc 17.12.)
                    wk = w.get("wolken", 100)
                    w["code"] = 1 if wk < 25 else 2 if wk < 65 else 3
                if w["code"] <= 3 and w.get("nebel_h", 0) >= 4:
                    w["code"] = 45
                w["quelle"] = "DWD"
            elif ort == "gipfel":
                # Fallback: Gittermodell unterschätzt den Gipfelwind etwa um die Hälfte (Messung 16.12.2026)
                w = res[tag][ort]; w["wind"] = round(w["wind"] * 2); w["boeen"] = max(w["boeen"], round(w["wind"] * 1.3))
                w["quelle"] = "Modell, korrigiert (DWD nicht erreichbar)"
        # amtliche Warnungen, die die Tageszeit 9–16 Uhr berühren
        if warn is not None:
            a, b = dt.datetime.fromisoformat(tag + "T09:00+01:00"), dt.datetime.fromisoformat(tag + "T16:59+01:00")
            res[tag]["warnungen"] = sorted({x["event"] for x in warn if x.get("onset") and
                                            dt.datetime.fromisoformat(x["onset"]) <= b and
                                            (not x.get("expires") or dt.datetime.fromisoformat(x["expires"]) >= a)})
    return res

# ------------------------------------------------------------------ Bewertung
def draussen_note(w: dict, schnee_ok: bool = False) -> float:
    """0 (scheußlich) bis 10 (ideal) für einen Ort, Tageszeit 9–16 Uhr.
    schnee_ok (Winterwanderung): Schnee zählt kaum als Niederschlag, Schneedecke ist ein Plus."""
    if not w:
        return 5.0
    n = 10.0
    mm = w.get("regen_mm") or 0
    fl = w.get("regen_fl_mm")
    if schnee_ok and fl is not None:
        anteil = min(1.0, fl / mm) if mm > 0.05 else 1.0
        n -= w["regen_prob"] / 15.0 * (0.35 + 0.65 * anteil)
        n -= min(fl, 6) * 0.6
        n += 1.0 if (w.get("schneedecke_cm") or 0) >= 5 else 0
        sm = w.get("schnee_mm") or 0
        n += 0.5 if 0.5 <= sm <= 8 else (-1.0 if sm > 15 else 0)
    else:
        n -= w["regen_prob"] / 15.0                       # 90 % → −6
        n -= min(mm, 6) * 0.6                             # 5 mm → −3
    n -= max(0, w["boeen"] - 30) / 8.0                # 70 km/h → −5
    n -= 2.0 if w["glaette"] else 0
    n -= 1.0 if (w.get("gefuehlt_max") is not None and w["gefuehlt_max"] < -5) else 0
    return round(max(0.0, min(10.0, n)), 1)

def sicht_note(w: dict) -> float:
    """0–10: Fernsicht am Brocken-Gipfel (tiefe Wolken, Sichtweite, Nebel)."""
    if not w:
        return 5.0
    if w.get("fernsicht_h") is not None:  # DWD: Stunden mit ≥ 10 km Sicht und Sonnenminuten (9–16 Uhr)
        n = 10.0 * (0.6 * min(w["fernsicht_h"], 6) / 6 + 0.4 * min(w.get("sonne_min") or 0, 180) / 180)
        n -= 1.5 if w["regen_prob"] >= GRENZE_REGEN else 0
        return round(max(0.0, min(10.0, n)), 1)
    n = 10.0 - w["wolken_tief"] / 12.0                # 100 % → −8,3
    sk = w.get("sicht_km")
    if sk is not None:
        n -= 3.0 if sk < 1 else (1.5 if sk < 5 else 0)
    n -= 2.0 if w.get("code") in (45, 48) else 0
    n -= w["regen_prob"] / 40.0
    return round(max(0.0, min(10.0, n)), 1)

def abend_note(a: dict | None) -> float:
    """0–10: Abendwetter 17–20 Uhr (Lichterzauber, Rückfahrt)."""
    if not a:
        return 5.0
    n = 10.0 - a["regen_prob"] / 15.0 - min(a["regen_mm"], 4) * 0.8 - max(0, a["boeen"] - 30) / 6.0 - (2.0 if a["glaette"] else 0)
    return round(max(0.0, min(10.0, n)), 1)

def windchill(t: float, v: float) -> float:
    """Gefühlte Temperatur nach Windchill-Formel (DWD/Environment Canada), v in km/h."""
    if v is None or t is None or v < 5 or t > 10:
        return t
    return round(13.12 + 0.6215 * t - 11.37 * v ** 0.16 + 0.3965 * t * v ** 0.16, 1)

def ist_werktag(tag: str) -> bool:
    return dt.date.fromisoformat(tag).weekday() < 5

FAHRT = {"ruebeland": ("schierke", "Anfahrt über Elbingerode (B27, Höhenlage)"), "schierke": ("schierke", "Anfahrt Richtung Elend/Schierke"),
         "thale": ("tal", "Anfahrt nach Thale"), "nordost": ("tal", "Anfahrt Blankenburg/Quedlinburg")}

def ko_block(block: str, w: dict) -> str | None:
    """Grund, warum ein Block an diesem Tag ausfallen muss (rot) – sonst None."""
    art = BLOECKE[block]["art"]; sch = w.get("schierke") or {}
    if art == "gipfel":
        bc = brocken_check(w); return bc["text"] if bc["ko"] else None
    if art == "wandern":
        ww = _warn(w, WARN_STURM + WARN_GLATT)
        if ww: return "DWD-Warnung " + ", ".join(ww).lower()
        if sch and sch["boeen"] >= GRENZE_WANDERN: return f"Böen bis {sch['boeen']} km/h in Schierke"
        if sch and sch["glaette"]: return "Glätte in Schierke"
    return None

def brocken_check(w: dict) -> dict:
    """Brocken-Ampel je Tag (Gipfel, 9–16 Uhr): Wind und Warnungen zuerst, dann Fernsicht."""
    g = w.get("gipfel") or {}
    warn = w.get("warnungen") or []
    sturm = [x for x in warn if any(s in x.upper() for s in WARN_STURM)]
    glatt = [x for x in warn if any(s in x.upper() for s in WARN_GLATT)]
    if not g:
        return dict(ampel="grau", wind_note=5.0, sicht=5.0, ko=False, text="keine Gipfeldaten")
    gruende = []
    if sturm: gruende.append("DWD-Warnung " + ", ".join(sturm).lower())
    if glatt: gruende.append("DWD-Warnung " + ", ".join(glatt).lower())
    if g["boeen"] >= GRENZE_GIPFEL: gruende.append(f"Böen {g['boeen']} km/h")
    if g["wind"] >= GIPFEL_WIND_ROT: gruende.append(f"Mittelwind {g['wind']} km/h")
    if g.get("eis"): gruende.append("Eisregen")
    gef = windchill(g.get("tmin"), g.get("wind"))
    if gef is not None and gef <= -28: gruende.append(f"gefühlt {round(gef)} °C (Erfrierungsgefahr)")
    ko = bool(gruende)
    # 10 = ruhig (Mittel ≤ 20, Böen ≤ 35), 5 = Grenze grün (35/55), 0 = Grenze rot (50/75)
    fw = 10.0 * (GIPFEL_WIND_ROT - g["wind"]) / (GIPFEL_WIND_ROT - 20)
    fg = 10.0 * (GRENZE_GIPFEL - g["boeen"]) / (GRENZE_GIPFEL - 35)
    wind_note = max(0.0, min(10.0, fw, fg))
    sn = sicht_note(g)
    wind_gut = g["boeen"] < GIPFEL_BOEEN_GUT and g["wind"] < GIPFEL_WIND_GUT
    fern = g.get("fernsicht_h"); sonne = g.get("sonne_min")
    sicht_gut = (fern is not None and (fern >= 2 or (sonne or 0) >= 60)) or (fern is None and sn >= 6)
    kalt = gef is not None and gef <= -15
    ampel = "rot" if ko else ("gruen" if wind_gut and sicht_gut and not kalt else "gelb")
    if ko:
        text = "Sturm am Gipfel: " + ", ".join(gruende) + " – Gipfel meiden, Brockenbahn kann eingestellt werden"
    elif ampel == "gruen":
        text = "Gute Brocken-Bedingungen: wenig Wind und Fernsicht"
    else:
        teile = []
        if not wind_gut: teile.append(f"windig (Mittel {g['wind']}, Böen {g['boeen']} km/h)")
        if not sicht_gut: teile.append("Gipfel vermutlich in Wolken" if (g.get("nebel_h") or 0) >= 4 or fern == 0 else "kaum Fernsicht")
        if kalt: teile.append(f"bitterkalt (gefühlt {round(gef)} °C)")
        text = "Machbar, aber " + " und ".join(teile)
    return dict(ampel=ampel, ko=ko, wind_note=round(wind_note, 1), sicht=sn, text=text, wind=g["wind"], boeen=g["boeen"],
                fernsicht_h=fern, sonne_h=None if sonne is None else round(sonne / 60, 1), warnungen=warn, quelle=g.get("quelle"),
                gefuehlt=None if gef is None else round(gef))

def passung(block: str, w: dict) -> int:
    """1–5 Sterne: wie gut passt der Programmpunkt zum Wetter dieses Tages (Marc 16.12.2026 21:11)."""
    art = BLOECKE[block]["art"]
    tal, sch, gip = w.get("tal", {}), w.get("schierke", {}), w.get("gipfel", {})
    q = draussen_note(tal)
    if art == "wandern":
        v = 1 if (sch and (sch["boeen"] >= GRENZE_WANDERN or sch["glaette"])) or _warn(w, WARN_STURM + WARN_GLATT) else draussen_note(sch, True) / 2
    elif art == "gipfel":
        bc = brocken_check(w)
        v = 1 if bc["ko"] else 1 + 4 * (0.6 * bc["wind_note"] + 0.4 * bc["sicht"]) / 10
        if bc["ampel"] == "gruen": v = max(v, 4)
    elif art == "markt":
        v = 2.5 + q * 0.25
    elif art == "stadt":
        v = 3 + q * 0.2
    else:  # therme, innen: je schlechter das Wetter draußen, desto besser die Wahl
        v = 2 + (10 - q) * 0.3
    return int(max(1, min(5, round(v))))

def _warn(w: dict, worte) -> list:
    return [x for x in (w.get("warnungen") or []) if any(s in x.upper() for s in worte)]

def bewerte(block: str, tag: str, w: dict) -> tuple[float, list[str]]:
    b = BLOECKE[block]; s = 0.0; notes = []
    tal, sch, gip = w.get("tal", {}), w.get("schierke", {}), w.get("gipfel", {})
    q_tal = draussen_note(tal)
    if b["art"] == "gipfel":
        bc = brocken_check(w)
        s += 1.5 * bc["wind_note"] + bc["sicht"]   # Wind zählt mehr als Sicht: Sturm macht den Tag kaputt, Wolken nur die Aussicht
        if bc["ampel"] == "gruen":
            s += 4
        if bc["ko"]:
            s -= 30; notes.append(bc["text"] + " – kein Gipfelspaziergang")
        elif bc["sicht"] < 4:
            notes.append("Gipfel vermutlich in Wolken – Sicht schlecht, Brockenhaus im Fokus")
        if bc.get("gefuehlt") is not None and -28 < bc["gefuehlt"] <= -15:
            notes.append(f"Gipfel gefühlt bis {bc['gefuehlt']} °C – Mütze, Handschuhe, winddichte Jacke")
        if ist_werktag(tag):
            s += 2.0
        else:
            notes.append("Wochenende – Brockenbahn voraussichtlich voller, früh fahren")
        if gip and gip["regen_prob"] >= GRENZE_REGEN:
            notes.append(f"Regen-/Schneerisiko {gip['regen_prob']} % am Gipfel")
    elif b["art"] == "wandern":
        s += draussen_note(sch, True)
        if sch and (sch.get("schneedecke_cm") or 0) >= 5:
            notes.append(f"Schneedecke rund {sch['schneedecke_cm']} cm in Schierke – Winterstiefel, ggf. Spikes")
        ww = _warn(w, WARN_STURM + WARN_GLATT)
        if ww:
            s -= 8; notes.append("DWD-Warnung " + ", ".join(ww).lower() + " – Wanderung verschieben")
        if sch and (sch["boeen"] >= GRENZE_WANDERN or sch["glaette"]):
            s -= 6; notes.append(f"Wanderung: {'Glättegefahr' if sch['glaette'] else ''}{' und ' if sch['glaette'] and sch['boeen'] >= GRENZE_WANDERN else ''}{'Böen bis %d km/h' % sch['boeen'] if sch['boeen'] >= GRENZE_WANDERN else ''} – kürzen oder verschieben")
        if sch and sch["regen_prob"] >= GRENZE_REGEN:
            notes.append(f"Regenrisiko {sch['regen_prob']} %")
    elif b["art"] == "markt":
        s += 0.4 * q_tal
        if tal and tal["regen_prob"] >= GRENZE_REGEN:
            notes.append(f"Regenrisiko {tal['regen_prob']} % – Markt eher kurz")

    elif b["art"] == "stadt":
        s += 0.2 * q_tal
    elif b["art"] == "therme":
        s += 1.0 * (10 - q_tal)
        if ist_werktag(tag):
            s += 0.8   # nur Ausschlag bei ähnlichem Wetter – der schlechteste Tag hat Vorrang (Marc 21:10)
        else:
            notes.append("Wochenende – in der Therme voraussichtlich mehr Andrang, früh da sein")
    elif b["art"] == "innen":
        s += 0.6 * (10 - q_tal)
    if b["region"] in FAHRT:
        fo, ftxt = FAHRT[b["region"]]
        if (w.get(fo) or {}).get("glaette_fahrt"):
            s -= 1.0; notes.append(f"{ftxt}: Glätte möglich – vorsichtig fahren, lieber etwas später starten")
    return s, notes

def plane(wetter: dict, status: dict, fix: dict, start: str, letzter: dict | None = None, heute: str | None = None) -> dict:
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
    for perm in sorted(set(itertools.permutations(slots, len(pool))), key=lambda p: tuple(x or '~' for x in p)):  # feste Reihenfolge: bei Gleichstand immer dasselbe Ergebnis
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
            if letzter:  # Treue zum letzten Plan: je weiter weg, desto unsicherer die Prognose, desto teurer das Umplanen
                alt_t = next((x for x, y in letzter.items() if y == b), None)
                if alt_t and alt_t != t:
                    weit = (dt.date.fromisoformat(max(t, alt_t)) - dt.date.fromisoformat(heute or start)).days
                    s -= 0.4 + 0.3 * max(0, weit - 3)
        plan = dict(fix); plan.update({t: None for t in frei})
        plan.update({t: b for b, t in zip(pool, perm) if t})
        if not lz_erledigt and status.get("lichterzauber") != "skip":
            lzk = [t for t in LICHTERZAUBER_TAGE if t >= start and plan.get(t) and BLOECKE[plan[t]]["region"] == "schierke"]
            if not lzk:
                s -= 10
            else:
                s += 0.6 * max(abend_note((wetter.get(t, {}).get("schierke") or {}).get("abend")) for t in lzk)
        if s > best_s:
            best_s, best = s, plan
    return best

def lichterzauber_tag(plan: dict, start: str, status: dict, wetter: dict | None = None) -> str | None:
    if status.get("lichterzauber") in ("done", "skip"):
        return None
    kand = [t for t in LICHTERZAUBER_TAGE if t >= start and plan.get(t) and BLOECKE[plan[t]]["region"] == "schierke"]
    if not kand:
        return None
    an = lambda t: abend_note(((wetter or {}).get(t, {}).get("schierke") or {}).get("abend"))
    return max(kand, key=lambda t: (round(an(t)) + (0.5 if plan[t] == "schierke_wandern" else 0), -LICHTERZAUBER_TAGE.index(t)))

# ------------------------------------------------------------------ Ablauf
def tagname(t: str) -> str:
    d = dt.date.fromisoformat(t)
    return f"{WOCHENTAG[d.weekday()]} {d.day}.12."

def lauf(jetzt: dt.datetime, wetter: dict, status: dict, vorher: dict | None) -> dict:
    qs_ = {w.get("quelle") for d in wetter.values() for k, w in d.items() if isinstance(w, dict)}
    quelle = ("DWD-Stationsprognosen (Wernigerode, Schierke, Brocken-Gipfel) und amtliche DWD-Warnungen, ergänzt um Open-Meteo"
              if "DWD" in qs_ else "Open-Meteo (Wernigerode 240 m, Schierke 600 m, Brockengipfel 1141 m)") + " · alle Werte für die Tageszeit 9–16 Uhr"
    heute = jetzt.date().isoformat()
    start = heute if jetzt.hour < 12 else (jetzt.date() + dt.timedelta(days=1)).isoformat()
    alt = (vorher or {}).get("plan_roh") or {t: b for b, B in BLOECKE.items() for t in [B["orig"]]}
    morgen = (jetzt.date() + dt.timedelta(days=1)).isoformat()
    plan_start, heute_ko = start, None
    if start == heute and heute in TAGE[1:7]:   # Morgenlauf: heute bleibt, außer bei Rot (Marc 16.12. 23:14)
        b0 = alt.get(heute)
        grund0 = ko_block(b0, wetter.get(heute, {})) if b0 else None
        if b0 and status.get(BLOECKE[b0]["items"][0]) != "skip" and not grund0:
            plan_start = morgen
        elif b0 and grund0:
            heute_ko = (b0, grund0)
    fix = {t: alt.get(t) for t in TAGE[1:7] if t < plan_start}
    plan = plane(wetter, status, fix, plan_start, (vorher or {}).get("plan_roh"), heute)
    lz = lichterzauber_tag(plan, start, status, wetter)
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
                bc = brocken_check(w_t)
                warum = f"Beste Brocken-Ampel der Woche ({ {'gruen': 'grün', 'gelb': 'gelb', 'rot': 'rot'}.get(bc['ampel'], '–') }): Gipfel Mittelwind {bc.get('wind', '–')}, Böen {bc.get('boeen', '–')} km/h" + \
                        (f", Fernsicht {bc['fernsicht_h']} h, Sonne {str(bc['sonne_h']).replace('.', ',')} h" if bc.get("fernsicht_h") is not None else f", Sicht-Note {sn}/10")
            elif B["art"] == "wandern":
                q = draussen_note(w_t.get("schierke", {}), True)
                warum = f"Draußen-Note Schierke {q}/10, Böen {w_t.get('schierke', {}).get('boeen', '–')} km/h"
            else:
                warum = f"Draußen-Note {q}/10 – passt"
            if B["art"] in ("therme", "gipfel") and ist_werktag(t):
                warum += " · Werktag, voraussichtlich weniger Andrang"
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
            a = (wetter.get(t, {}).get("schierke") or {}).get("abend")
            if a:
                eintrag["lz_abend"] = dict(a, note=abend_note(a))
        if heute_ko and t == heute:
            eintrag["grund"] = f"Heute umgestellt: {BLOECKE[heute_ko[0]]['titel']} fällt heute aus ({heute_ko[1]}) und wird verlegt"
            eintrag["verschoben"] = True
        if wetter.get(t) and t not in (TAGE[0], TAGE[-1]):
            eintrag["brocken"] = brocken_check(wetter[t])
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
    hinweis = None
    bt = [t for t in tage if t.get("block") == "brocken" and not t.get("vergangen")]
    if bt and bt[0].get("brocken", {}).get("ampel") == "rot":
        hinweis = (f"Derzeit kein Tag ohne Sturm am Brocken in Sicht – eingeplant ist der am wenigsten stürmische Tag ({bt[0]['name']}). "
                   "Die Automatik schiebt um, sobald sich ein besserer Tag zeigt. Am Morgen HSB-Verkehrsmeldungen prüfen.")
    return dict(stand=jetzt.isoformat(timespec="minutes"), planung_ab=start, tage=tage, brocken_hinweis=hinweis,
                plan_roh={t: plan.get(t) for t in TAGE[1:7]}, nicht_eingeplant=offen, status=status,
                regeln=dict(gipfel_boeen_rot=GRENZE_GIPFEL, gipfel_wind_rot=GIPFEL_WIND_ROT, gipfel_boeen_gut=GIPFEL_BOEEN_GUT,
                            gipfel_wind_gut=GIPFEL_WIND_GUT, wandern_boeen=GRENZE_WANDERN, regen=GRENZE_REGEN),
                etiketten=[dict(titel=B["titel"], etikett=B["etikett"], symbol=B["symbol"], regel=B["regel"]) for B in BLOECKE.values()],
                quelle=quelle)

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
    erg = lauf(jetzt, tageswetter(roh, dwd_laden(), warnungen_laden()), haken_lesen(a.haken), vorher)
    tmp = a.ausgabe + ".tmp"
    json.dump(erg, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, a.ausgabe)
    print(json.dumps({t["name"]: [t["titel"], t.get("verschoben"), t.get("lichterzauber")] for t in erg["tage"]},
                     ensure_ascii=False))
    return 0

if __name__ == "__main__":
    sys.exit(main())
