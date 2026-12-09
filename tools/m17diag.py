#!/usr/bin/env python3
"""
m17diag.py - Lesewerkzeug fuer die Bosch Motronic M1.7 (BMW E30 318is, M42)

Protokoll (aus dem EPROM-Code abgeleitet, siehe docs/02-diagnose.md):
  * Wecken: Adresse 0x10 mit 5 Baud auf der K-/L-Leitung
  * DME antwortet 0x55 0x00 0x81, Tester schickt 0x7E (= 0x81 invertiert) zurueck
  * danach 9600 Baud 8N1, Bloecke:  [Laenge] [Zaehler] [Titel] [Daten...] [0x03]
    Laenge = Anzahl Bytes nach dem Laengenbyte. Jedes Byte ausser 0x03 wird vom
    Empfaenger invertiert zurueckgeschickt (Echo).

Das Skript schickt NUR lesende Befehle. Schreib-, Stellglied- und
Loeschbefehle sind absichtlich gesperrt.

Benutzung (Beispiele):
  python3 m17diag.py --sim id                 # Probelauf gegen simulierte DME
  python3 m17diag.py ports                    # USB-Seriell-Geraete auflisten
  python3 m17diag.py id                       # wecken + Teilenummern lesen
  python3 m17diag.py faults                   # Fehlerspeicher lesen
  python3 m17diag.py ram 0x3b 4               # internen RAM lesen
  python3 m17diag.py xram 0x0300 10           # externen RAM lesen
  python3 m17diag.py rom 0x2000 12            # Programmspeicher lesen
  python3 m17diag.py adc 3                    # Analogeingang 0..7 messen
  python3 m17diag.py live                     # Drehzahl/Last/ADC laufend
  python3 m17diag.py dump 0x0000 0x1fff out.bin   # Speicherbereich sichern
"""

import argparse
import datetime as _dt
import os
import sys
import time

# --------------------------------------------------------------------------
# Protokoll-Konstanten (Werte aus Parametertabelle 0x44F5 im EPROM)
# --------------------------------------------------------------------------
ECU_ADDRESS = 0x10
BAUD = 9600

T_RAM_READ = 0x01      # Antwort 0xFE
T_RAM_WRITE = 0x02     # GESPERRT
T_ROM_READ = 0x03      # Antwort 0xFD
T_ACTUATOR = 0x04      # GESPERRT (Stellglieder)
T_CLEAR_FAULTS = 0x05  # GESPERRT
T_END = 0x06
T_FAULTS = 0x07        # Antwort 0xFC (mehrere Bloecke)
T_ADC = 0x08           # Antwort 0xFB
T_ACK = 0x09
T_NAK = 0x0A
T_IDTAB = 0x0B         # Antwort 0xFA (mehrere Bloecke)
T_UNKNOWN_0C = 0x0C    # GESPERRT (ruft internen CPU-Code auf)

ALLOWED_TITLES = {T_RAM_READ, T_ROM_READ, T_END, T_FAULTS, T_ADC, T_ACK, T_IDTAB}

TITLE_NAMES = {
    0x01: "RAM lesen", 0x02: "RAM schreiben", 0x03: "ROM lesen",
    0x04: "Stellgliedtest", 0x05: "Fehler loeschen", 0x06: "Ende",
    0x07: "Fehlerspeicher", 0x08: "ADC lesen", 0x09: "ACK", 0x0A: "NAK",
    0x0B: "ID-Tabelle", 0x0C: "unbekannt",
    0xF6: "ASCII-Kennung", 0xF9: "Antwort 0C", 0xFA: "ID-Tabelle",
    0xFB: "ADC-Wert", 0xFC: "Fehlerspeicher", 0xFD: "ROM-Daten", 0xFE: "RAM-Daten",
}

MAX_READ = 12          # Bytes pro Leseblock (sicherer Wert)


class DiagError(Exception):
    pass


