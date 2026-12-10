# Kennfelder und Kennlinien

## Kopf-Format

Jede Kennlinie (eine Achse) und jedes Kennfeld (zwei Achsen) beginnt mit einem Kopf:

```
[RAM-Adresse der Eingangsgröße] [n] [n Achsbytes]          ← Achse 1
([RAM-Adresse] [m] [m Achsbytes])                           ← Achse 2, nur bei Kennfeldern
[Werte: n bzw. n × m Byte]
```
- Die Achsbytes sind **Abstände** zwischen den Stützstellen. Das letzte Byte ist 256 − höchste Stützstelle. Die Interpolations-Schleife 0x046A addiert die Abstände, bis ein Übertrag kommt.
- Die Eingangsgröße wird über `@R0` in Registerbank 1 gelesen. 0x03/0x04 bedeuten deshalb „Wert aus R3/R4 des Aufrufers“.
- Drehzahl-Achse: Wert × 40 U/min (RAM 0x3B). Die Formel aus dem TunerPro-Forum, (256 − Achsbyte) × 40 für die letzte Stützstelle, ergibt dasselbe.

## Interpolation (interner ROM 0x0400)

Aufruf mit `R2` = laufende Nummer. Die Routine zählt R2 selbst hoch, sodass aufeinanderfolgende Aufrufe die nächsten Einträge nehmen.

1. Auswahltabelle bei RAM 0x75/0x76 (im Bereich 0x4000–0x4110): Eintrag = Tabelle[R2]. 0xFF heißt „nicht vorhanden“ (Bit 0x4B).
2. Eintrag Bit 0: 0 = Kennlinie, 1 = Kennfeld.
3. Kopf-Adresse = 16-Bit-Wort bei **Basis (RAM 0x73/0x74) + (Eintrag & 0xFE)**.
4. Interpolation linear: 0x0493 für eine Achse, 0x04A2 für zwei. Die Zeile wird per MUL aus Index × Spaltenzahl bestimmt.

Je nach Aufgabe werden Basis und Auswahltabelle vorher gesetzt, z. B. Setup 0x790C (Basis 0x45B0) oder 0x7937 (Basis 0x462C). `tools/m17maps.py` listet alle Köpfe mit Eingangsgröße und Stützstellen. In SW 1267356346 sind es 137, davon 74 über der Drehzahl und 33 über der Kühlmitteltemperatur.

## Haupt-Kennfelder: 10 „Paare“ zu je 12 × 12

Jedes Paar besteht aus zwei getrennten Kennfeldern mit gemeinsamer mittlerer Stützstelle. Ein Teil umfasst 12 × 6 Felder für kleine Last, der andere 12 × 7 für große Last. Zusammen sind das 12 Drehzahl- × 12 Last-Stützstellen (800–6480 U/min).

| Paare | Aufgabe | Setup / Basis | Korrektur (Hook) | Bedeutung |
|---|---|---|---|---|
| 1–5 | 0x38C5 | 0x79EF, Basis 0x45BA, Auswahl 0x4056–0x405E | XRAM 0x0112, neutral 128 | **Einspritzung**, Faktor (128 = × 1,00) |
| 6–10 | 0x3522 | 0x7967, Basis 0x462C, Auswahl 0x40AA–0x40BA | XRAM 0x0111, neutral 30 | **Zündwinkel** |

Aktiv ist immer nur ein Paar je Gruppe. Gewählt wird es über die Bits 1–4 des Codierbytes **RAM 0xBA** (aus dem [Codierbereich](05-codierung-pruefsumme.md)):

| Bits in 0xBA | Einspritzung | Zündung |
|---|---|---|
| Bit 4 = 1, Bit 1 = 0 | Paar 1 | Paar 6 |
| Bit 4 = 1, Bit 1 = 1 | Paar 1 ↔ 2 (Umschaltung nach RAM 0xA5 mit Hysterese) | Paar 7 |
| Bit 4 = 0, Bit 3 = 0, Bit 2 = 1, Bit 1 = 0 | Paar 3 | Paar 8 |
| … Bit 1 = 1 | Paar 3 ↔ 4 | Paar 9 |
| alles andere | **Paar 5** | **Paar 10** |

- Das untersuchte E30-Steuergerät hat 0xBA = 0x80. Damit sind **Paar 5 und Paar 10 aktiv** (live).
- Die Paare 2 und 4 enthalten nur Nullen und sind in dieser Software ungenutzt.
- Zündwinkel: Die verbreitete M1.x-Formel lautet **Grad v. OT = Rohwert × 0,75 − 22,5**. Sie passt zum Neutralwert 30 (= 0°) der Korrektur-Routine 0x360C. In der [virtuellen DME](07-virtuelle-dme.md) bestätigt: Paar 10 ist aktiv, und der Funke verschiebt sich um 0,75° je Stufe. Der Versatz −22,5° ist nicht gemessen.
- Ein untersuchter Tuning-Chip hat jedes Feld der Haupt-Kennfelder gleichmäßig angehoben: Zündung um +6 (≈ +4,5°), Einspritzung um +2 bis +3 (≈ +1,5–2,5 %). Die Form blieb gleich. Zusätzlich ändert er weitere Tabellen und zwei Programmstellen (rund 1 500 Byte). In der virtuellen DME: 2–4° frühere Zündung, bis zu 7 % mehr Einspritzzeit bei Volllast.

