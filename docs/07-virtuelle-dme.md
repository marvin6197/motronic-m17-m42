# Virtuelle DME (Emulator)

Ohne Motor und ohne EPROM-Emulator lässt sich das Programm der DME am Rechner ausführen. `tools/emu/` enthält einen 8051-Kern mit den 80C515-Erweiterungen, die die Motronic benutzt, und eine simulierte Umgebung. Gebraucht werden zwei eigene Abbilder:

- **interner ROM** (8 KB), lesbar über den Diagnose-Befehl 03 (`m17diag.py dump`)
- **EPROM** (32 KB), mit einem Programmiergerät ausgelesen

```bash
python3 tools/emu/m17sim.py --intern intern.bin --eprom eprom.bin --rpm 2400 --afm 180
```

Die Simulation läuft in CPython etwa so schnell wie die echte DME (12 MHz). Es wird nichts an ein Steuergerät gesendet.

## Was nachgebildet ist

| Teil | Umsetzung |
|---|---|
| CPU | kompletter 8051-Befehlssatz, Zyklenzählung (1 µs je Maschinenzyklus) |
| Interrupts | 12 Quellen des 80C515, 4 Prioritätsebenen über IP0/IP1 |
| Timer 0/1 | Modus 1 (16 Bit) |
| Timer 2 | Takt fosc/24, Capture (CRC) an P1.0/INT3 mit wählbarer Flanke (I3FR), Capture beim Schreiben, Compare CRC/CC1–CC3 mit Interrupt, Compare-Modus 1 für die Pins P1.1–P1.3 |
| ADC | feste Werte je Kanal, Wandlung sofort fertig |
| XRAM | 0x0000–0x03FF; Peripherie-Baustein 0xA0xx: Schreibzugriffe werden protokolliert, Lesen liefert 0 |
| Kurbelwelle | Rechtecksignal 60-2, fallende Flanke = Zahnbeginn, Anlasser 200 U/min, dann Wunschdrehzahl |

Nicht nachgebildet: Diagnose-Leitung, Nockenwellensignal, realistisches Verhalten von Luftmengenmesser, Leerlaufsteller und Lambdasonde. Deshalb trägt die simulierte DME einige Fehler ein.

## Ergebnisse (SW 1267356346)

**Geberrad 60-2.** Mit einem 60-2-Signal synchronisiert die DME nach der Lücke und rechnet die Drehzahl exakt (RAM 0x3B × 40). Eine Umdrehung besteht aus zwei Segmenten à 30 Zähnen (Zähler RAM 0x48). Die Interrupt-Routine schaltet zwischen fallender und steigender Flanke um (T2CON.I3FR) und nutzt das Compare-Register CRC für Zwischenzeitpunkte. Mit 36-1 stimmt die Drehzahl nicht (Faktor 0,6). Ohne Lücke gibt es keine Synchronisation.

**Ausgänge an Port 1**

| Pin | Funktion | Verhalten |
|---|---|---|
| P1.5 | Zündung | low = Schließzeit (≈ 3,6–4 ms), steigende Flanke = Funke, 2 × je Umdrehung. Feinzeit über Timer 0 (Interrupt 0x2010 schaltet P1.5 um) |
| P1.2, P1.3 | Einspritzung | zwei Endstufen, gleichzeitig, 1 × je Umdrehung; über CC2/CC3 im Compare-Modus 1 |
| P1.1 | vermutlich Drehzahlsignal | 2 Impulse je Umdrehung, Tastverhältnis 40–50 % |

**Rechengrößen**

| RAM | Bedeutung | Beleg |
|---|---|---|
| 0x5B/0x5C | Einspritzzeit: ti = (65536 − Wert) × 2 µs | gleich der gemessenen Impulslänge, z. B. 0xF32E → 6,57 ms |
| 0x50 | endgültiger Zündzeitpunkt, 0,75° je Stufe, größer = später (Kopien 0x51, 0x56) | Korrelation 1,00 mit der Funkenlage über 8 Betriebspunkte |
| 0x55 | Schließwinkel in 0,75°-Stufen | Verhältnis Schließwinkel/Wert = 0,75 bei 800–4000 U/min |