# --------------------------------------------------------------------------
# Protokoll-Log
# --------------------------------------------------------------------------
class Log:
    def __init__(self, path=None, verbose=False):
        self.verbose = verbose
        self.f = open(path, "a", encoding="utf-8") if path else None
        self.t0 = time.monotonic()

    def raw(self, direction, data):
        line = "%9.3f %s %s" % (time.monotonic() - self.t0, direction,
                                " ".join("%02X" % b for b in data))
        if self.f:
            self.f.write(line + "\n")
            self.f.flush()
        if self.verbose:
            print("   " + line)

    def note(self, text):
        if self.f:
            self.f.write("# " + text + "\n")
            self.f.flush()


# --------------------------------------------------------------------------
# Leitung: echte serielle Schnittstelle (pyserial)
# --------------------------------------------------------------------------
class SerialLink:
    def __init__(self, port, local_echo=True):
        try:
            import serial  # noqa: F401
        except ImportError:
            sys.exit("pyserial fehlt. Einmalig einrichten:\n  python3 -m venv ~/Documents/E30-ECU/.venv\n  ~/Documents/E30-ECU/.venv/bin/pip install pyserial\nDann starten mit:  ~/Documents/E30-ECU/.venv/bin/python ~/Documents/E30-ECU/tools/m17diag.py ...")
        import serial
        self.serial = serial
        self.ser = serial.Serial(port, BAUD, bytesize=8, parity="N", stopbits=1,
                                 timeout=0.5)
        self.local_echo = local_echo

    def set_lines(self, low, mode, invert):
        """K-Leitung (TX via Break) und optional L-Leitung (RTS/DTR) setzen."""
        self.ser.break_condition = low
        if mode in ("rts", "dtr"):
            level = (not low) if invert else low
            if mode == "rts":
                self.ser.rts = level
            else:
                self.ser.dtr = level

    def write(self, data):
        self.ser.write(bytes(data))
        self.ser.flush()

    def read(self, n, timeout):
        self.ser.timeout = timeout
        return self.ser.read(n)

    def flush_input(self):
        self.ser.reset_input_buffer()

    def close(self):
        self.ser.close()


