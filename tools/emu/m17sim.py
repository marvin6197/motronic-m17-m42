#!/usr/bin/env python3
"""Virtuelle DME: misst Zuendung und Einspritzung an einem Betriebspunkt.

Beispiel:
  python3 tools/emu/m17sim.py --intern intern.bin --eprom eprom.bin --rpm 2400 --afm 180
Winkel = Kurbelwinkel ab der ersten fallenden Flanke nach der Luecke (60-2)."""
import argparse, bisect, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from m17emu import DME, MC, build_image


def winkel(d, t):
    i = bisect.bisect_right(d.ref_times, t) - 1
    return None if i < 0 else (t - d.ref_times[i]) / (MC * 60 / d.rpm) * 360


def messen(image, rpm, afm, adc=None, umdrehungen=4):
    d = DME(image, adc=adc)
    d.adc[0] = afm
    d.run(500_000); d.set_rpm(200); d.run(2_000_000)       # Anlasser
    d.set_rpm(rpm); d.run(2_500_000)                       # einschwingen
    d.out_log.clear()
    d.run(int(MC * 60 / rpm * umdrehungen))
    impulse = {}
    for bit in (1, 2, 3, 5):
        ev = [(t, l) for t, b, l in d.out_log if b == bit]
        impulse[bit] = [(winkel(d, t1), (t2 - t1) / 1000) for (t1, l1), (t2, l2) in zip(ev, ev[1:]) if l1 == 0 and l2 == 1]
    return d, impulse


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--intern', required=True, help='interner ROM, 8192 Byte')
    ap.add_argument('--eprom', required=True, help='EPROM 27C256, 32768 Byte')
    ap.add_argument('--rpm', type=int, default=2400)
    ap.add_argument('--afm', type=int, default=180, help='ADC-Wert Luftmengenmesser (Kanal 0), 12-255')
    ap.add_argument('--adc', help='alle ADC-Kanaele 0-7 kommagetrennt (ueberschreibt Standard)')
    a = ap.parse_args()
    adc = [int(x, 0) for x in a.adc.split(',')] if a.adc else None
    d, imp = messen(build_image(a.intern, a.eprom), a.rpm, a.afm, adc)
    r = d.c.iram
    grad_ms = a.rpm * 360 / 60000
    print(f'Drehzahl RAM 0x3B = {r[0x3b]} (= {r[0x3b]*40} U/min), Last RAM 0x40 = {r[0x40]}')
    ti = (65536 - (r[0x5b] << 8 | r[0x5c])) * 2 / 1000
    print(f'Einspritzzeit RAM 0x5B/5C = {ti:.3f} ms   Zuendung RAM 0x50 = {r[0x50]}   Schliesswinkel RAM 0x55 = {r[0x55]} (= {r[0x55]*0.75:.1f} Grad)')
    for bit, name in ((5, 'Zuendung P1.5 (low = Schliesszeit)'), (2, 'Einspritzung P1.2'), (3, 'Einspritzung P1.3'), (1, 'P1.1')):
        p = [x for x in imp[bit] if x[0] is not None]
        if p:
            w, ms = p[-1]
            extra = f', Funke bei {(w + ms * grad_ms) % 360:.1f} Grad' if bit == 5 else ''
            print(f'{name}: Beginn {w:.1f} Grad, Dauer {ms:.2f} ms{extra}')
    print(f'Fehlerspeicher-Eintraege (simulierte Sensoren fehlen teilweise): {d.xram[0xEC]}')


if __name__ == '__main__':
    main()
