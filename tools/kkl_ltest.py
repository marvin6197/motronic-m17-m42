#!/usr/bin/env python3
"""KKL-Adapter: herausfinden, womit die L-Leitung (OBD-Pin 15) geschaltet wird.

Ohne DME benutzen. Netzteil an (rund Pin 14 = +12 V, Pin 19 = Masse),
Multimeter: schwarz an rund Pin 19, rot an rund Pin 15 (L) messen.
Jede Einstellung wird 30 s gehalten; Spannung an Pin 15 notieren.
"""
import sys
import time

import serial

if len(sys.argv) < 2:
    sys.exit("Benutzung: kkl_ltest.py /dev/cu.usbserial-XXXX")
PORT = sys.argv[1]
HOLD = 30

STATES = [
    ("A", "RTS aus, DTR aus", dict(rts=False, dtr=False, brk=False)),
    ("B", "RTS an,  DTR aus", dict(rts=True, dtr=False, brk=False)),
    ("C", "RTS aus, DTR an ", dict(rts=False, dtr=True, brk=False)),
    ("D", "RTS an,  DTR an ", dict(rts=True, dtr=True, brk=False)),
    ("E", "K-Leitung auf Masse (Break), RTS/DTR aus", dict(rts=False, dtr=False, brk=True)),
]

s = serial.Serial()
s.port = PORT
s.baudrate = 9600
s.rts = False
s.dtr = False
s.open()
print(f"Adapter {PORT} geoeffnet.\nRot an Pin 15 (L) halten, Spannung je Einstellung notieren.\n")
try:
    input("Netzteil an, Messspitzen bereit? Dann Enter druecken ... ")
    for name, text, st in STATES:
        s.break_condition = False
        s.rts = st["rts"]
        s.dtr = st["dtr"]
        s.break_condition = st["brk"]
        for left in range(HOLD, 0, -1):
            print(f"\r  Einstellung {name}: {text}  -> jetzt Pin 15 messen ... noch {left:2d} s ", end="", flush=True)
            time.sleep(1)
        print()
finally:
    s.break_condition = False
    s.rts = False
    s.dtr = False
    s.close()
print("\nFertig. Bitte die Spannungen fuer A bis E an Claude schicken.")
