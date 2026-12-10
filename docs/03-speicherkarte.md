# Speicherkarte für Live-Daten (SW 1267356346)

**Methode:** Jeder Kennfeld-Kopf beginnt mit der RAM-Adresse seiner Eingangsgröße. Listet man alle 137 Köpfe auf (`tools/m17maps.py`), erhält man die Eingangsgrößen. Dazu kommen die Sensor-Routinen (ADC 0x9E3F, Sensorprüfung 0x914D, Luftmengenmesser-Interrupt 0x2CE3).

**Abgleich mit dem Forum:** Eine Logger-Liste aus dem R3V-Forum gehört zu einer anderen Software-Version. Sie passt zu dieser Karte, wenn man ab 0x3A alles um eins verschiebt. Diese Software belegt 0x3A zusätzlich mit ADC-Kanal 5.

Stand: **live** = am Tisch gemessen, **Code** = aus dem Programm eindeutig, **Emulator** = in der [virtuellen DME](07-virtuelle-dme.md) gemessen, **vermutet** = Indiz.

| Adresse | Größe | Umrechnung | Stand |
|---|---|---|---|
| RAM 0x3B | Drehzahl | × 40 U/min | Code (74 Kennfelder) |
| RAM 0x3C | Drehzahl, zweite Skalierung aus derselben Periodendauer | ? | vermutet |
| RAM 0x3D/0x3E | Periodendauer (Mantisse/Exponent) | – | Code |
| RAM 0x40 | Last (Spaltenachse der Kennfelder) | Rohwert | Code |
| RAM 0x41/0x42 | Last 16 Bit: Luftmenge × Periodendauer, begrenzt | Rohwert | Code |
| RAM 0x36 | Batteriespannung (ADC 1) | ≈ Wert / 15 + 0,67 V | live |
| RAM 0x37 | Ansauglufttemperatur (ADC 2) | (Wert − 50) / 1,58 °C, Kennlinie 0x4837 | live + Emulator |
| RAM 0x38 | Kühlmitteltemperatur (ADC 3) | wie 0x37 | live + Emulator (33 Kennfelder) |
| RAM 0x30/0x31 | vorherige Werte von 0x38/0x37 | – | Code |
| RAM 0x39 | ADC 4 roh | – | Code |
| RAM 0x3A | ADC 5 | – | vermutet: Lambdasonde |
| RAM 0x43/0x44/0x45 | Luftmengenmesser (ADC 0), letzte drei Abtastungen | Kennlinie 0x4700 | Code |
| RAM 0x46 | Anstieg des LMM-Signals seit der letzten Abtastung | – | Code |
| RAM 0x63 | Anreicherung beim Gasgeben (aus 0x46 × RAM 0x5D) | Rohwert | Code |
| RAM 0x6D | Faktor für die Einspritzzeit (Aufgabe 0x6327) | Rohwert | Code |
| RAM 0x50 | **Zündzeitpunkt**, endgültig (Kopien in 0x51, 0x56) | 0,75° je Stufe, größer = später | Emulator |
| RAM 0x55 | **Schließwinkel** | 0,75° je Stufe | Emulator |
| RAM 0x5B/0x5C | **Einspritzzeit** (Wert zum Abziehen vom Compare-Register) | ti = (65536 − Wert) × 2 µs | Emulator |
| RAM 0x48 | Zahnzähler bis zum nächsten Segment (30 Zähne je Segment) | – | Emulator |
| RAM 0x5F | wechselt mit XRAM 0x0064, Bedeutung offen | – | Emulator |
| RAM 0xBA / 0xBB | Codierbyte / Freigabe-Bits (aus dem Codierbereich) | Bits | live (0x80 / 0x1E) |
| RAM 0xA5 | Umschaltgröße zwischen Kennfeld-Varianten | – | Code |
| Bit 0x44 (RAM 0x28.4) | ADC 4 ≥ 0xB0 | – | vermutet: Leerlaufkontakt |
| Bit 0x4C (RAM 0x29.4) | ADC 5 über/unter Schwelle (mit Hysterese) | – | vermutet: Lambda fett/mager |
| XRAM 0x0064 | im Emulator fast konstant (142–144), **nicht** der Zündwinkel | – | Emulator |
| XRAM 0x0111 | Zünd-Korrektur, neutral 30 | – | live |
| XRAM 0x0112 | Einspritz-Faktor, neutral 128 | – | live |
| XRAM 0x0026 | Werks-Abgleich für ADC 5 (Standard 0x80) | – | live |
| XRAM 0x00C2 | Bit 7 = Prüfsummen-Lauf nach dem Einschalten erledigt | – | live |
| XRAM 0x00C8 | Fehlerbits Codierbereich (→ Fehlercode 200) | – | Code |
| XRAM 0x00EC / 0x0300 | Anzahl Fehler / Fehlerspeicher | – | live |

