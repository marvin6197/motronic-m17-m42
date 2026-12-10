# Bosch Motronic 1.7 (BMW E30 318is, M42) – Reverse Engineering

*English summary: Research notes and read-only tools for the Bosch Motronic 1.7 engine control unit (0 261 200 175, BMW 1 734 060, software 1267356346) of the BMW E30 318is with the M42 engine. Covers the KW-71 diagnostic protocol (all commands), a RAM map for live data, map/curve structure and selection, the one-time-programmable coding area, the checksum rule, the air-flow-meter characteristic and an 8051/80C515 emulator that runs the original program (60-2 crank wheel, ignition/injection outputs). Docs are in German.*

Dieses Repository sammelt, was beim Untersuchen einer Motronic 1.7 herausgekommen ist: durch Code-Analyse des EPROMs (Ghidra) und durch Tests am Tisch über die Werks-Diagnose. Alle Werkzeuge hier **lesen nur**.

| | |
|---|---|
| Steuergerät | Bosch 0 261 200 175 / BMW 1 734 060, Stecker 88-polig |
| Software | 1267356346 (Original); verglichen mit einem Tuning-Chip (meldet sich als 1267355773) |
| Prozessor | Siemens SAB-80C515-Familie mit Bosch-Masken-ROM (B57828), 8 KB intern, 32-KB-EPROM 27C256 gesockelt |
| Schwester | M1.3 der M40-DME (0 261 200 174): gleicher interner ROM, gleiche Diagnose |

## Ergebnisse auf einen Blick

