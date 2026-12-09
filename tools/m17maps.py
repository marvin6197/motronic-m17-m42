#!/usr/bin/env python3
"""
m17maps.py - Kennfeld-Verzeichnis eines M1.7-EPROM-Abbilds auflisten.

Jeder Kennfeld-/Kennlinien-Kopf beginnt mit der RAM-Adresse seiner Eingangsgroesse,
dann Anzahl Stuetzstellen und die Achse (Abstaende, letztes Byte = 256 - hoechster Wert).
Die Zeiger auf die Koepfe liegen als 16-Bit-Woerter in Zeigertabellen (Basis aus
RAM 0x73/0x74). Fuer SW 1267356346 sind die Basen unten eingetragen; bei anderen
Softwarestaenden mit --base angeben.

Benutzung:
  python3 m17maps.py eprom.bin
  python3 m17maps.py eprom.bin --base 0x45B0 --base 0x461E
"""
import argparse, collections

KNOWN_BASES = [0x45B0, 0x461E, 0x467A]   # SW 1267356346: Einspritz-, Zuend- und weitere Gruppe

NAMES = {0x3B: "Drehzahl/40", 0x40: "Last", 0x36: "Batterie", 0x37: "Ansaugluft",
         0x38: "Kuehlmittel", 0x3A: "ADC5", 0x03: "R3 (Uebergabe)", 0x04: "R4 (Uebergabe)"}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("eprom")
    ap.add_argument("--base", action="append", type=lambda s: int(s, 0))
    a = ap.parse_args()
    rom = open(a.eprom, "rb").read()
    b = lambda x: rom[x & 0x7FFF]
    seen, var = set(), collections.defaultdict(int)
    for base in a.base or KNOWN_BASES:
        for k in range(0, 0x60, 2):
            h = (b(base + k) << 8) | b(base + k + 1)
            if not 0x4000 <= h < 0x6000:
                break
            v1, n1 = b(h), b(h + 1)
            if not 1 <= n1 <= 20:
                break
            if h in seen:
                continue
            seen.add(h)
            var[v1] += 1
            pts, acc = [], 256 - b(h + 1 + n1)
            for d in reversed([b(h + 2 + i) for i in range(n1 - 1)]):
                pts.insert(0, acc); acc -= d
            pts.insert(0, acc)
            print("Kopf 0x%04X  Eingang RAM 0x%02X %-16s  %2d Stuetzstellen: %s" %
                  (h, v1, "(" + NAMES.get(v1, "?") + ")", n1, " ".join(map(str, pts))))
    print("\nEingangsgroessen:")
    for v in sorted(var):
        print("  RAM 0x%02X %-18s %3d Koepfe" % (v, NAMES.get(v, "?"), var[v]))

if __name__ == "__main__":
    main()
