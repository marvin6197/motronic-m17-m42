#!/usr/bin/env python3
"""
m17live.py - Live-Logger fuer die Motronic M1.7 (nur lesend).

Liest zyklisch Speicherzellen ueber die Werks-Diagnose (Befehl 01 = RAM lesen,
08 = ADC lesen) und schreibt sie als CSV nach logs/live_<zeit>.csv.

WICHTIG
  * Die DME bearbeitet die Diagnose nur bis 2000 1/min (Parameter 0x44F5+0x22 = 0x32,
    Routine 0x809D kehrt darueber sofort zurueck). Darueber bricht die Verbindung ab.
    Der Logger merkt das, wartet und verbindet neu, sobald die DME wieder antwortet.
  * Nur Lesebefehle. Es wird nichts geschrieben, nichts angesteuert.
  * Im Auto nur als Beifahrer bedienen.

Beispiele
  python tools/m17live.py --port /dev/cu.usbserial-XXXX            # Grundwerte
  python tools/m17live.py --port ... --set voll                     # alles (langsamer)
  python tools/m17live.py --port ... --adc                          # zusaetzlich ADC direkt
  python tools/m17live.py --sim --dauer 20                          # Test ohne DME
"""
import argparse, csv, datetime, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import m17diag as m

# --------------------------------------------------------------------------
# Speicherkarte (Original-Software 1267356346). Status: "sicher" = aus Code
# eindeutig + live gesehen, "Code" = aus Code abgeleitet, "vermutet" = Indiz.
# --------------------------------------------------------------------------
def _batt(v):   return round(v / 15.0 + 0.67, 2)            # live 12 V -> 170, 13 V -> 185
def _temp(v):   return round((v - 50) / 1.58, 1)            # mit Festwiderstaenden geprueft (+-1 Grad)

VARS = [
    # name,          raum,  addr, conv,                 einheit, status,    beschreibung
    ("drehzahl",     "ram", 0x3B, lambda v: v * 40,     "1/min", "Code",    "Motordrehzahl (RAM 0x3B x 40), Achse aller Kennfelder"),
    ("drehzahl_fein","ram", 0x3C, None,                 "roh",   "vermutet","zweite Drehzahl-Skalierung aus gleicher Periodendauer"),
    ("last",         "ram", 0x40, None,                 "roh",   "Code",    "Last (Spaltenachse der Kennfelder), aus 0x41/0x42"),
    ("last16_hi",    "ram", 0x41, None,                 "roh",   "Code",    "Last 16 Bit, High-Byte"),
    ("last16_lo",    "ram", 0x42, None,                 "roh",   "Code",    "Last 16 Bit, Low-Byte"),
    ("batterie",     "ram", 0x36, _batt,                "V",     "Code",    "Batteriespannung (ADC 1)"),
    ("ansaugluft",   "ram", 0x37, _temp,                "°C",    "sicher",  "Ansauglufttemperatur, linearisiert (ADC 2, Kennlinie 0x4837)"),
    ("kuehlmittel",  "ram", 0x38, _temp,                "°C",    "sicher",  "Kuehlmitteltemperatur, linearisiert (ADC 3, Kennlinie 0x4837)"),
    ("adc4",         "ram", 0x39, None,                 "roh",   "Code",    "ADC 4 roh (>= 0xB0 -> Bit 0x44, vermutl. Leerlaufkontakt)"),
    ("lambda",       "ram", 0x3A, None,                 "roh",   "vermutet","ADC 5: Lambdasonde (Kat) oder CO-Poti (ohne Kat), je nach Codierung"),
    ("lmm_neu",      "ram", 0x43, None,                 "roh",   "Code",    "Luftmengenmesser ADC 0, letzte Abtastung"),
    ("lmm_alt",      "ram", 0x44, None,                 "roh",   "Code",    "Luftmengenmesser vorherige Abtastung"),
    ("beschl_anr",   "ram", 0x63, None,                 "roh",   "Code",    "Beschleunigungsanreicherung (aus LMM-Anstieg)"),
    ("zuend_55",     "ram", 0x55, None,                 "roh",   "vermutet","Zuendung/Schliesswinkel (Kennlinie R2=0x13, min 8)"),
    ("einspr_hi",    "ram", 0x5F, None,                 "roh",   "vermutet","Einspritzzeit High (Forum: 5E/5F bei anderer SW, hier +1)"),
    ("einspr_lo",    "ram", 0x60, None,                 "roh",   "vermutet","Einspritzzeit Low"),
    ("grund_ti",     "ram", 0x6D, None,                 "roh",   "Code",    "Faktor fuer Einspritzzeit (Task 0x6327)"),
    ("flags28",      "ram", 0x28, None,                 "bits",  "Code",    "Bit4 = 0x44 (Leerlauf?), Bit5 = 0x45"),
    ("flags29",      "ram", 0x29, None,                 "bits",  "Code",    "Bit4 = 0x4C (Lambda fett/mager?)"),
    ("zuend_xram64", "xram",0x64, None,                 "roh",   "Code",    "Ergebnis Zuendwinkel-Aufgabe 0x3442 (Formel x0,75-22,5 unbestaetigt)"),
    ("korr_zuend",   "xram",0x111,None,                 "roh",   "Code",    "Zuend-Korrektur aus Codierung (30 = neutral)"),
    ("korr_einspr",  "xram",0x112,None,                 "roh",   "Code",    "Einspritz-Faktor aus Codierung (128 = 1,0)"),
]