# --------------------------------------------------------------------------
# Simulierte DME (verhaelt sich wie der Code im EPROM, fuer Probelaeufe)
# --------------------------------------------------------------------------
class SimECU:
    def __init__(self, eprom=None):
        self.eprom = eprom or bytes(0x8000)
        self.iram = bytearray(256)
        self.iram[0x3B] = 20          # 800 1/min
        self.iram[0x40] = 47          # Last
        self.xram = bytearray(0x10000)
        # zwei Beispiel-Fehler im Fehlerspeicher
        self.xram[0xEC] = 2
        self.xram[0x300:0x30A] = bytes([0x0F, 0x14, 0x2F, 0x01, 0x00,
                                        0x22, 0x00, 0x00, 0x02, 0x00])
        self.counter = 0
        self.out = []           # Bytes, die die DME noch senden will
        self.wait_echo = None   # erwartetes Echo vom Tester
        self.inbuf = []
        self.rx = bytearray()   # Bytes zum Tester
        self.state = "sleep"
        self.multi = []         # weitere Bloecke einer Mehrfach-Antwort
        self.init_bits = []

    # Speicher wie im Steuergeraet: 0x0000-0x1FFF interner ROM (unbekannt),
    # 0x2000-0x7FFF EPROM, 0x8000-0xFFFF Spiegel des EPROMs
    def code(self, addr):
        addr &= 0xFFFF
        if addr < 0x2000:
            return 0x00
        return self.eprom[addr & 0x7FFF]

    def _ids(self):
        e = self.eprom
        parts = [(0x1F02, 10), (0x1F0C, 10), (0x1F16, 7), (0x1F1D, 3), (0x1F20, 3)]
        return [(0xF6, bytes(e[a:a + n])) for a, n in parts]

    def _send_block(self, title, data):
        self.counter = (self.counter + 1) & 0xFF
        blk = [len(data) + 3, self.counter, title] + list(data) + [0x03]
        self.out = blk
        self._push_next()

    def _push_next(self):
        b = self.out.pop(0)
        self.rx.append(b)
        last = not self.out                     # Blockende 0x03 wird nicht bestaetigt
        self.wait_echo = None if last else (b ^ 0xFF)

    def wake(self, address):
        if address == ECU_ADDRESS:
            self.state = "kw"
            self.rx += bytes([0x55, 0x00, 0x81])

    def feed(self, b):
        if self.state == "kw":
            if b == 0x7E:
                self.state = "run"
                self.multi = self._ids()
                t, d = self.multi.pop(0)
                self._send_block(t, d)
            return
        if self.state != "run":
            return
        if self.wait_echo is not None:          # Tester bestaetigt unser Byte
            if b != self.wait_echo:
                self.state = "sleep"
                return
            if self.out:
                self._push_next()
            return
        # Byte eines Tester-Blocks
        self.inbuf.append(b)
        if len(self.inbuf) < 1 + self.inbuf[0]:
            self.rx.append(b ^ 0xFF)
            return
        blk, self.inbuf = self.inbuf, []
        self._handle(blk)

    def _handle(self, blk):
        cnt, title, data = blk[1], blk[2], blk[3:-1]
        self.counter = cnt
        if title == T_ACK:
            if self.multi:
                t, d = self.multi.pop(0)
                self._send_block(t, d)
            else:
                self._send_block(T_ACK, [])
        elif title == T_RAM_READ:
            n, hi, lo = data
            if hi == 0:
                d = self.iram[lo:lo + n]
            elif hi == 1:
                d = bytes(n)
            else:
                a = ((hi - 2) << 8) | lo
                d = self.xram[a:a + n]
            self._send_block(0xFE, d)
        elif title == T_ROM_READ:
            n, hi, lo = data
            a = (hi << 8) | lo
            self._send_block(0xFD, [self.code(a + i) for i in range(n)])
        elif title == T_ADC:
            self._send_block(0xFB, [0x00, (data[0] * 31 + 40) & 0xFF])
        elif title == T_FAULTS:
            n = self.xram[0xEC]
            ent = bytes(self.xram[0x300:0x300 + 5 * n])
            chunks = [ent[i:i + 10] for i in range(0, len(ent), 10)] or [b""]
            self.multi = [(0xFC, c) for c in chunks[1:]]
            self._send_block(0xFC, chunks[0])
        elif title == T_END:
            self.state = "sleep"
        else:
            self._send_block(T_NAK, [cnt])


class SimLink:
    """Leitung zur simulierten DME, inkl. Eigen-Echo der K-Leitung."""

    def __init__(self, ecu, local_echo=True):
        self.ecu = ecu
        self.local_echo = local_echo
        self.bits = []
        self.low = False
        self.t_edge = None

    def set_lines(self, low, mode, invert):
        now = time.monotonic()
        if self.t_edge is not None:
            dur = now - self.t_edge
            n = int(round(dur / 0.2))
            self.bits += [0 if self.low else 1] * n
        self.low, self.t_edge = low, now
        if not low and len(self.bits) >= 9:     # Start + 8 Datenbits
            seq = self.bits[-9:]
            if seq[0] == 0:
                addr = sum(bit << i for i, bit in enumerate(seq[1:9]))
                self.ecu.wake(addr)
            self.bits = []

    def write(self, data):
        for b in data:
            if self.local_echo:
                self.ecu.rx.append(b)
            self.ecu.feed(b)

    def read(self, n, timeout):
        out = bytes(self.ecu.rx[:n])
        del self.ecu.rx[:n]
        return out

    def flush_input(self):
        self.ecu.rx.clear()

    def close(self):
        pass


