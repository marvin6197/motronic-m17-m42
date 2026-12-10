"""Virtuelle DME Motronic 1.7: 8051-Kern + 80C515-Peripherie + simulierter Motor.
Braucht eigene Abbilder: internen ROM (8 KB, per Diagnose-Befehl 03 lesbar) und EPROM (32 KB).
Laeuft komplett offline; es wird nichts an eine echte DME gesendet."""
import sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from cpu8051 import CPU

def build_image(intern, eprom):
    """64-KB-CODE-Raum: interner ROM 0x0000-0x1FFF, EPROM 0x2000-0x7FFF, EPROM gespiegelt ab 0x8000."""
    i = open(intern, 'rb').read(); e = open(eprom, 'rb').read()
    if len(i) != 0x2000 or len(e) != 0x8000:
        raise SystemExit('interner ROM muss 8192 Byte, EPROM 32768 Byte gross sein')
    return bytearray(i + e[0x2000:] + e)


MC = 1_000_000            # Maschinenzyklen pro Sekunde (12 MHz / 12)
CC_REGS = [(0xCA, 0xCB, 0), (0xC2, 0xC3, 2), (0xC4, 0xC5, 4), (0xC6, 0xC7, 6)]  # CRC, CC1..CC3
CMP_IRQ = [0x04, 0x08, 0x10, 0x20]   # IRCON: IEX3, IEX4, IEX5, IEX6


class DME:
    def __init__(self, image, adc=None):
        code = bytearray(image) if isinstance(image, (bytes, bytearray)) else bytearray(open(image, 'rb').read())
        self.c = c = CPU(code)
        self.xram = bytearray(0x400)
        self.per_out = {}
        self.per_in = {}
        self.per_log = []
        self.log_per = False
        self.adc = adc or [120, 192, 185, 65, 254, 100, 0, 1]
        c.xrd = self.xrd
        c.xwr = self.xwr
        c.wr_hook[0xDA] = self.adc_start
        c.wr_hook[0x90] = self.p1_write
        c.t2_moved = self.t2_moved
        for i, (lo, hi, sh) in enumerate(CC_REGS):
            c.wr_hook[lo] = self._cc_low_write(i)
        self.p1pin = 0xFF            # tatsaechliche Pegel an P1
        self.out_log = []            # (zyklus, bit, pegel)
        self.crank_on = False
        self.level = 1
        self.tooth = 0
        self.rev = 0
        self.ref_times = []          # Zeitpunkt der 1. fallenden Flanke nach der Luecke
        self.irq_log = c.irq_log = {}

    # ---------- Speicher/Peripherie
    def xrd(self, a):
        if a < 0x400:
            return self.xram[a]
        return self.per_in.get(a, 0x00)

    def xwr(self, a, v):
        if a < 0x400:
            self.xram[a] = v
            return
        self.per_out[a] = v
        if self.log_per:
            self.per_log.append((self.c.cycles, a, v))

    def adc_start(self, cpu, v):
        s = cpu.sfr
        s[0xD9] = self.adc[s[0xD8] & 7]
        s[0xC0] |= 1

    def _mode(self, i):
        return (self.c.sfr[0xC1] >> CC_REGS[i][2]) & 3

    def p1_write(self, cpu, v):
        # Pins im Compare-Modus (CC1..CC3 an P1.1..P1.3, Modus 1) folgen erst beim Treffer
        keep = 0
        for i in (1, 2, 3):
            if self._mode(i) == 2:
                keep |= 1 << i
        new = (v & ~keep) | (self.p1pin & keep)
        self._set_pins(new & 0xFF)

    def _set_pins(self, new):
        ch = new ^ self.p1pin
        if ch:
            for b in range(8):
                if ch >> b & 1:
                    self.out_log.append((self.c.cycles, b, (new >> b) & 1))
            self.p1pin = new

    def _cc_low_write(self, i):
        def h(cpu, v):
            if self._mode(i) == 3:      # Capture beim Schreiben
                s = cpu.sfr
                lo, hi, _ = CC_REGS[i]
                s[lo] = s[0xCC]; s[hi] = s[0xCD]
        return h

    def t2_moved(self, old, new):
        s = self.c.sfr
        ccen = s[0xC1]
        if not ccen & 0xAA:
            return
        for i, (lo, hi, sh) in enumerate(CC_REGS):
            if (ccen >> sh) & 3 != 2:
                continue
            cmp_ = (s[hi] << 8) | s[lo]
            hit = (old < cmp_ <= new) if new >= old else (cmp_ > old or cmp_ <= new)
            if hit:
                s[0xC0] |= CMP_IRQ[i]
                if i:
                    m = 1 << i
                    self._set_pins((self.p1pin & ~m) | (s[0x90] & m))

    # ---------- Kurbelwelle (Rechtecksignal, fallende Flanke = Zahnanfang)
    def _pin_edge(self, level):
        s = self.c.sfr
        self.level = level
        want = 1 if s[0xC8] & 0x40 else 0         # I3FR: 1 = steigend
        if level == want:
            s[0xC0] |= 0x04
            if s[0xC1] & 3 == 1:
                s[0xCA] = s[0xCC]; s[0xCB] = s[0xCD]

    def set_rpm(self, rpm, teeth=60, missing=2):
        self.rpm = rpm
        self.teeth, self.missing = teeth, missing
        self.tooth_cyc = MC * 60 / rpm / teeth
        if not self.crank_on:
            self.crank_on = True
            self.tooth = 0
            self.next_fall = self.c.cycles + self.tooth_cyc
            self.next_rise = None

    def stop_engine(self):
        self.crank_on = False

    def angle(self):
        """Kurbelwinkel in Grad seit der ersten fallenden Flanke nach der Luecke."""
        if not self.crank_on:
            return None
        frac = 1 - (self.next_fall - self.c.cycles) / self.tooth_cyc
        gap = (self.missing + 1) if self.tooth == 0 else 1
        if gap > 1:
            frac = (gap - (self.next_fall - self.c.cycles) / self.tooth_cyc)
            return ((self.teeth - self.missing - 1) + frac) * 6 % 360
        return ((self.tooth - 1) + frac) * 6 % 360

    def run(self, cycles, trace=None):
        c = self.c
        end = c.cycles + cycles
        step = c.step
        while c.cycles < end:
            if self.crank_on:
                if self.next_rise is not None and c.cycles >= self.next_rise:
                    self._pin_edge(1)
                    self.next_rise = None
                if c.cycles >= self.next_fall:
                    self._pin_edge(0)
                    if trace: trace(self)
                    self.next_rise = self.next_fall + self.tooth_cyc / 2
                    self.tooth = (self.tooth + 1) % (self.teeth - self.missing)
                    if self.tooth == 0:
                        self.rev += 1
                        self.ref_times.append(self.next_fall + (self.missing + 1) * self.tooth_cyc)
                    gap = self.missing + 1 if self.tooth == 0 else 1
                    self.next_fall += gap * self.tooth_cyc
            step()