## Luftmengenmesser

ADC-Kanal 0 (Stauklappe) wird im Interrupt 0x2CE3 abgetastet. Werte unter 12 werden auf 12 begrenzt. Routine 0x2D6E rechnet ihn mit dem Parameterblock **0x4700** in eine Luftmenge um:

```
Abschnitt i = ADC / 32          (8 Abschnitte)
Rest     j = ADC mod 32
Luftmenge ∝ M[i] × F[j] × 2^E[i]
  M = 0x4700–0x4707  Mantisse je Abschnitt
  E = 0x4708–0x470F  Exponent je Abschnitt (vorzeichenbehaftet)
  F = 0x4710–0x472F  32 Feinfaktoren
```

Das ergibt eine glatte, exponentielle Kennlinie: etwa Faktor 1,8 je 32 ADC-Stufen, über den ganzen Bereich rund 80 : 1. Danach wird mit der Periodendauer (RAM 0x3D/0x3E) multipliziert. Das Ergebnis ist die Luftmenge je Umdrehung = Last (RAM 0x41/0x42 → 0x40).

## Dichte-Korrektur über die Ansauglufttemperatur

Kennfeld mit Kopf **0x4A72**, Werte ab **0x4A83** (in der [virtuellen DME](07-virtuelle-dme.md) nachgewiesen):

```
3B 08  05 0F 0D 14 11 17 19 76     Achse 1: Drehzahl, 8 Stützstellen
37 05  2F 1F 28 24 62              Achse 2: Ansauglufttemperatur RAM 0x37, 5 Stützstellen
8 × 5 Werte, 0x80 = Faktor 1,0
```

| | −29 °C | 0,6 °C | 20 °C | 46 °C | 68 °C |
|---|---|---|---|---|---|
| RAM 0x37 | 4 | 51 | 82 | 122 | 158 |
| 800 … 4520 U/min | 141 (+10 %) | 133 (+4 %) | 128 (±0) | 123 (−4 %) | 120 (−6 %) |
| 5520 U/min | 141 | 133 | 128 | 125 | 122 |

Stützstellen der Drehzahl: 800, 1000, 1600, 2120, 2920, 3600, 4520, 5520 U/min. Die erste Stützstelle ergibt sich aus 256 − Summe aller Achsbytes, danach werden die Abstände addiert; das letzte Byte ist 256 − höchste Stützstelle (siehe [Kopf-Format](#kopf-format)).

Nachweis: Nur die Ansauglufttemperatur verändert (3000 U/min, gleiche Luftmenge), dann das Kopfbyte 0x4A7C von 0x37 auf 0x38 (Kühlmittel, konstant) umgelenkt. Danach hängt die Einspritzzeit nicht mehr von der Ansaugluft ab. Alle übrigen Kennlinien mit Eingang 0x37 oder 0x31 ändern die Einspritzzeit nicht.

| Ansaugluft | Einspritzzeit | Rechnung 0,0399 ms × Faktor + 0,738 ms |
|---|---|---|
| −10,8 °C | 6,166 ms | 6,166 ms |
| 12,0 °C | 5,924 ms | 5,926 ms |
| 33,5 °C | 5,724 ms | 5,739 ms |
| 53,2 °C | 5,604 ms | 5,603 ms |
| 79,1 °C | 5,524 ms | 5,524 ms |

Der Faktor wirkt auf den mengenabhängigen Teil der Einspritzzeit; der feste Anteil von etwa **0,74 ms** ist die Ansprechzeit der Ventile (bei der simulierten Batteriespannung). Das Tuning-EPROM lässt dieses Kennfeld unverändert.

## Zünd-Spätverstellung über Ansaugluft und Kühlmittel

Kennfeld mit Kopf **0x51C2**, Werte ab **0x51CD** (in der virtuellen DME nachgewiesen):

```
38 03  12 1D 19          Achse 1: Kühlmitteltemperatur RAM 0x38, 3 Stützstellen
37 04  10 10 17 7F       Achse 2: Ansauglufttemperatur RAM 0x37, 4 Stützstellen
3 × 4 Werte, Spätverstellung in Schritten von 0,75°
```

| Kühlmittel \ Ansaugluft | 15 °C | 25 °C | 35 °C | 50 °C |
|---|---|---|---|---|
| 85 °C (RAM 184) | 0 | 0 | 1 (0,75°) | 9 (6,75°) |
| 97 °C (RAM 202) | 0 | 0 | 4 (3°) | 12 (9°) |
| 114 °C (RAM 231) | 0 | 4 (3°) | 9 (6,75°) | 17 (12,75°) |

Unterhalb und oberhalb der Stützstellen gilt der Randwert. Dazu kommt die Kennlinie **0x4FD3** (Ansaugluft, Stützstellen ≈ 6/16/50/79 °C, Werte 32/30/30/30), die bei kalter Luft 2 Schritte (1,5°) beiträgt.

Nachweis: Ansaugluft −11 °C bzw. 79 °C bei 3000 U/min, Kühlmittel 79 °C: RAM 0x50 = 111 bzw. 119 (6° später bei heißer Luft). Kopfbyte 0x51C7 auf 0x38 umgelenkt → kalt 117; Kopfbyte 0x4FD3 umgelenkt → kalt 113. Das Tuning-EPROM lässt beide unverändert.
