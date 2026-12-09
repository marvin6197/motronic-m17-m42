# Codierbereich, Prüfsumme, Programmieren

## Codier- und Abgleichbereich (EPROM 0x1F37–0x1FC4)

Dieser Bereich zählt **nicht** zur Prüfsumme. Im Code liegt er bei 0x9F37 ff. (EPROM + 0x8000). Jeder Wert ist **dreifach** gespeichert und wird per Mehrheitsentscheid gelesen (Routine 0x898A). Fehlerbits gehen nach XRAM 0xC8 und lösen **Fehlercode 200** aus.

| EPROM | Inhalt (untersuchte DME) | Ziel | Bedeutung |
|---|---|---|---|
| 0x1F39–0x1F41 | `F4 01 F4 01 01 0F 2D 00 00` | RAM 0x08–0x0F, 0x18 | Zeitparameter für das Programmieren |
| 0x1F42 ×3 | 7E | XRAM 0x26 (Standard 0x80) | Werks-Abgleich, verrechnet mit ADC 5 |
| 0x1F45 ×3 | 7F | Faktor auf RAM 0x36 (0x80 = 1,0) | Werks-Abgleich Batteriespannung (≈ −0,8 %) |
| 0x1F48, Sätze à 6 Byte (max. 12) | `80 80 80 1E 1E 1E` / `FF FF FF 01 01 01` / `80 80 80 1E 1E 1E` | RAM 0xBA, 0xBB | Codierung; **der letzte belegte Satz gilt** |
| 0x1F8A, Sätze à 3 Byte (max. 16) | leer | XRAM 0x7A | Varianten-Byte (Bits 6–7, 3–5, 0–2) |
| ab 0x1FBA | ASCII | – | vermutlich Werks- bzw. Seriennummer |

- **0xBA** wählt Kennfeld-Varianten und Parameterblöcke (Bits 1–4, siehe [Kennfelder](04-kennfelder.md)).
- **0xBB** = 0x1E enthält Freigabe-Bits. Bit 2 schaltet Plausibilitätsprüfungen ein (0x93D6, 0x940F). Bit 0 → 0xBC (gibt die Prüfung von ADC 5 frei).
- Weil ein EPROM-Bit ohne Löschen nur von 1 nach 0 gehen kann, wird nie überschrieben. Ein neuer Satz kommt in den nächsten freien Platz.
- Mit dem Diagnose-Befehl 03 liefern die Adressen 0x9F48, 0x9F8A, 0x9F42 und 0x9F45 bereits die dekodierten Werte.
- Ein Tuning-Chip mit neutralem Abgleich (80/80) verliert den Werks-Abgleich der jeweiligen DME.

## Prüfsumme

```
Summe = 0xB51F                       (Summe des internen ROM 0x0000–0x1FFF, M1.3 und M1.7 gleich)
      + Σ EPROM[0x2000 … 0x7FFF]
      + Σ EPROM[0x0000 … 0x1EFF]
      (16 Bit, Überlauf verworfen)
gespeichert: EPROM 0x1F00 (High), 0x1F01 (Low)
```

Geprüft wird einmal nach dem Einschalten (Routine 0x900B, erledigt = XRAM 0xC2 Bit 7). Ein Fehler setzt **Code 200**. Die Konstante 46367 = 0xB51F steht so auch im R3V-Forum.

`tools/m17checksum.py eprom.bin --fix neu.bin` schreibt eine korrigierte Kopie.

## Programmieren über die Diagnose (Befehl 0C)

Die DME kann ihren eigenen EPROM im eingebauten Zustand beschreiben. So wurde vermutlich am Band oder in der Werkstatt codiert.

- Anfrage `[Anzahl][Adr-H][Adr-L][Daten…]`, nur bei Drehzahl 0. Der Zielbereich muss leer sein (0xFF). Sonderfälle:
  - 0x9F48: genau 6 Byte, freier Platz wird gesucht (0x88EA)
  - 0x9F8A: genau 3 Byte
- Ausführung im internen ROM bei 0x0100:
  - Interrupts aus, Watchdog wird bedient.
  - Adresse und Daten gehen direkt über P0/P2 an den EPROM.
  - Die Programmierimpulse kommen über P5.5.
  - Zeiten aus 0x1F39: 15 Impulse à ~1 ms, Prüfen, dann 45 × 1 ms Nachprogrammieren.
- Antwort F9 `[Adr-H][Adr-L][Status]`: 1 = OK, 2 = Prüffehler, 3 = kein freier Platz, 4 = falsche Länge.
- Ohne Programmierspannung an der Diagnosedose (Pin 18) wird nichts geschrieben.

⚠️ Nur von Hand und mit Bedacht einsetzen. Ein falsch geschriebener Codiersatz lässt sich ohne Löschen des EPROMs nicht zurücknehmen. **Niemals mit gestecktem EPROM-Emulator.**
