# Harz im Advent 2026 – privater Reiseführer

Live: https://bergmannbmb.github.io/harz-advent-2026/

## Seite ändern (im Browser, ohne Software)
1. Auf github.com mit dem Konto **BergmannBMB** anmelden.
2. Datei `index.html` öffnen → Stift-Symbol („Edit this file“).
3. Mit Strg+F die Textstelle suchen, Text ändern (nur zwischen den `>` `<` Zeichen, nicht die Tags).
4. Unten „Commit changes…“ → „Commit changes“.
5. Nach ca. 1–2 Minuten ist die Änderung live (Seite neu laden).

## Bilder austauschen
Ordner `img/` → „Add file“ → „Upload files“. Gleicher Dateiname = Bild wird ersetzt.
Neues Bild mit neuem Namen: in `index.html` den Pfad `img/...jpg` anpassen.

## Typische Stellen in index.html
- Tagesabschnitte: `<section id="d17">` … `<section id="d24">`
- Uhrzeiten: `<time>09:30</time>` im Block „Tagesablauf“
- Google-Maps-Buttons: Links mit `google.com/maps/...`, Ziel steht hinter `destination=` bzw. `query=`
- Reserve: `<section id="reserve">`, Einkaufen: `<section id="einkaufen">`, Budget: `<section id="budget">`

Änderungen rückgängig: Datei öffnen → „History“ → älteren Stand öffnen → Inhalt übernehmen.