SETS = {
    "basis": ["drehzahl", "last", "batterie", "ansaugluft", "kuehlmittel", "adc4", "lambda", "flags28", "flags29"],
    "voll":  [v[0] for v in VARS],
}

ADC_NAMES = ["adc0_lmm", "adc1_batt", "adc2_ansaug", "adc3_kuehl", "adc4", "adc5_lambda", "adc6", "adc7"]

# Sicherheitsgrenzen: nur interne RAM 0x00-0xFF und XRAM 0x0000-0x03FF
def _check(space, addr, n):
    if space == "ram" and 0 <= addr and addr + n <= 0x100:
        return
    if space == "xram" and 0 <= addr and addr + n <= 0x400:
        return
    raise SystemExit("Abbruch: Adresse %s 0x%X ausserhalb des erlaubten Lesebereichs" % (space, addr))


def plan_reads(names):
    """Fasst die gewuenschten Zellen zu moeglichst wenigen 12-Byte-Lesebloecken zusammen."""
    want = sorted({(v[1], v[2]) for v in VARS if v[0] in names})
    blocks = []
    for space, addr in want:
        if blocks and blocks[-1][0] == space and addr - blocks[-1][1] < m.MAX_READ:
            blocks[-1][2] = addr - blocks[-1][1] + 1
        else:
            blocks.append([space, addr, 1])
    for b in blocks:
        _check(*b)
    return [tuple(b) for b in blocks]


def read_cycle(dme, blocks, adc_channels):
    mem = {}
    for space, addr, n in blocks:
        d = dme.read_mem(space, addr, n)
        for i, b in enumerate(d):
            mem[(space, addr + i)] = b
    adc = {ch: dme.adc(ch) for ch in adc_channels}
    return mem, adc