**Zünd-Kennfeld.** Funkenlage + 0,75 × interpolierter Wert aus Kennfeld-Paar 10 liegt an allen Betriebspunkten bei 134–137°. Paar 10 ist also aktiv, und die Skala 0,75° je Stufe stimmt. Größere Abweichungen nur bei sehr kleiner Last und geschlossenem Leerlaufkontakt (Korrekturen). Mit dem verbreiteten Versatz −22,5° läge der obere Totpunkt ≈ 113,5° nach dem ersten Zahn nach der Lücke (Zahn 19/20). Das ist **nicht gemessen**.

**Tuning-EPROM.** Ein untersuchter Tuning-Chip ergibt in der Simulation 2–4° frühere Zündung und bei Volllast bis zu 7 % längere Einspritzzeit. Er ändert neben den Haupt-Kennfeldern weitere Tabellen und zwei Programmstellen.

## Drehzahlbegrenzer

Die Einspritzung wird abgeschaltet, sobald die Periodendauer (RAM 0x3D Mantisse, 0x3E Exponent) einen Grenzwert unterschreitet. Die Zündung läuft weiter.

| Parameter | Original | Bedeutung |
|---|---|---|
| EPROM 0x4313 (Block 0x42E2 + 0x31) | 0x90 | Mantisse der Grenz-Periodendauer |
| EPROM 0x4314 (Block 0x42E2 + 0x32) | 0x03 | Exponent |
| EPROM 0x42D5 (Block 0x42A4 + 0x31) | 0x90 | dieselbe Grenze im zweiten Parameterblock (andere Codierung) |

- Entscheidung in Aufgabe 0x2D6E bei 0x2ECE–0x2EF7. Bei Treffer wird der Einspritzzähler RAM 0x71 auf 0 gesetzt.
- Gemessen (Original): Abschaltung ab RAM 0x3B = 162 (≈ 6480 U/min), wieder Einspritzung ab 161 (≈ 6440 U/min). Es gibt also praktisch keine Hysterese.
- Bei Exponent 3 gilt näherungsweise: Grenzdrehzahl ≈ 6480 × 144 / Mantisse. Mantisse 0x80 ergibt ≈ 7290 U/min. Das untersuchte Tuning-EPROM hat genau diesen Wert (beide Blöcke); in der Simulation schaltet es bei ≈ 7300 U/min ab.

⚠️ Höhere Drehzahlen belasten Ventiltrieb und Kurbeltrieb. Für den M42 ist eine Anhebung nur mit Wissen um den Zustand des Motors sinnvoll.

## Diagnose über 2000 U/min

`diagemu.py` verbindet das Diagnose-Werkzeug (`m17diag.M17`) mit der virtuellen DME; die Zeit ist dabei die Emulatorzeit. Beim Wecken liest die DME den Pegel der K-Leitung über den Peripherie-Baustein: **Register 0xA040 Bit 3 = K-Leitung (1 = high)**, im 10-ms-Raster nach RAM 0x20 übernommen. Danach läuft die Verbindung über die serielle Schnittstelle der CPU (9600 Baud).

Ergebnisse zum Patch der Drehzahlgrenze (0x4517): siehe [Diagnose-Protokoll](02-diagnose.md#drehzahlgrenze).

## Messen

`m17sim.py` startet die DME, lässt den Anlasser drehen, stellt die Drehzahl ein und misst nach dem Einschwingen über 4 Umdrehungen. Ausgegeben werden Drehzahl, Last, Einspritzzeit, Zündzeitpunkt, Schließwinkel sowie Beginn und Dauer der Impulse an P1.1/P1.2/P1.3/P1.5 als Kurbelwinkel ab dem ersten Zahn nach der Lücke.

Mit `m17emu.DME` lassen sich eigene Versuche skripten: ADC-Werte setzen (`d.adc[n]`), Drehzahl ändern (`d.set_rpm`), RAM lesen (`d.c.iram`, `d.xram`) und Pin-Wechsel auswerten (`d.out_log`).
