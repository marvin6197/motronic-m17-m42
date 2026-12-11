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
| RAM 0x39 | ADC 4 roh: Drosselklappen-Poti | geschlossen ≈ 35, ganz offen ≈ 206 | live |
| RAM 0x3A | ADC 5 | – | je nach Codierung Lambdasonde oder CO-Poti (s. Fehlercodes) |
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
| Bit 0x45 (RAM 0x28.5) | Drosselklappe in Leerlaufstellung | – | Emulator |
| Bit 0x44 (RAM 0x28.4) | Drosselklappe in Volllaststellung | – | Emulator |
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

## Drosselklappe und Luftmengenmesser am Tisch

Teile am Kabelbaum angeschlossen, ADC-Werte per Diagnose-Befehl 08 gelesen (nur lesend):

| Teil | Ruhe / geschlossen | ¼ | ½ | ganz offen |
|---|---|---|---|---|
| Drosselklappen-Poti (ADC 4) | 35 | 116 | 160 | 206 |
| Luftmengenmesser (ADC 0) | 13 | – | – | 249 |

Die Drosselklappe des M42 hat zwei Stufen: Erst öffnet die kleine Klappe, danach die große. Der Übergang liegt bei **ADC 4 ≈ 75** (zweimal gehalten: 75–77), also bei etwa einem Viertel des Poti-Wegs. Beide Verläufe sind beim langsamen Bewegen gleichmäßig. Der Höchstwert des Luftmengenmessers entspricht dem oberen Grenzwert der Sensorprüfung (Parameter 0x4555 = 249). Der Ansaugluftfühler im Luftmengenmesser zeigte bei Raumtemperatur ADC 2 = 188 (≈ 17 °C).

**Auswertung der Drosselklappe:** Mit gültigem ADC-4-Wert läuft die Poti-Auswertung 0x745E–0x7482: Wert minus gelerntem Nullpunkt, daraus Bit 0x45 (Leerlauf) und Bit 0x44 (Volllast). In der virtuellen DME mit den gemessenen Werten: Leerlauf bis ADC 45, Volllast ab ADC 200. Bei offenem Eingang schaltet die DME auf eine Ersatzauswertung über Last und Drehzahl (0x760A–0x7633) und trägt Fehler 12 ein. Eine Variante für einen Drosselklappenschalter (0x90A9, Schwelle 0xB0) ist im Programm enthalten, läuft in dieser Codierung aber nicht.

## Fehlercode-Tabelle

Routine **0x8E50** trägt Fehler ein (Code in B, CY = Fehler aktiv, höchstens 0x33 Einträge, Anzahl in XRAM 0xEC). Alle Prüfstellen holen ihren Code aus der Tabelle **EPROM 0x4532–0x454F** (Parameterblock 0x44F5 + 0x3D …). Code 0xFF bedeutet: Prüfung abgeschaltet.

Die Prüfstellen stammen aus dem Code. Die Bedeutungen stammen aus öffentlichen BMW-Listen für die DME 1.7 ([SlideShare](https://www.slideshare.net/slideshow/bmw-fault-code-list/56115742), [eManualOnline](https://www.emanualonline.com/misc/other/bmw-diagnostic-trouble-codes-dtc-emo-444325)); bei 16, 18, 63 und 70 weichen die Listen leicht voneinander ab.

| Code | EPROM | Prüfstelle | Bedeutung |
|---|---|---|---|
| 200 | 0x4532 | 0x3FB8, 0x9071, 0x9112 | Steuergerät (Prüfsumme, Codierbereich) |
| 0xFF | 0x4533, 0x4534 | 0x9447, 0x93E8 | in dieser Software abgeschaltet |
| 41 | 0x4535 | 0x914D, 0x92B3, 0x92CD, 0x931D | Luftmengenmesser (Grenzen, Plausibilität RAM 0x43) |
| 54 | 0x4536 | 0x914D | Versorgungsspannung |
| 77 | 0x4537 | 0x914D | Ansauglufttemperatur |
| 78 | 0x4538 | 0x914D | Kühlmitteltemperatur |
| 76 | 0x4539 | 0x914D, nur wenn codiert | CO-Poti |
| 64 | 0x453A | 0x94D5 | Eingriff Getriebesteuerung (EGS) |
| 12 | 0x453B | 0x7405, 0x7449 | Drosselklappenschalter |
| 16 | 0x453C | 0x9DEF | Zündung / Bezugsmarke |
| 83 | 0x453D | 0x94EF | ASC-Eingriff |
| 82 | 0x453E | 0x9511 | MSR-Eingriff |
| 73 | 0x453F | 0x62CC | Geschwindigkeitssignal |
| 85 | 0x4540 | 0x94A2 | Klimakompressor |
| 63 | 0x4541 | 0x947F | Getriebe-Signal P/N |
| 70 | 0x4542 | 0x9396 | Lambdasonde |
| 201 | 0x4543 | 0x93B8 | Lambdaregelung |
| 29, 18, 1, 37, 36, 8, 48, 11, 2 | 0x4544–0x454C | Endstufen-Schleife 0x9871 (R4 = 1 … 9) | Leerlaufsteller, Endstufe Pin 18, Benzinpumpenrelais, Lambdaheizung, Tankentlüftung, Kontrollleuchte, Klima-Abschaltung, 11: vermutlich Drosselklappen-Signal an ein Automatik-Getriebesteuergerät (EGS), Leerlaufsteller |
| 3, 32 | 0x454D, 0x454E | Schleife 0x9A11 | Einspritzventil-Gruppen |
| 100 | 0x454F | 0x9A6D (XRAM 0xC9 ≠ 0) | interne Endstufen-Prüfung |

Die Endstufen-Codes sind **DME-Pinnummern**. Das zeigt der Stellgliedtest (Befehl 04): Er nimmt als Nummer ebenfalls den Pin (M1.7: 3, 32, 29, 36, 37, 48; M1.3: 16, 17, 4, 5, 23, 33), und diese Pins passen zur Pinbelegung auf [e30zone](https://www.e30zone.net/e30wiki/index.php/ECU_Pinouts) (Einspritzgruppen, Leerlaufsteller, Tankentlüftung, Lambdaheizung, Klima-Abschaltung). Pin 11 ist dort der Ausgang „EGS – DKV“, also das Drosselklappen-Signal an ein Automatikgetriebe. Den 318is gab es nur mit Schaltgetriebe; am Stecker ist das noch nicht geprüft.

Die Endstufen-Schleifen werten Statusbits aus dem Peripherie-Baustein aus (RAM 0x2E/0x2F, 0x33/0x34). Die Lambdaheizung (37) wird nur geprüft, wenn RAM 0xBC Bit 0 = 0; Tankentlüftung (36) und Klima-Abschaltung (48) nur bei passender Codierung (RAM 0xBA).

**ADC 5:** Die Prüfung als CO-Poti (76) und die Prüfung der Lambdaheizung (37) schließen sich über RAM 0xBC aus. ADC 5 ist damit je nach Codierung Lambdasonde (Kat) oder CO-Poti (ohne Kat).

In der virtuellen DME treten 12, 16, 63, 64 und 83 auf: Drosselklappe, Bezugsmarke, Getriebe, EGS und ASC sind dort nicht nachgebildet.
