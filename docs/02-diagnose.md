# Diagnose-Protokoll (Bosch KW-71)

Aus dem EPROM-Code abgeleitet und am Tisch mit einem FTDI-KKL-Kabel bestätigt.

## Verbindungsaufbau

1. Der Tester sendet die **Adresse 0x10 mit 5 Baud** (über die K-Leitung genügt). Die DME wertet das Wecksignal alle 10 ms in Routine 0x809D aus.
2. Die DME antwortet mit **0x55 0x00 0x81**. Die Keywords stehen bei 0x450D/0x450E.
3. Der Tester schickt das letzte Keyword **invertiert** zurück: **0x7E**.
4. Ab dann gilt **9600 Baud 8N1** (bei 12-MHz-Quarz).
5. Die DME sendet zuerst ihre Kennung in mehreren Blöcken mit Titel F6. Der Tester bestätigt jeden Block mit ACK (09).

Nach einer Sitzung ein paar Sekunden warten, bevor erneut geweckt wird.

## Blockformat

```
[Länge] [Zähler] [Titel] [Daten …] [0x03]
```
- Länge = Anzahl Bytes nach dem Längenbyte.
- Der Zähler wird bei jedem Block weitergezählt (beide Seiten).
- Jedes Byte außer dem Endbyte 0x03 schickt der Empfänger **invertiert** als Echo zurück, erst dann folgt das nächste Byte.
- Ohne Anfrage hält ein ACK-Block (Titel 09) die Verbindung offen.

## Befehle (Titel = Index + 1 in der Tabelle bei 0x44F5)

| Titel | Funktion | Format / Bedingung |
|---|---|---|
| 01 | RAM lesen | `[Anzahl][Bereich][Adresse]`. Bereich 0 = interner RAM, 1 = SFR (nur P1 0x90, P3 0xB0, P4 0xE8, P5 0xF8), ≥ 2 = XRAM-Seite (Bereich − 2) |
| 02 | RAM schreiben | `[0x53][Anzahl][Bereich][Adresse][Daten …]`, Bereich wie bei 01; nur bei Drehzahl 0. An der M1.3 getestet (XRAM geschrieben und zurückgelesen) |
| 03 | ROM lesen | `[Anzahl][Adr-H][Adr-L]`. Sonderadressen liefern **dekodierte** Werte (Mehrheitsentscheid): 0x9F48 → 2 Byte Codierung, 0x9F8A → 1 Byte, 0x9F42/0x9F45 → Abgleich. Damit lässt sich auch der interne ROM 0x0000–0x1FFF lesen |
| 04 | Stellgliedtest | `[Pin]`, nur bei Drehzahl 0. Die Nummer ist der DME-Pin: M1.7 3 / 32 (Einspritzgruppen), 29 (Leerlaufsteller), 36 (Tankentlüftung), 37 (Lambdaheizung), 48 (Klima-Abschaltung). M1.3: 16 / 17, 4, 5, 23, 33. Andere Nummer → NAK. An der M1.3 getestet |
| 05 | Fehlerspeicher löschen | Routine 0x89C4; an der M1.3 getestet (ACK) |
| 06 | Ende | danach springt die DME bei Drehzahl 0 durch eine Neu-Initialisierung der Peripherie (0x5C00) |
| 07 | Fehlerspeicher lesen | XRAM 0x0300, Einträge à 5 Byte, Anzahl in XRAM 0xEC; Umgebungsbedingungen Drehzahl/Last bzw. Temperatur |
| 08 | ADC lesen | `[Kanal 0–7]` |
| 09 / 0A | ACK / NAK | |
| 0B | ID-Tabelle | aus EPROM 0x1EE5 / 0x1EF1 / 0x1EFD |
| 0C | **EPROM programmieren** | nur bei Drehzahl 0, siehe [Codierung](05-codierung-pruefsumme.md#programmieren-über-die-diagnose) |

Antwort-Titel: FE RAM, FD ROM, FC Fehler, FB ADC, FA ID-Tabelle, F9 Programmier-Ergebnis, F6 Kennung (ASCII).

Gemessenes Tempo: etwa 0,4 s pro Anfrage mit 12 Datenbytes, also gut 2 Anfragen pro Sekunde.

## Drehzahlgrenze

Die Diagnose-Routine 0x809D vergleicht zuerst die Drehzahl (RAM 0x3B) mit dem Parameter **0x44F5 + 0x22 = 0x32** (50 × 40 = 2000 U/min). Liegt die Drehzahl darüber, kehrt sie sofort zurück. Das betrifft Wecken, Echos und Zeitüberwachung. Über 2000 U/min antwortet die DME also nicht. Sobald die Drehzahl wieder darunter liegt, lässt sie sich neu wecken. `m17live.py` macht das automatisch.

Das Byte zu erhöhen ist mit einem EPROM-Emulator der naheliegende erste Eingriff. In der [virtuellen DME](07-virtuelle-dme.md#diagnose-über-2000-umin) getestet:

| Stand | Ergebnis |
|---|---|
| Original (0x4517 = 0x32) | Diagnose bei 1500 U/min ja, bei 2500 U/min nein |
| 0x4517 = 0xFF, Prüfsumme angepasst | Wecken bei 2500, 4000 und 5000 U/min erfolgreich, bei 4500, 5500 und 6000 U/min nicht: die 5-Baud-Abtastung wird bei hoher Drehzahl unzuverlässig |
| 0x4517 = 0xFF, Verbindung unter 4000 U/min aufgebaut | Verbindung hält bis 6400 U/min, Werte korrekt |
| Einfluss auf Zündung/Einspritzung beim Lesen | Funkenlage ±0,07–0,13° (ohne Lesen ±0,05–0,12°), weiterhin genau 1 Einspritzung je Umdrehung |

Empfehlung für einen Logger mit diesem Patch: unter etwa 4000 U/min verbinden und die Verbindung dann halten. Am echten Motor ist das noch nicht geprüft.

## Zweiter Zugang: Applikations-Schnittstelle

Weckt der Tester mit einer anderen Adresse, landet die DME in einem zweiten Modus (0x772B). Dieser ist nur aktiv, wenn das Byte 0x4240 Bit 1 gesetzt hat. Er arbeitet mit seriellem Modus 2 (9 Bit), sehr hoher fester Baudrate und streamt laufend 8 frei wählbare Messgrößen. Dieser Modus kann Zündung und Einspritzung beeinflussen (Bit 0x49) und wurde **nicht** benutzt.

Die Messgrößen stehen im EPROM ab **0x4241**: Anzahl (6), danach je Eintrag [Typ][Adresse]: `00 63`, `00 99`, `00 3C`, `02 44`, `02 48`, `02 11` (Typ 0 = interner RAM direkt, sonst umgerechnet). Routine 0x7640 schreibt Anzahl und Werte außerdem laufend nach XDATA **0xDE00…** und 0x9E00… (Ausgabe für ein Applikationsgerät; im Seriengerät ohne Gegenstelle). Das Tuning-EPROM hat hier andere Messgrößen eingetragen; auf den Motor hat das keinen Einfluss.
