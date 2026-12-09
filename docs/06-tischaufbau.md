# Tisch-Aufbau

Die DME läuft im **originalen M42-Motorkabelbaum** an einem Labornetzteil. Sensoren und Stellglieder bleiben offen.

## Anschluss

| Was | Wo |
|---|---|
| +12 V (Dauerplus) | Batterie-Öse des Kabelbaums |
| Masse | Masseleitung (braun) des Kabelbaums |
| Zündung (Kl. 15) | +12 V an **X20 Pin 7** (runder 20-poliger Motorstecker). Danach zieht das Hauptrelais an |
| Relais | Hauptrelais gesteckt lassen; Kraftstoffpumpen- und übrige Relais herausziehen |
| Diagnose | KKL-Kabel mit Adapter auf die runde 20-polige Diagnosedose; das Kabel wird aus der Dose versorgt |

- **Strom:** etwa 0,77 A bei 12 V. Die Strombegrenzung muss deutlich darüber liegen. Sonst bricht die Spannung ein, das Hauptrelais fällt ab, zieht wieder an und klackert schnell.
- **Diagnosedose (rund, 20-polig):** 14 = +12 V, 19 = Masse, 20 = TxD (K-Leitung), 15 = RxD (L-Leitung), **18 = Programmierspannung → nie beschalten**.

## Ohne Kabelbaum (direkt am 88-poligen Stecker)

Nach der Steckerbelegung aus dem e30zone-Wiki (dort aus dem E36-Handbuch übernommen): Hauptrelais-Ansteuerung 27, Masse 28/34/55, Einspritzventil-Masse 6, Einspritzventile 3 (2+4) und 4 (1+3), Kurbelwellengeber 67/68, Zylinder-Erkennung 16/44. **Vor dem Anlegen von Spannung durchmessen.** Massepins haben Durchgang zum EPROM-Sockel Pin 14.

## KKL-Kabel

- FTDI FT232R, K- und L-Leitung getrennt (kein Durchgang OBD 7 ↔ 15).
- Wecken über die K-Leitung genügt (Standard in `m17diag.py`).
- Am getesteten Kabel ist L nur high, wenn RTS **und** DTR gesetzt sind (`tools/kkl_ltest.py`).

## Erste Schritte

```bash
python3 tools/m17diag.py --port /dev/cu.usbserial-XXXX id        # Kennung
python3 tools/m17diag.py --port /dev/cu.usbserial-XXXX faults    # Fehlerspeicher
python3 tools/m17diag.py --port /dev/cu.usbserial-XXXX ram 0xba 2 # Codierbyte
python3 tools/m17diag.py --port /dev/cu.usbserial-XXXX adc       # alle ADC-Kanäle
```

Zwischen zwei Sitzungen ein paar Sekunden warten. Der Fehlerspeicher liegt im RAM und ist weg, sobald der Dauerplus fehlt.