**Im Stand:** Bei stehendem Motor waren RAM 0x36–0x3A am Tisch 0. Die Sensor-Aufgabe läuft erst nach dem ersten Kurbelwellensignal (Leerlaufschleife 0x9082 wartet darauf; in der virtuellen DME bestätigt). ADC-Direktwerte (Diagnose-Befehl 08) gehen immer.

## Temperatur-Kennlinie (0x4837)

Eingang ist der invertierte ADC-Wert (255 − ADC), 12 Stützstellen:

| ADC roh | 248 | 245 | 239 | 225 | 199 | 157 | 111 | 79 | 52 | 34 | 28 | 20 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Ergebnis | 0 | 11 | 24 | 45 | 70 | 101 | 133 | 157 | 189 | 218 | 234 | 235 |

**Umrechnung: °C = (Wert − 50) / 1,58**, mit Festwiderständen geprüft (gilt für RAM 0x37 und 0x38).

Prüfung: Festwiderstand statt Kühlmittelfühler (DME-Pin 78 gegen Sensor-Masse), ADC-Kanal 3 per Diagnose-Befehl 08 an der echten DME gelesen. Die Umrechnung in RAM 0x38 erfolgt nur bei drehendem Motor, deshalb wurde der ADC-Wert in der [virtuellen DME](07-virtuelle-dme.md) bei 800 U/min eingespeist.

| Widerstand | ADC 3 (DME) | RAM 0x38 (Emulator) | (Wert − 50) / 1,58 | Bosch-NTC (Datenblatt) |
|---|---|---|---|---|
| offen | 254 | – | – | – |
| 9,91 kΩ | 233 | 33 | −10,8 °C | ≈ −11 °C |
| 1,507 kΩ | 154 | 103 | 33,5 °C | ≈ 33 °C |
| 325 Ω | 64 | 175 | 79,1 °C | ≈ 80 °C |

Abweichung höchstens etwa 1 °C. Aus den drei Punkten folgt ein Pull-up in der DME von etwa **980 Ω nach 5 V**: ADC ≈ 256 × R / (R + 980 Ω).

## Sensorprüfung und Fehlercodes

Routine 0x914D prüft der Reihe nach Batterie, Ansaugluft, Kühlmittel und (nur wenn die Codierung es freigibt) ADC 5. Die Grenzen stehen im Parameterblock 0x44F5 + 0x5B… (oben) und + 0x60… (unten).

| Eingang | Fehlercode | Ersatzwert |
|---|---|---|
| Batterie | 54 | – |
| Ansaugluft | 77 | fester Wert (0x44F5 + 0x6C) |
| Kühlmittel | 78 | Ansauglufttemperatur oder fester Wert (0x44F5 + 0x6B) |
| ADC 5 | 76 | fester Wert (0x44F5 + 0x73) |
| Codierbereich / Prüfsumme | 200 | – |

Weitere Codes in der Tabelle 0x44F5 + 0x3C … 0x5A: 41, 64, 12, 16, 83, 82, 73, 85, 63, 70, 201, 29, 18, 1, 37, 36, 8, 48, 11, 2, 3, 32, 100 (Bedeutung offen).