# --------------------------------------------------------------------------
# KW-71 Tester
# --------------------------------------------------------------------------
class M17:
    def __init__(self, link, log, wake_mode="break", l_invert=False, fast_init=False):
        self.link = link
        self.log = log
        self.counter = 0
        self.wake_mode = wake_mode
        self.l_invert = l_invert
        self.bit_time = 0.2 if not fast_init else 0.2

    # --- Byte-Ebene -------------------------------------------------------
    def _read1(self, timeout=1.0):
        b = self.link.read(1, timeout)
        if not b:
            raise DiagError("Zeitueberschreitung: keine Antwort von der DME")
        return b[0]

    def _write1(self, b):
        self.link.write([b])
        if self.link.local_echo:            # K-Leitung: eigenes Byte kommt zurueck
            e = self.link.read(1, 0.5)
            if not e or e[0] != b:
                raise DiagError("Eigen-Echo fehlt/falsch (%r statt %02X) - Kabel/Leitung pruefen" % (e, b))

    # --- Wecken -------------------------------------------------------------
    def wake(self):
        """5-Baud-Adresse 0x10 senden, Keywords lesen, Echo schicken."""
        bt = self.bit_time
        m, inv = self.wake_mode, self.l_invert
        self.log.note("Wecken: Adresse 0x%02X, Modus %s" % (ECU_ADDRESS, m))
        self.link.set_lines(False, m, inv)
        time.sleep(0.4)                              # Leitung ruhig
        bits = [0] + [(ECU_ADDRESS >> i) & 1 for i in range(8)]   # Start + 8 Bits
        for bit in bits:
            self.link.set_lines(bit == 0, m, inv)
            time.sleep(bt)
        self.link.flush_input()                      # Muell vom Break verwerfen
        self.link.set_lines(False, m, inv)           # Stoppbit = Ruhepegel
        t_end = time.monotonic() + 2.5
        sync = None
        while time.monotonic() < t_end:
            b = self.link.read(1, 0.1)
            if b:
                sync = b[0]
                if sync == 0x55:
                    break
        if sync != 0x55:
            raise DiagError("DME antwortet nicht auf das Wecksignal (kein 0x55)")
        kw1 = self._read1(0.5)
        kw2 = self._read1(0.5)
        self.log.raw("<-", [0x55, kw1, kw2])
        time.sleep(0.03)
        self._write1(kw2 ^ 0xFF)
        self.log.raw("->", [kw2 ^ 0xFF])
        return kw1, kw2

    # --- Block-Ebene ----------------------------------------------------------
    def recv_block(self, timeout=2.0):
        n = self._read1(timeout)
        blk = [n]
        time.sleep(0.001)
        self._write1(n ^ 0xFF)
        for i in range(n):
            b = self._read1(1.0)
            blk.append(b)
            if i < n - 1:
                time.sleep(0.001)
                self._write1(b ^ 0xFF)
        self.log.raw("<-", blk)
        if blk[-1] != 0x03:
            raise DiagError("Blockende 0x03 fehlt: %s" % blk)
        self.counter = blk[1]
        return blk[2], bytes(blk[3:-1])

    def send_block(self, title, data=()):
        if title not in ALLOWED_TITLES:
            raise DiagError("Befehl 0x%02X (%s) ist gesperrt" % (title, TITLE_NAMES.get(title, "?")))
        self.counter = (self.counter + 1) & 0xFF
        blk = [len(data) + 3, self.counter, title] + list(data) + [0x03]
        self.log.raw("->", blk)
        for b in blk[:-1]:
            time.sleep(0.002)
            self._write1(b)
            e = self._read1(1.0)
            if e != b ^ 0xFF:
                raise DiagError("DME-Echo falsch: %02X statt %02X" % (e, b ^ 0xFF))
        time.sleep(0.002)
        self._write1(0x03)

    # --- Sitzung ----------------------------------------------------------------
    def collect(self):
        """Bloecke der DME einsammeln, jeden mit ACK bestaetigen, bis die DME ACK sendet."""
        out = []
        while True:
            t, d = self.recv_block()
            if t == T_ACK:
                return out
            if t == T_NAK:
                raise DiagError("DME hat den Befehl abgelehnt (NAK)")
            out.append((t, d))
            self.send_block(T_ACK)

    def connect(self):
        kw = self.wake()
        ids = self.collect()
        return kw, ids

    def request(self, title, data=(), multi=False):
        self.send_block(title, data)
        if multi:
            return self.collect()
        t, d = self.recv_block()
        if t == T_NAK:
            raise DiagError("DME hat den Befehl abgelehnt (NAK)")
        return [(t, d)]

    def keepalive(self):
        self.send_block(T_ACK)
        t, d = self.recv_block()
        return t

    def read_mem(self, space, addr, count):
        if not 1 <= count <= MAX_READ:
            raise DiagError("Anzahl 1..%d" % MAX_READ)
        if space == "rom":
            (t, d), = self.request(T_ROM_READ, [count, addr >> 8, addr & 0xFF])
            if t != 0xFD:
                raise DiagError("unerwartete Antwort 0x%02X" % t)
        else:
            if space == "ram":
                hi, lo = 0x00, addr & 0xFF
            elif space == "sfr":
                hi, lo = 0x01, addr & 0xFF
            else:                            # xram
                hi, lo = (addr >> 8) + 2, addr & 0xFF
            (t, d), = self.request(T_RAM_READ, [count, hi, lo])
            if t != 0xFE:
                raise DiagError("unerwartete Antwort 0x%02X" % t)
        return d

    def adc(self, ch):
        (t, d), = self.request(T_ADC, [ch & 7])
        return d[-1]

    def end(self):
        try:
            self.send_block(T_END)
        except DiagError:
            pass


