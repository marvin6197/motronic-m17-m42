"""Kleiner 8051-Kern (SAB 80C515-Varianten-Hooks) fuer die virtuelle DME.
Nur fuer eigene Dumps, laeuft komplett offline."""

PAR = bytes(bin(i).count('1') & 1 for i in range(256))

# Maschinenzyklen je Opcode
CYC = bytearray([1]*256)
for op in (0x02,0x12,0x22,0x32,0x40,0x50,0x60,0x70,0x80,0x73,0x83,0x93,0x85,0x86,0x87,
           0x90,0xB0,0xA0,0x82,0x72,0x92,0xA3,0xA6,0xA7,0xC0,0xD0,0xD5,0xE0,0xE2,0xE3,
           0xF0,0xF2,0xF3,0x10,0x20,0x30,0x43,0x53,0x63,0x75):
    CYC[op] = 2
for op in range(0x88,0x90): CYC[op] = 2
for op in range(0xA8,0xB0): CYC[op] = 2
for op in range(0xB4,0xC0): CYC[op] = 2
for op in range(0xD8,0xE0): CYC[op] = 2
for op in range(0x01,0x100,0x10): CYC[op] = 2   # AJMP
for op in range(0x11,0x100,0x10): CYC[op] = 2   # ACALL
CYC[0xA4] = 4; CYC[0xC4] = 1; CYC[0x84] = 4

# Interrupt-Quellen 80C515: (Vektor, Flag-SFR, Flag-Bit, Enable-SFR, Enable-Bit, Gruppe, hw_clear)
IRQS = [
    (0x03, 0x88, 1, 0xA8, 0, 0, True),   # IE0
    (0x43, 0xC0, 0, 0xB8, 0, 0, False),  # IADC
    (0x0B, 0x88, 5, 0xA8, 1, 1, True),   # TF0
    (0x4B, 0xC0, 1, 0xB8, 1, 1, True),   # IEX2
    (0x13, 0x88, 3, 0xA8, 2, 2, True),   # IE1
    (0x53, 0xC0, 2, 0xB8, 2, 2, True),   # IEX3
    (0x1B, 0x88, 7, 0xA8, 3, 3, True),   # TF1
    (0x5B, 0xC0, 3, 0xB8, 3, 3, True),   # IEX4
    (0x23, 0x98, 0, 0xA8, 4, 4, False),  # RI
    (0x23, 0x98, 1, 0xA8, 4, 4, False),  # TI
    (0x63, 0xC0, 4, 0xB8, 4, 4, True),   # IEX5
    (0x2B, 0xC0, 6, 0xA8, 5, 5, False),  # TF2
    (0x2B, 0xC0, 7, 0xA8, 5, 5, False),  # EXF2
    (0x6B, 0xC0, 5, 0xB8, 5, 5, True),   # IEX6
]


