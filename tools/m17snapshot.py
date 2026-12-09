#!/usr/bin/env python3
"""
m17snapshot.py - Momentaufnahme des Arbeitsspeichers der M1.7 (nur lesend).

Liest:
  * internen RAM 0x00-0xFF       (Diagnose 01, Bereich 0)
  * externen RAM 0x0000-0x03FF   (Diagnose 01, Bereich 2+; laut Code reiner RAM,
                                  Peripherie bei 0xA0xx/0xBExx/0xDExx wird NICHT gelesen)
  * ADC-Kanaele 0-7
Speichert alles als JSON (plus zwei .bin) unter dumps/snapshots/.
"""
import argparse, datetime, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import m17diag as m

XRAM_END = 0x03FF   # nicht hoeher gehen: dahinter liegt Peripherie

def read_range(ecu, space, start, end):
    out = bytearray()
    a = start
    while a <= end:
        n = min(m.MAX_READ, end - a + 1)
        out += bytes(ecu.read_mem(space, a, n))
        a += n
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", required=True)
    ap.add_argument("--label", default="", help="kurze Beschreibung, z.B. 'Stand, Sensoren offen'")
    a = ap.parse_args()
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    outdir = os.path.join(root, "dumps", "snapshots"); os.makedirs(outdir, exist_ok=True)
    log = m.Log(os.path.join(root, "logs", "m17snapshot_%s.log" % stamp))
    ecu = m.M17(m.SerialLink(a.port), log)
    kw, ids = ecu.connect()
    try:
        ram = read_range(ecu, "ram", 0x00, 0xFF)
        xram = read_range(ecu, "xram", 0x0000, XRAM_END)
        adc = [ecu.adc(ch) for ch in range(8)]
    finally:
        ecu.end()
    base = os.path.join(outdir, "snap_%s" % stamp)
    open(base + "_ram.bin", "wb").write(ram)
    open(base + "_xram.bin", "wb").write(xram)
    json.dump({"zeit": stamp, "label": a.label, "ids": [bytes(d)[::-1].decode("latin-1") for _, d in ids],
               "adc": adc, "ram": ram.hex(), "xram": xram.hex()}, open(base + ".json", "w"), indent=1)
    print("gespeichert:", base + ".json")
    print("ADC 0-7:", adc)

if __name__ == "__main__":
    main()