# --------------------------------------------------------------------------
# Simulation (fuer Tests ohne DME): Drehzahl rampt hoch und runter; ueber
# 2000 1/min antwortet die simulierte DME nicht mehr (wie die echte).
# --------------------------------------------------------------------------
class LiveSim(m.SimECU):
    def __init__(self, eprom=None):
        super().__init__(eprom)
        self.t0 = time.monotonic()
        self._update()

    def _update(self):
        t = time.monotonic() - self.t0
        rpm = 800 + (t % 16) * 120 if t > 4 else 800        # 800 ... 2720 1/min
        ir = self.iram
        ir[0x3B] = int(rpm / 40)
        ir[0x40] = 40 + int(rpm / 100)
        ir[0x36], ir[0x37], ir[0x38] = 185, 82, 177
        ir[0x39], ir[0x3A] = 254, 94
        ir[0x28] = 0x10
        self.xram[0x111], self.xram[0x112] = 0x1E, 0x80

    def wake(self, address):
        self._update()
        if self.iram[0x3B] > 0x32:          # Weckroutine laeuft auch nur unter 2000 1/min
            return
        self.out, self.inbuf, self.wait_echo, self.rx[:] = [], [], None, b""
        super().wake(address)

    def feed(self, b):
        self._update()
        if self.state == "run" and self.iram[0x3B] > 0x32:   # wie 0x809D: ueber 2000 1/min keine Diagnose
            return
        super().feed(b)


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser(description="Live-Logger M1.7 (nur lesend)")
    ap.add_argument("--port", default=None)
    ap.add_argument("--sim", action="store_true", help="simulierte DME (Test)")
    ap.add_argument("--set", choices=sorted(SETS), default="basis")
    ap.add_argument("--adc", action="store_true", help="zusaetzlich ADC 0-5 direkt lesen (langsamer)")
    ap.add_argument("--dauer", type=float, default=0, help="Sekunden, 0 = bis Strg+C")
    ap.add_argument("--liste", action="store_true", help="Speicherkarte anzeigen und beenden")
    a = ap.parse_args()

    if a.liste:
        for n, sp, ad, conv, unit, st, desc in VARS:
            print("%-13s %-4s 0x%03X  %-6s %-8s %s" % (n, sp, ad, unit, st, desc))
        return

    names = SETS[a.set]
    blocks = plan_reads(names)
    adc_ch = list(range(6)) if a.adc else []
    print("Lesebloecke:", ", ".join("%s 0x%X+%d" % b for b in blocks),
          "| ADC:", adc_ch or "-", "| ca. %.1f s pro Zeile" % (0.4 * (len(blocks) + len(adc_ch))))

    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    os.makedirs(os.path.join(root, "logs"), exist_ok=True)
    log = m.Log(os.path.join(root, "logs", "m17live_%s.log" % stamp))
    csv_path = os.path.join(root, "logs", "live_%s.csv" % stamp)
    vars_used = [v for v in VARS if v[0] in names]
    cols = ["zeit_s"] + [v[0] for v in vars_used] + \
           [v[0] + "_" + v[4] for v in vars_used if v[3]] + [ADC_NAMES[c] for c in adc_ch]

    def make_link():
        if a.sim:
            return m.SimLink(sim)
        return m.SerialLink(a.port or m.default_port())
    sim_eprom = os.path.join(root, "dumps", "eprom.bin")      # optional, eigener Dump
    sim = LiveSim(open(sim_eprom, "rb").read() if os.path.exists(sim_eprom) else None) if a.sim else None

    t0 = time.monotonic()
    rows = 0
    dme = None
    with open(csv_path, "w", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(cols)
        print("CSV:", csv_path, "  (Strg+C beendet)")
        try:
            while not a.dauer or time.monotonic() - t0 < a.dauer:
                if dme is None:
                    try:
                        dme = m.M17(make_link(), log)
                        dme.connect()
                        print("%7.1f s  verbunden" % (time.monotonic() - t0))
                    except (m.DiagError, OSError) as e:
                        print("%7.1f s  keine Verbindung (%s) - neuer Versuch in 3 s" % (time.monotonic() - t0, e))
                        dme = None
                        time.sleep(3)
                        continue
                try:
                    mem, adc = read_cycle(dme, blocks, adc_ch)
                except (m.DiagError, OSError) as e:
                    print("%7.1f s  Verbindung weg (%s) - evtl. ueber 2000 1/min. Warte 3 s ..." %
                          (time.monotonic() - t0, e))
                    log.note("Verbindung weg: %s" % e)
                    w.writerow(["%.2f" % (time.monotonic() - t0)] + [""] * (len(cols) - 1))
                    dme = None
                    time.sleep(3)
                    continue
                t = time.monotonic() - t0
                raw = [mem.get((v[1], v[2]), "") for v in vars_used]
                conv = [v[3](mem[(v[1], v[2])]) for v in vars_used if v[3]]
                w.writerow(["%.2f" % t] + raw + conv + [adc[c] for c in adc_ch])
                f.flush()
                rows += 1
                d = {v[0]: mem[(v[1], v[2])] for v in vars_used}
                line = "%7.1f s  n=%5d  Last=%3d  U=%5.2f V  Luft=%3d  Kuehl=%3d  ADC4=%3d  Lambda=%3d  Bits28=%02X" % (
                    t, d.get("drehzahl", 0) * 40, d.get("last", 0), _batt(d.get("batterie", 0)),
                    d.get("ansaugluft", 0), d.get("kuehlmittel", 0), d.get("adc4", 0), d.get("lambda", 0),
                    d.get("flags28", 0))
                if adc_ch:
                    line += "  ADC:" + " ".join("%3d" % adc[c] for c in adc_ch)
                print(line)
        except KeyboardInterrupt:
            pass
        finally:
            if dme:
                dme.end()
    print("Fertig: %d Zeilen in %s" % (rows, csv_path))


if __name__ == "__main__":
    main()