class CPU:
    def __init__(self, code):
        assert len(code) == 0x10000
        self.code = code
        self.iram = bytearray(256)
        self.sfr = bytearray(256)
        self.pc = 0
        self.cycles = 0
        self.sfr[0x81] = 7
        for p in (0x80, 0x90, 0xA0, 0xB0, 0xE8, 0xF8):
            self.sfr[p] = 0xFF
        self.rd_hook = {}      # sfr -> fn(cpu) -> wert (nur bei normalem Lesen)
        self.wr_hook = {}      # sfr -> fn(cpu, wert)
        self.xrd = lambda a: 0xFF
        self.xwr = lambda a, v: None
        self.isr_levels = []   # aktive Interrupt-Ebenen
        self.t2frac = 0
        self.after_reti = False
        self.irq_log = None
        self.ops = [None]*256
        self._build()

    # ---------- Speicherzugriff
    def rd(self, a):
        if a < 0x80:
            return self.iram[a]
        h = self.rd_hook.get(a)
        if h:
            return h(self)
        if a == 0xD0:
            s = self.sfr
            return (s[0xD0] & 0xFE) | PAR[s[0xE0]]
        return self.sfr[a]

    def rd_latch(self, a):
        if a < 0x80:
            return self.iram[a]
        if a == 0xD0:
            return (self.sfr[0xD0] & 0xFE) | PAR[self.sfr[0xE0]]
        return self.sfr[a]

    def wr(self, a, v):
        if a < 0x80:
            self.iram[a] = v
            return
        self.sfr[a] = v
        h = self.wr_hook.get(a)
        if h:
            h(self, v)

    def bit_addr(self, b):
        if b < 0x80:
            return 0x20 + (b >> 3), 1 << (b & 7)
        return b & 0xF8, 1 << (b & 7)

    def rbit(self, b):
        a, m = self.bit_addr(b)
        return 1 if self.rd(a) & m else 0

    def wbit(self, b, val):
        a, m = self.bit_addr(b)
        v = self.rd_latch(a)
        v = (v | m) if val else (v & ~m & 0xFF)
        self.wr(a, v)

    def rn(self, n):
        return self.iram[(self.sfr[0xD0] & 0x18) + n]

    def set_rn(self, n, v):
        self.iram[(self.sfr[0xD0] & 0x18) + n] = v

    @property
    def cy(self):
        return self.sfr[0xD0] >> 7

    def set_cy(self, c):
        if c:
            self.sfr[0xD0] |= 0x80
        else:
            self.sfr[0xD0] &= 0x7F

    def push(self, v):
        sp = (self.sfr[0x81] + 1) & 0xFF
        self.sfr[0x81] = sp
        self.iram[sp] = v

    def pop(self):
        sp = self.sfr[0x81]
        v = self.iram[sp]
        self.sfr[0x81] = (sp - 1) & 0xFF
        return v

    def dptr(self):
        return (self.sfr[0x83] << 8) | self.sfr[0x82]

    def fetch(self):
        v = self.code[self.pc]
        self.pc = (self.pc + 1) & 0xFFFF
        return v

    def rel(self):
        r = self.fetch()
        return r - 256 if r > 127 else r

    # ---------- Arithmetik
    def add(self, b, c):
        a = self.sfr[0xE0]
        r = a + b + c
        psw = self.sfr[0xD0] & 0x3B
        if r > 255: psw |= 0x80
        if (a & 15) + (b & 15) + c > 15: psw |= 0x40
        if ((a ^ r) & (b ^ r) & 0x80): psw |= 0x04
        self.sfr[0xD0] = psw
        self.sfr[0xE0] = r & 0xFF

    def subb(self, b):
        a = self.sfr[0xE0]
        c = self.cy
        r = a - b - c
        psw = self.sfr[0xD0] & 0x3B
        if r < 0: psw |= 0x80
        if (a & 15) - (b & 15) - c < 0: psw |= 0x40
        if ((a ^ b) & (a ^ r) & 0x80): psw |= 0x04
        self.sfr[0xD0] = psw
        self.sfr[0xE0] = r & 0xFF

    # ---------- Ausfuehren
    def step(self):
        op = self.fetch()
        self.ops[op](op)
        c = CYC[op]
        self.cycles += c
        self.tick(c)
        if self.sfr[0xA8] & 0x80:
            self.check_irq()
        return c

    def tick(self, c):
        s = self.sfr
        tcon = s[0x88]
        if tcon & 0x10:   # TR0, Modus 1
            v = ((s[0x8C] << 8) | s[0x8A]) + c
            if v > 0xFFFF:
                s[0x88] |= 0x20
                v &= 0xFFFF
            s[0x8C] = v >> 8; s[0x8A] = v & 0xFF
        if tcon & 0x40:   # TR1, Modus 1
            v = ((s[0x8D] << 8) | s[0x8B]) + c
            if v > 0xFFFF:
                s[0x88] |= 0x80
                v &= 0xFFFF
            s[0x8D] = v >> 8; s[0x8B] = v & 0xFF
        t2con = s[0xC8]
        if t2con & 3 == 1:   # Timer-Funktion
            if t2con & 0x80:
                self.t2frac += c
                inc = self.t2frac >> 1
                self.t2frac &= 1
            else:
                inc = c
            if inc:
                old = (s[0xCD] << 8) | s[0xCC]
                v = old + inc
                if v > 0xFFFF:
                    s[0xC0] |= 0x40
                    v &= 0xFFFF
                    if t2con & 0x10:   # Reload-Modus 0
                        v = (s[0xCB] << 8) | s[0xCA]
                s[0xCD] = v >> 8; s[0xCC] = v & 0xFF
                self.t2_moved(old, v)

    def t2_moved(self, old, new):
        pass

    def check_irq(self):
        s = self.sfr
        cur = self.isr_levels[-1] if self.isr_levels else -1
        best = None
        for vec, fs, fb, es, eb, grp, hw in IRQS:
            if not (s[fs] >> fb) & 1:
                continue
            if not (s[es] >> eb) & 1:
                continue
            lvl = ((s[0xB9] >> grp) & 1) * 2 + ((s[0xA9] >> grp) & 1)
            if lvl > cur and (best is None or lvl > best[0]):
                best = (lvl, vec, fs, fb, hw)
        if best:
            lvl, vec, fs, fb, hw = best
            if hw:
                s[fs] &= ~(1 << fb) & 0xFF
            self.push(self.pc & 0xFF); self.push(self.pc >> 8)
            self.isr_levels.append(lvl)
            if self.irq_log is not None:
                self.irq_log[vec] = self.irq_log.get(vec, 0) + 1
            self.pc = vec
            self.cycles += 2
            self.tick(2)

    # ---------- Opcode-Tabelle
    def _build(self):
        o = self.ops
        for i in range(256):
            o[i] = self._undef
        S = self.sfr

        def nop(op): pass
        o[0x00] = nop

        def ajmp(op):
            lo = self.fetch()
            self.pc = (self.pc & 0xF800) | ((op & 0xE0) << 3) | lo
        def acall(op):
            lo = self.fetch()
            self.push(self.pc & 0xFF); self.push(self.pc >> 8)
            self.pc = (self.pc & 0xF800) | ((op & 0xE0) << 3) | lo
        for i in range(0x01, 0x100, 0x20): o[i] = ajmp
        for i in range(0x11, 0x100, 0x20): o[i] = acall

        def ljmp(op):
            h = self.fetch(); l = self.fetch(); self.pc = (h << 8) | l
        o[0x02] = ljmp
        def lcall(op):
            h = self.fetch(); l = self.fetch()
            self.push(self.pc & 0xFF); self.push(self.pc >> 8)
            self.pc = (h << 8) | l
        o[0x12] = lcall
        def ret(op):
            h = self.pop(); l = self.pop(); self.pc = (h << 8) | l
        o[0x22] = ret
        def reti(op):
            ret(op)
            if self.isr_levels: self.isr_levels.pop()
        o[0x32] = reti

        def rr(op): a = S[0xE0]; S[0xE0] = ((a >> 1) | (a << 7)) & 0xFF
        def rl(op): a = S[0xE0]; S[0xE0] = ((a << 1) | (a >> 7)) & 0xFF
        def rrc(op):
            a = S[0xE0]; c = self.cy; self.set_cy(a & 1); S[0xE0] = (a >> 1) | (c << 7)
        def rlc(op):
            a = S[0xE0]; c = self.cy; self.set_cy(a & 0x80); S[0xE0] = ((a << 1) | c) & 0xFF
        o[0x03] = rr; o[0x23] = rl; o[0x13] = rrc; o[0x33] = rlc

        def inc_a(op): S[0xE0] = (S[0xE0] + 1) & 0xFF
        def dec_a(op): S[0xE0] = (S[0xE0] - 1) & 0xFF
        def inc_d(op): a = self.fetch(); self.wr(a, (self.rd_latch(a) + 1) & 0xFF)
        def dec_d(op): a = self.fetch(); self.wr(a, (self.rd_latch(a) - 1) & 0xFF)
        def inc_i(op): r = self.rn(op & 1); self.iram[r] = (self.iram[r] + 1) & 0xFF
        def dec_i(op): r = self.rn(op & 1); self.iram[r] = (self.iram[r] - 1) & 0xFF
        def inc_r(op): self.set_rn(op & 7, (self.rn(op & 7) + 1) & 0xFF)
        def dec_r(op): self.set_rn(op & 7, (self.rn(op & 7) - 1) & 0xFF)
        o[0x04] = inc_a; o[0x14] = dec_a; o[0x05] = inc_d; o[0x15] = dec_d
        o[0x06] = o[0x07] = inc_i; o[0x16] = o[0x17] = dec_i
        for i in range(8): o[0x08 + i] = inc_r; o[0x18 + i] = dec_r

        def src(op):
            lo = op & 0x0F
            if lo == 4: return self.fetch()
            if lo == 5: return self.rd(self.fetch())
            if lo in (6, 7): return self.iram[self.rn(op & 1)]
            return self.rn(op & 7)

        def add_(op): self.add(src(op), 0)
        def addc(op): self.add(src(op), self.cy)
        def subb(op): self.subb(src(op))
        def orl(op): S[0xE0] |= src(op)
        def anl(op): S[0xE0] &= src(op)
        def xrl(op): S[0xE0] ^= src(op)
        def mov_a(op): S[0xE0] = src(op)
        for i in range(4, 16):
            o[0x20 + i] = add_; o[0x30 + i] = addc; o[0x90 + i] = subb
            o[0x40 + i] = orl; o[0x50 + i] = anl; o[0x60 + i] = xrl
        for i in range(5, 16): o[0xE0 + i] = mov_a
        def mov_a_imm(op): S[0xE0] = self.fetch()
        o[0x74] = mov_a_imm

        def logic_dir_a(f):
            def g(op):
                a = self.fetch(); self.wr(a, f(self.rd_latch(a), S[0xE0]))
            return g
        def logic_dir_imm(f):
            def g(op):
                a = self.fetch(); d = self.fetch(); self.wr(a, f(self.rd_latch(a), d))
            return g
        o[0x42] = logic_dir_a(lambda x, y: x | y); o[0x43] = logic_dir_imm(lambda x, y: x | y)
        o[0x52] = logic_dir_a(lambda x, y: x & y); o[0x53] = logic_dir_imm(lambda x, y: x & y)
        o[0x62] = logic_dir_a(lambda x, y: x ^ y); o[0x63] = logic_dir_imm(lambda x, y: x ^ y)

        def jmp_if(cond):
            def g(op):
                r = self.rel()
                if cond(): self.pc = (self.pc + r) & 0xFFFF
            return g
        o[0x40] = jmp_if(lambda: self.cy); o[0x50] = jmp_if(lambda: not self.cy)
        o[0x60] = jmp_if(lambda: S[0xE0] == 0); o[0x70] = jmp_if(lambda: S[0xE0] != 0)
        o[0x80] = jmp_if(lambda: True)

        def jbc(op):
            b = self.fetch(); r = self.rel()
            a, m = self.bit_addr(b)
            v = self.rd_latch(a)
            if v & m:
                self.wr(a, v & ~m & 0xFF); self.pc = (self.pc + r) & 0xFFFF
        def jb(op):
            b = self.fetch(); r = self.rel()
            if self.rbit(b): self.pc = (self.pc + r) & 0xFFFF
        def jnb(op):
            b = self.fetch(); r = self.rel()
            if not self.rbit(b): self.pc = (self.pc + r) & 0xFFFF
        o[0x10] = jbc; o[0x20] = jb; o[0x30] = jnb

        def orl_c(op): b = self.fetch(); self.set_cy(self.cy | self.rbit(b))
        def anl_c(op): b = self.fetch(); self.set_cy(self.cy & self.rbit(b))
        def orl_cn(op): b = self.fetch(); self.set_cy(self.cy | (1 - self.rbit(b)))
        def anl_cn(op): b = self.fetch(); self.set_cy(self.cy & (1 - self.rbit(b)))
        def mov_bc(op): b = self.fetch(); self.wbit(b, self.cy)
        def mov_cb(op): b = self.fetch(); self.set_cy(self.rbit(b))
        def cpl_b(op):
            b = self.fetch(); a, m = self.bit_addr(b); self.wr(a, self.rd_latch(a) ^ m)
        def clr_b(op): b = self.fetch(); self.wbit(b, 0)
        def setb_b(op): b = self.fetch(); self.wbit(b, 1)
        o[0x72] = orl_c; o[0x82] = anl_c; o[0xA0] = orl_cn; o[0xB0] = anl_cn
        o[0x92] = mov_bc; o[0xA2] = mov_cb; o[0xB2] = cpl_b; o[0xC2] = clr_b; o[0xD2] = setb_b
        o[0xB3] = lambda op: self.set_cy(1 - self.cy)
        o[0xC3] = lambda op: self.set_cy(0)
        o[0xD3] = lambda op: self.set_cy(1)

        def jmp_adptr(op): self.pc = (S[0xE0] + self.dptr()) & 0xFFFF
        o[0x73] = jmp_adptr
        def mov_d_imm(op): a = self.fetch(); self.wr(a, self.fetch())
        o[0x75] = mov_d_imm
        def mov_i_imm(op): self.iram[self.rn(op & 1)] = self.fetch()
        o[0x76] = o[0x77] = mov_i_imm
        def mov_r_imm(op): self.set_rn(op & 7, self.fetch())
        for i in range(8): o[0x78 + i] = mov_r_imm

        def movc_pc(op): S[0xE0] = self.code[(S[0xE0] + self.pc) & 0xFFFF]
        def movc_dptr(op): S[0xE0] = self.code[(S[0xE0] + self.dptr()) & 0xFFFF]
        o[0x83] = movc_pc; o[0x93] = movc_dptr

        def div(op):
            a, b = S[0xE0], S[0xF0]
            psw = S[0xD0] & 0x7B
            if b == 0:
                psw |= 0x04
            else:
                S[0xE0], S[0xF0] = a // b, a % b
            S[0xD0] = psw
        def mul(op):
            r = S[0xE0] * S[0xF0]
            S[0xE0] = r & 0xFF; S[0xF0] = r >> 8
            S[0xD0] = (S[0xD0] & 0x7B) | (0x04 if r > 255 else 0)
        o[0x84] = div; o[0xA4] = mul

        def mov_dd(op):
            s_ = self.fetch(); d = self.fetch(); self.wr(d, self.rd(s_))
        o[0x85] = mov_dd
        def mov_d_i(op): a = self.fetch(); self.wr(a, self.iram[self.rn(op & 1)])
        o[0x86] = o[0x87] = mov_d_i
        def mov_d_r(op): a = self.fetch(); self.wr(a, self.rn(op & 7))
        for i in range(8): o[0x88 + i] = mov_d_r
        def mov_dptr(op): S[0x83] = self.fetch(); S[0x82] = self.fetch()
        o[0x90] = mov_dptr
        def inc_dptr(op):
            v = (self.dptr() + 1) & 0xFFFF; S[0x83] = v >> 8; S[0x82] = v & 0xFF
        o[0xA3] = inc_dptr
        def mov_i_d(op): self.iram[self.rn(op & 1)] = self.rd(self.fetch())
        o[0xA6] = o[0xA7] = mov_i_d
        def mov_r_d(op): self.set_rn(op & 7, self.rd(self.fetch()))
        for i in range(8): o[0xA8 + i] = mov_r_d

        def cjne(op):
            lo = op & 0x0F
            if lo == 4: x = S[0xE0]; y = self.fetch()
            elif lo == 5: x = S[0xE0]; y = self.rd(self.fetch())
            elif lo in (6, 7): x = self.iram[self.rn(op & 1)]; y = self.fetch()
            else: x = self.rn(op & 7); y = self.fetch()
            r = self.rel()
            self.set_cy(x < y)
            if x != y: self.pc = (self.pc + r) & 0xFFFF
        for i in range(0xB4, 0xC0): o[i] = cjne

        def push(op): self.push(self.rd(self.fetch()))
        def pop(op): a = self.fetch(); self.wr(a, self.pop())
        o[0xC0] = push; o[0xD0] = pop

        def swap(op): a = S[0xE0]; S[0xE0] = ((a << 4) | (a >> 4)) & 0xFF
        o[0xC4] = swap
        def xch_d(op):
            a = self.fetch(); v = self.rd_latch(a); self.wr(a, S[0xE0]); S[0xE0] = v
        o[0xC5] = xch_d
        def xch_i(op):
            r = self.rn(op & 1); v = self.iram[r]; self.iram[r] = S[0xE0]; S[0xE0] = v
        o[0xC6] = o[0xC7] = xch_i
        def xch_r(op):
            n = op & 7; v = self.rn(n); self.set_rn(n, S[0xE0]); S[0xE0] = v
        for i in range(8): o[0xC8 + i] = xch_r
        def xchd(op):
            r = self.rn(op & 1); v = self.iram[r]; a = S[0xE0]
            self.iram[r] = (v & 0xF0) | (a & 0x0F); S[0xE0] = (a & 0xF0) | (v & 0x0F)
        o[0xD6] = o[0xD7] = xchd

        def da(op):
            a = S[0xE0]; c = self.cy
            if (a & 0x0F) > 9 or (S[0xD0] & 0x40):
                a += 6
                if a > 255: c = 1
            if ((a >> 4) & 0x1F) > 9 or c:
                a += 0x60
                if a > 255: c = 1
            S[0xE0] = a & 0xFF; self.set_cy(c)
        o[0xD4] = da

        def djnz_d(op):
            a = self.fetch(); r = self.rel()
            v = (self.rd_latch(a) - 1) & 0xFF; self.wr(a, v)
            if v: self.pc = (self.pc + r) & 0xFFFF
        o[0xD5] = djnz_d
        def djnz_r(op):
            n = op & 7; r = self.rel()
            v = (self.rn(n) - 1) & 0xFF; self.set_rn(n, v)
            if v: self.pc = (self.pc + r) & 0xFFFF
        for i in range(8): o[0xD8 + i] = djnz_r

        def movx_a_dptr(op): S[0xE0] = self.xrd(self.dptr())
        def movx_a_ri(op): S[0xE0] = self.xrd((S[0xA0] << 8) | self.rn(op & 1))
        def movx_dptr_a(op): self.xwr(self.dptr(), S[0xE0])
        def movx_ri_a(op): self.xwr((S[0xA0] << 8) | self.rn(op & 1), S[0xE0])
        o[0xE0] = movx_a_dptr; o[0xE2] = o[0xE3] = movx_a_ri
        o[0xF0] = movx_dptr_a; o[0xF2] = o[0xF3] = movx_ri_a

        o[0xE4] = lambda op: S.__setitem__(0xE0, 0)
        o[0xF4] = lambda op: S.__setitem__(0xE0, S[0xE0] ^ 0xFF)
        def mov_d_a(op): self.wr(self.fetch(), S[0xE0])
        o[0xF5] = mov_d_a
        def mov_i_a(op): self.iram[self.rn(op & 1)] = S[0xE0]
        o[0xF6] = o[0xF7] = mov_i_a
        def mov_r_a(op): self.set_rn(op & 7, S[0xE0])
        for i in range(8): o[0xF8 + i] = mov_r_a

    def _undef(self, op):
        raise RuntimeError(f"unbekannter Opcode {op:02X} bei {self.pc-1:04X}")