- **Diagnose (KW-71):** alle 12 Befehle entschlüsselt. Wecken mit 0x10 bei 5 Baud, danach 9600 Baud. → [docs/02-diagnose.md](docs/02-diagnose.md)
- **Diagnose nur bis 2000 U/min:** Darüber setzt die DME die Diagnose aus, festgelegt durch ein einzelnes Parameter-Byte. → [docs/02-diagnose.md](docs/02-diagnose.md#drehzahlgrenze)
- **Speicherkarte für Live-Daten:** Drehzahl, Last, Temperaturen (Umrechnung mit Festwiderständen geprüft), Batterie, Fehlercode-Tabelle, Luftmengenmesser und weitere Zellen. → [docs/03-speicherkarte.md](docs/03-speicherkarte.md)
- **Kennfelder:** Aufbau der Köpfe, Interpolation, Zeigertabellen, Auswahl der Variante über ein Codierbyte, Einspritzung und Zündung. → [docs/04-kennfelder.md](docs/04-kennfelder.md)
- **Luftmengenmesser-Kennlinie:** 48 Byte, abschnittsweise exponentiell. → [docs/04-kennfelder.md](docs/04-kennfelder.md#luftmengenmesser)
- **Codierbereich und Prüfsumme:** Werte dreifach gespeichert, Codier-Datensätze einmal beschreibbar, Prüfsummen-Regel. → [docs/05-codierung-pruefsumme.md](docs/05-codierung-pruefsumme.md)
- **Virtuelle DME:** Emulator führt das Original-Programm aus; Geberrad 60-2, Zünd- und Einspritzausgänge, RAM-Zellen für Zündzeitpunkt und Einspritzzeit bestätigt, Drehzahlbegrenzer (0x4313) gefunden, Diagnose-Patch über 2000 U/min getestet. → [docs/07-virtuelle-dme.md](docs/07-virtuelle-dme.md)
- **Tisch-Aufbau:** DME am Labornetzteil im Original-Kabelbaum, KKL-Kabel. → [docs/06-tischaufbau.md](docs/06-tischaufbau.md)
- **Hardware:** Bausteine und Speicheraufteilung. → [docs/01-hardware.md](docs/01-hardware.md)

**Technische Übersicht (GitHub Pages):** https://marvin6197.github.io/motronic-m17-m42/ (Kennfeld-Ansicht mit Beispieldaten)

Jede Angabe ist gekennzeichnet: **live** (am Tisch gemessen), **Code** (aus dem Programm eindeutig), **Emulator** (in der virtuellen DME gemessen) oder **vermutet**.

## Werkzeuge (`tools/`)

Python 3, nur `pyserial` nötig (`pip install -r requirements.txt`). Getestet mit einem FTDI-KKL-Kabel („VAG KKL 409.1“) und Adapter auf die runde 20-polige BMW-Diagnosedose.

| Skript | Zweck |
|---|---|
| `m17diag.py` | Kennung, Fehlerspeicher, RAM/XRAM/ROM lesen, ADC, Speicherbereich sichern. `--sim` für eine simulierte DME |
| `m17live.py` | Live-Logger: liest die Speicherkarte zyklisch, schreibt CSV, verbindet neu nach Abbruch (über 2000 U/min) |
| `m17snapshot.py` | Momentaufnahme: interner RAM, XRAM 0x0000–0x03FF, ADC 0–7 als JSON |
| `m17checksum.py` | Prüfsumme eines 32-KB-Abbilds prüfen, auf Wunsch korrigierte **Kopie** schreiben |
| `m17maps.py` | Kennfeld-Köpfe eines eigenen EPROM-Abbilds mit ihren Eingangsgrößen auflisten |
| `emu/diagemu.py` | Diagnose-Werkzeug gegen die virtuelle DME (Wecken, Kennung, RAM lesen) |
| `emu/m17sim.py` | Virtuelle DME: misst Zündung und Einspritzung an einem Betriebspunkt (braucht eigenen internen ROM + EPROM) |
| `kkl_ltest.py` | KKL-Kabel ohne DME testen: Wie wird die L-Leitung geschaltet? |

```bash
python3 tools/m17diag.py --sim id                       # ohne Hardware ausprobieren
python3 tools/m17diag.py --port /dev/cu.usbserial-XXXX id
python3 tools/m17live.py --port /dev/cu.usbserial-XXXX --set voll
```

Schreibende Diagnose-Befehle (RAM schreiben, Stellgliedtest, Fehler löschen, EPROM programmieren) sind in den Skripten **absichtlich nicht** eingebaut.

## Was hier bewusst fehlt

- **Keine EPROM- oder ROM-Abbilder** und keine vollständigen Disassembler-Listings. Die Software gehört Bosch/BMW bzw. dem Tuner. Die Werkzeuge arbeiten mit deinem eigenen Dump.
- **Keine kompletten Kennfeld-Werte.** Beschrieben sind Aufbau, Adressen und Umrechnungen.

## Sicherheit & Haftung

Alles auf eigene Gefahr. Wer an der Motorsoftware ändert, kann Motor, Katalysator und Fahrzeug beschädigen. Außerdem riskiert man die Betriebserlaubnis bzw. das H-Kennzeichen, wenn die Änderung nicht abgenommen ist. Die Diagnose-Pins für Programmierspannung (BMW-Diagnosedose Pin 18) niemals beschalten. Ein Laptop im Auto wird nur vom Beifahrer bedient.

## Quellen & Dank

- [R3VLimited – „Documentary – Motronic 1.7 DIY Reverse Engineering“](https://www.r3vlimited.com/board/forum/e30-technical-forums/engine-drivetrain/alternative-tuning-w-a-r-megasquirt-etc/375887-documentary-motronic-1-7-diy-reverse-engineering): Prüfsummen-Konstante, Logger-Variablen einer anderen Software-Version
- [TunerPro-Forum: Bosch Motronic 8-bit axis values](https://www.tunerpro.net/forum3/viewtopic.php?p=19977): Achs-Umrechnung
- [e30zone Wiki – ECU Pinouts](https://www.e30zone.net/e30wiki/index.php/ECU_Pinouts): Steckerbelegung (aus dem E36-Handbuch)
- [colinbourassa.github.io](https://colinbourassa.github.io/): Beschreibung des Bosch-KW-71-Protokolls

## Lizenz

Code (`tools/`): MIT, siehe [LICENSE](LICENSE). Dokumentation (`docs/`, diese README): [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.de).
Bosch, BMW und Motronic sind Marken ihrer Inhaber. Sie werden hier nur beschreibend genannt; es besteht keine Verbindung zu diesen Firmen.
