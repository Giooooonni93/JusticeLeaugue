#!/usr/bin/env python3
"""ProvaSuoni.py  -  [FIX 170] prova della scheda audio Waveshare WM8960 e dei suoni del robot.

    cd ~/Cingoli_V3
    python3 ProvaSuoni.py            (elenca le schede audio e suona tutti i suoni, uno alla volta)
    python3 ProvaSuoni.py arena      (solo il suono "arena")

Se non si sente niente: vedi LEGGIMI_CINGOLI.md, "La scheda audio".
"""
import subprocess
import sys
import time

import ViennaDataConf as RwdConf
import ViennaSuoni

print("Schede audio (aplay -l):")
try:
    print(subprocess.run(["aplay", "-l"], capture_output=True, text=True, timeout=5).stdout or "  nessuna")
except Exception as e:
    print("  aplay non funziona:", e, "-> sudo apt install alsa-utils")
print(f"SUONI = {getattr(RwdConf, 'SUONI', True)}, SUONI_DISPOSITIVO = '{getattr(RwdConf, 'SUONI_DISPOSITIVO', '')}', "
      f"SUONI_VOLUME = {getattr(RwdConf, 'SUONI_VOLUME', 60)}")
s = ViennaSuoni.Suoni_robot()
if not s.attivo:
    print("I suoni sono SPENTI o aplay manca: niente da provare")
    sys.exit(1)
nomi = sys.argv[1:] or list(ViennaSuoni.MELODIE)
for nome in nomi:
    print("  suono:", nome, "(file", s.file.get(nome), ")")
    s.suona(nome)
    time.sleep(1.6)
time.sleep(1.0)
print("Fatto. Si sentono tutte e due le casse?")
