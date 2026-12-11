# Hardware & Speicheraufteilung

## Steuergerät

| Position | Baustein | Bemerkung |
|---|---|---|
| S700 (PLCC) | Siemens **B57828** / BD26401 | 8051-Familie (SAB-80C515-Typ: ADC an SFR 0xD8/0xD9, Compare/Capture-Timer), 8 KB Bosch-Masken-ROM. Gleiche Nummer in der M1.3 (M40) |
| S701 | **EPROM 27C256** (32 KB, DIP-28, gesockelt) | Programm, Kennfelder, Codierung. Liegt unter einem Kunststoffträger |
| S702 (PLCC) | Philips/Bosch **30074** „CC151“ | Peripherie-/Endstufen-Baustein, schreibend bei XDATA 0xA0xx |
| S550 | Bosch 30106 | auch in der M1.3 |
| S500 | Siemens 30090 (SO-28) | nahe Stecker/Endstufen, Funktion offen |
| S900 | Bosch 30039 (SO-8) | auch in der M1.3 |

- Gehäuse = Kühlkörper; Endstufen sind angeschraubt.
- Stromaufnahme am Tisch: etwa 0,77 A bei 12 V, Hauptrelais angezogen.

## Adressraum der CPU

| Bereich | Inhalt |
|---|---|
| CODE 0x0000–0x1FFF | interner Masken-ROM (Interrupt-Vektoren, Kennfeld-Interpolation 0x0400, Programmier-Routine 0x0100, Rechenhilfen). Bei M1.3 und M1.7 Byte für Byte gleich |
| CODE 0x2000–0x7FFF | EPROM 0x2000–0x7FFF (Programm, Kennfelder ab etwa 0x4000) |
| CODE 0x8000–0x9FFF | EPROM 0x0000–0x1FFF (Diagnose-Code, Kennung, Codierbereich). **Achtung:** Adresse im Code = EPROM-Adresse + 0x8000 |
| XDATA 0x0000–0x03FF | externer RAM (Fehlerspeicher ab 0x0300, Abgleich, Zustände) |
| XDATA 0xA0xx | Peripherie (nur schreiben, nie lesen) |
| „0xBExx“ | kein Speicher: Der Code lädt DPTR = 0xBE00 + Kanal, die ADC-Routine nimmt nur DPL als Kanalnummer |

Interrupt-Vektoren im internen ROM springen auf feste Stellen im EPROM (0x2000, 0x2010, … 0x20E0). Benutzt wird unter anderem der externe Interrupt 3 (Vektor 0x0053 → 0x20A0) für den Kurbelwellengeber (Geberrad **60-2**, beide Flanken, Capture über Timer 2; siehe [virtuelle DME](07-virtuelle-dme.md)). Die Aufgaben des Programms laufen über eine Sprungtabelle ab 0x2100 (`LCALL Setup; LJMP Aufgabe`). Für eigene Erweiterungen ist das die natürliche Einhängestelle.

## Freier Platz im EPROM (SW 1267356346)

Zusammenhängende 0xFF-Bereiche: 0x5A06–0x5BFF (506 Byte), 0x4112–0x4240 (303 Byte), 0x1E8F–0x1EE4 (86 Byte), dazu weitere kleine Lücken. Das Ende ab 0x7C3E ist im Original belegt.

## ADC-Kanäle

| Kanal | Eingang | Ablage | Stand |
|---|---|---|---|
| 0 | Luftmengenmesser (Stauklappe), im Interrupt abgetastet; Ruhe ≈ 13, ganz offen ≈ 249 | RAM 0x43/0x44/0x45 | live |
| 1 | Batteriespannung: 12,0 V → 170, 13,0 V → 185 | RAM 0x36 | live |
| 2 | Ansauglufttemperatur (NTC) | RAM 0x37 (linearisiert) | Code |
| 3 | Kühlmitteltemperatur (NTC) | RAM 0x38 (linearisiert) | Code |
| 4 | Drosselklappen-Potentiometer; geschlossen ≈ 35, ganz offen ≈ 206 | RAM 0x39 | live |
| 5 | mit Werks-Abgleich XRAM 0x26, Vergleich mit Schwelle → Bit 0x4C | RAM 0x3A | Lambdasonde oder CO-Poti, je nach Codierung |
| 6, 7 | am Tisch 0 bzw. 1 | – | vermutlich frei |