# --------------------------------------------------------------------------
# Ausgabe-Hilfen
# --------------------------------------------------------------------------
def hexs(d):
    return " ".join("%02X" % b for b in d)


def ascii_rev(d):
    s = bytes(d)[::-1].decode("latin-1")
    return "".join(c if 32 <= ord(c) < 127 else "." for c in s)


def print_ids(kw, ids):
    print("Keywords: %02X %02X  (erwartet 00 81)" % kw)
    names = ["Bosch-Nummer", "Software-Nummer", "BMW-Teilenummer", "Teil 4", "Teil 5"]
    for i, (t, d) in enumerate(ids):
        nm = names[i] if i < len(names) else "Block %d" % (i + 1)
        print("  %-16s %s   (roh: %s)" % (nm + ":", ascii_rev(d), hexs(d)))


def parse_int(s):
    return int(s, 0)


def open_link(args):
    if args.sim:
        eprom = None
        if args.sim_eprom and os.path.exists(args.sim_eprom):
            eprom = open(args.sim_eprom, "rb").read()
        return SimLink(SimECU(eprom), local_echo=not args.no_local_echo)
    if not args.port:
        sys.exit("Bitte --port angeben (siehe: m17diag.py ports)")
    return SerialLink(args.port, local_echo=not args.no_local_echo)


def default_port():
    import glob
    c = sorted(glob.glob("/dev/cu.usbserial*"))
    return c[0] if c else None


