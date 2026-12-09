#!/usr/bin/env python3
"""
m17checksum.py - Pruefsumme eines Motronic-1.7/1.3-EPROM-Abbilds (32 KB) pruefen
und auf Wunsch eine korrigierte KOPIE schreiben. Die Originaldatei wird nie veraendert.

Regel (aus dem Code der DME, Routine 0x900B, am Tisch bestaetigt):
  16-Bit-Summe ueber 0x0000-0x9EFF des Gesamtspeichers
    = interner CPU-ROM 0x0000-0x1FFF   (Summe 0xB51F, gleich in M1.3 und M1.7)
    + EPROM 0x2000-0x7FFF
    + EPROM 0x0000-0x1EFF               (Spiegel bei 0x8000-0x9EFF)
  gespeichert im EPROM bei 0x1F00 (High) / 0x1F01 (Low).
  Der Bereich ab 0x1F00 (Kennung, Codierung, Abgleich) zaehlt NICHT mit.

Benutzung:
  python3 m17checksum.py eprom.bin                 # nur pruefen
  python3 m17checksum.py eprom.bin --fix neu.bin   # korrigierte Kopie schreiben
"""
import argparse, sys

INTERNAL_ROM_SUM = 0xB51F

def calc(e):
    return (INTERNAL_ROM_SUM + sum(e[0x2000:0x8000]) + sum(e[0x0000:0x1F00])) & 0xFFFF

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("eprom")
    ap.add_argument("--fix", metavar="NEUE_DATEI")
    a = ap.parse_args()
    e = bytearray(open(a.eprom, "rb").read())
    if len(e) != 0x8000:
        sys.exit(f"Datei hat {len(e)} Bytes, erwartet 32768 (27C256)")
    c, s = calc(e), (e[0x1F00] << 8) | e[0x1F01]
    print(f"berechnet 0x{c:04X}, gespeichert 0x{s:04X} -> {'OK' if c == s else 'FALSCH (DME meldet Code 200)'}")
    if a.fix:
        if a.fix == a.eprom:
            sys.exit("Bitte eine NEUE Datei angeben, das Original bleibt unveraendert.")
        e[0x1F00], e[0x1F01] = c >> 8, c & 0xFF
        assert calc(e) == c  # 0x1F00/01 liegen ausserhalb der Summe
        open(a.fix, "wb").write(e)
        print(f"Kopie mit Pruefsumme 0x{c:04X} geschrieben: {a.fix}")

if __name__ == "__main__":
    main()
