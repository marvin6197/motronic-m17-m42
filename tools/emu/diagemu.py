"""Verbindet das echte Diagnose-Werkzeug (m17diag.M17) mit der virtuellen DME.
Zeit = Emulatorzeit. K-Leitung: Wecken ueber Baustein-Register 0xA040 Bit 3 (invertiert),
danach serielle Schnittstelle der CPU (SBUF/SCON) mit 9600 Baud."""
import sys, types
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from m17emu import DME, MC
import m17diag

INVERT = True       # Register 0xA040 Bit 3 = Pegel der K-Leitung
BYTE_CYC = int(MC * 10 / 9600)        # 10 Bit je Zeichen


class KLine:
    def __init__(self, dme, self_echo=False):
        self.d = d = dme
        self.low = False
        self.to_tester = bytearray()
        self.tx_busy_until = 0
        self.rx_queue = []            # (zeit, byte) fuer die DME
        self.self_echo = self_echo
        c = d.c
        c.wr_hook[0x99] = self._sbuf_write
        c.rd_hook[0x99] = lambda cpu: self.rx_sbuf
        self.rx_sbuf = 0
        self.local_echo = True
        orig = d.xrd
        def xrd(a):
            v = orig(a)
            if a == 0xA040:
                v = (v & ~0x08) | (0x08 if (self.low ^ INVERT) else 0)
            return v
        d.xrd = xrd
        c.xrd = xrd
        self.pending_tx = []          # (zeit, byte)
        old_run = d.run
        def run(cycles, trace=None):
            end = c.cycles + cycles
            while c.cycles < end:
                nxt = min([t for t, _ in self.pending_tx] + [t for t, _ in self.rx_queue] + [end])
                old_run(max(1, int(nxt - c.cycles)), trace)
                self._service()
        d.run = run

    def _sbuf_write(self, cpu, v):
        self.pending_tx.append((cpu.cycles + BYTE_CYC, v))

    def _service(self):
        c = self.d.c
        now = c.cycles
        for item in [x for x in self.pending_tx if x[0] <= now]:
            self.pending_tx.remove(item)
            c.sfr[0x98] |= 0x02                 # TI
            self.to_tester.append(item[1])
            if self.self_echo:
                self.rx_queue.append((now, item[1]))
        for item in [x for x in self.rx_queue if x[0] <= now]:
            self.rx_queue.remove(item)
            if c.sfr[0x98] & 0x10:              # REN
                self.rx_sbuf = item[1]
                c.sfr[0x98] |= 0x01             # RI

    # ---- Schnittstelle wie SerialLink
    def set_lines(self, low, mode, invert):
        self.low = low

    def write(self, data):
        t = self.d.c.cycles
        for b in data:
            t += BYTE_CYC
            self.rx_queue.append((t, b))
            self.to_tester.append(b)            # Eigen-Echo des Kabels
        self.d.run(t - self.d.c.cycles)
        self.to_tester[:] = self.to_tester      # (Reihenfolge bleibt)

    def read(self, n, timeout):
        end = self.d.c.cycles + timeout * MC
        while len(self.to_tester) < n and self.d.c.cycles < end:
            self.d.run(200)
        out = bytes(self.to_tester[:n]); del self.to_tester[:n]
        return out

    def flush_input(self):
        self.to_tester.clear()

    def close(self):
        pass


def install_time(dme):
    fake = types.SimpleNamespace()
    fake.sleep = lambda s: dme.run(max(1, int(s * MC)))
    fake.monotonic = lambda: dme.c.cycles / MC
    fake.time = fake.monotonic
    m17diag.time = fake


class QuietLog:
    def raw(self, *a): pass
    def note(self, *a): pass


def tester(dme):
    link = KLine(dme)
    install_time(dme)
    return m17diag.M17(link, QuietLog())


if __name__ == '__main__':
    # Beispiel: python3 tools/emu/diagemu.py intern.bin eprom.bin 1500
    from m17emu import build_image
    img = build_image(sys.argv[1], sys.argv[2])
    rpm = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    d = DME(img)
    m = tester(d)                      # K-Leitung vor dem Start anschliessen
    d.run(1_000_000)
    if rpm:
        d.set_rpm(200); d.run(2_000_000); d.set_rpm(rpm); d.run(1_500_000)
    try:
        kw, ids = m.connect()
        print('Keywords', ' '.join('%02X' % k for k in kw))
        print('RAM 0x36..0x41:', m.read_mem('ram', 0x36, 12).hex(' '))
    except m17diag.DiagError as e:
        print('Keine Verbindung:', e)