# --------------------------------------------------------------------------
def main():
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)
    ap = argparse.ArgumentParser(description="Lesewerkzeug Motronic M1.7 (nur lesend)")
    ap.add_argument("--port", default=None, help="serielles Geraet, z.B. /dev/cu.usbserial-XXXX")
    ap.add_argument("--sim", action="store_true", help="simulierte DME statt Kabel")
    ap.add_argument("--sim-eprom", default=os.path.join(root, "dumps", "eprom.bin"),
                    help="eigener EPROM-Dump fuer die Simulation (optional)")
    ap.add_argument("--wake", default="break", choices=["break", "rts", "dtr"],
                    help="L-Leitung zusaetzlich ueber RTS/DTR treiben")
    ap.add_argument("--l-invert", action="store_true", help="RTS/DTR-Pegel umdrehen")
    ap.add_argument("--no-local-echo", action="store_true",
                    help="Kabel liefert kein Eigen-Echo der K-Leitung")
    ap.add_argument("-v", "--verbose", action="store_true", help="alle Bytes anzeigen")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("ports")
    sub.add_parser("id")
    sub.add_parser("faults")
    sub.add_parser("idtab")
    for name in ("ram", "xram", "sfr", "rom"):
        p = sub.add_parser(name)
        p.add_argument("addr", type=parse_int)
        p.add_argument("count", type=parse_int, nargs="?", default=8)
    p = sub.add_parser("adc")
    p.add_argument("channel", type=parse_int, nargs="?", default=None)
    p = sub.add_parser("live")
    p.add_argument("--interval", type=float, default=0.5)
    p = sub.add_parser("dump")
    p.add_argument("start", type=parse_int)
    p.add_argument("end", type=parse_int, help="letzte Adresse (inklusive)")
    p.add_argument("outfile")
    args = ap.parse_args()

    if args.cmd == "ports":
        try:
            from serial.tools import list_ports
            for p in list_ports.comports():
                print(p.device, "-", p.description)
        except ImportError:
            import glob
            for d in sorted(glob.glob("/dev/cu.*")):
                print(d)
        return

    if not args.sim and not args.port:
        args.port = default_port()
        if args.port:
            print("Benutze", args.port)

    stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    logdir = os.path.join(root, "logs")
    os.makedirs(logdir, exist_ok=True)
    log = Log(os.path.join(logdir, "m17diag_%s%s.log" % (stamp, "_sim" if args.sim else "")),
              verbose=args.verbose)
    link = open_link(args)
    dme = M17(link, log, wake_mode=args.wake, l_invert=args.l_invert)
    try:
        print("Wecke DME (Adresse 0x10, 5 Baud, dauert ca. 2 s) ...")
        kw, ids = dme.connect()
        print_ids(kw, ids)

        if args.cmd == "id":
            pass
        elif args.cmd == "idtab":
            for t, d in dme.request(T_IDTAB, multi=True):
                print("  %02X: %s" % (t, hexs(d)))
        elif args.cmd == "faults":
            blocks = dme.request(T_FAULTS, multi=True)
            data = b"".join(d for t, d in blocks)
            n = len(data) // 5
            print("Fehlerspeicher: %d Eintraege (je 5 Bytes, Bedeutung noch offen)" % n)
            for i in range(n):
                e = data[5 * i:5 * i + 5]
                print("  #%d  Code %02X   Rest: %s" % (i + 1, e[0], hexs(e[1:])))
        elif args.cmd in ("ram", "xram", "sfr", "rom"):
            addr, left = args.addr, args.count
            while left > 0:
                n = min(left, MAX_READ)
                d = dme.read_mem(args.cmd, addr, n)
                print("  %s %04X: %s" % (args.cmd, addr, hexs(d)))
                addr, left = addr + n, left - n
        elif args.cmd == "adc":
            chans = range(8) if args.channel is None else [args.channel]
            for ch in chans:
                v = dme.adc(ch)
                print("  ADC %d: %3d  (%.2f V am Wandler, Skalierung offen)" % (ch, v, v * 5 / 255))
        elif args.cmd == "live":
            print("Strg+C beendet.  n = RAM 0x3B x 40 (1/min), Last = RAM 0x40 (roh)")
            while True:
                r = dme.read_mem("ram", 0x3B, 6)
                ad = [dme.adc(ch) for ch in range(8)]
                print("  n=%5d  Last=%3d   ADC: %s" % (r[0] * 40, r[5], " ".join("%3d" % a for a in ad)))
                time.sleep(args.interval)
        elif args.cmd == "dump":
            out = bytearray()
            addr = args.start
            t0 = time.monotonic()
            while addr <= args.end:
                n = min(MAX_READ, args.end - addr + 1)
                out += dme.read_mem("rom", addr, n)
                addr += n
                if len(out) % 480 < MAX_READ:
                    print("  %04X  (%d Bytes, %.0f s)" % (addr, len(out), time.monotonic() - t0))
            open(args.outfile, "wb").write(out)
            print("Gespeichert:", args.outfile, len(out), "Bytes")
        dme.end()
    except DiagError as e:
        print("FEHLER:", e)
        sys.exit(2)
    except KeyboardInterrupt:
        dme.end()
    finally:
        link.close()


if __name__ == "__main__":
    main()
