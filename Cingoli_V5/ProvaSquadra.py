#!/usr/bin/env python3
"""ProvaSquadra.py  -  [FIX 171] PROVA DELLA COMUNICAZIONE COL ROBOT COMPAGNO (SuperTeam).

Si usa in gara, appena conosciuto il compagno, PRIMA di provare i robot sul campo (il programma di gara deve essere
chiuso: usano le stesse porte). Non serve il robot montato: basta il Raspberry.

    cd ~/Cingoli_V4
    python3 ProvaSquadra.py                         (usa i valori di ViennaDataConf.py)
    python3 ProvaSquadra.py --ip 192.168.4.1        (IP del compagno: UDP e TCP vanno solo a lui)
    python3 ProvaSquadra.py --url "http://192.168.4.1/go?m={m}"   (il compagno vuole una richiesta web)
    python3 ProvaSquadra.py --mac 98:D3:31:F5:12:34 (Bluetooth: HC-05 del compagno, già associato)
    python3 ProvaSquadra.py --spike JusticeHub      ([FIX 176] LEGO SPIKE con Pybricks: nome dell'hub)
    python3 ProvaSquadra.py --modi udp,spike        ([FIX 176] solo questi canali; il BIOS la lancia così)

Poi si scrive una parola e Invio per mandarla (es. GO); quello che arriva si vede subito. "s" = stato, "q" = esci.
"""
import sys
import time

import ViennaSquadra

opz = {"squadra": True}
a = sys.argv[1:]
for chiave, nome in (("--ip", "squadra_compagno_ip"), ("--url", "squadra_compagno_url"), ("--mac", "squadra_bt_mac"),
                     ("--porta", "squadra_porta"), ("--http", "squadra_porta_http"), ("--bt", "squadra_bt_porta"),
                     ("--spike", "squadra_spike_nome"), ("--spike-mac", "squadra_spike_mac"),   # [FIX 176]
                     ("--nome", "squadra_nome")):
    if chiave in a:
        opz[nome] = a[a.index(chiave) + 1]
if "--modi" in a:                                   # [FIX 176] es. --modi udp,tcp,spike (dal BIOS)
    opz["squadra_modi"] = [m for m in a[a.index("--modi") + 1].split(",") if m]


def scrivi(testo):
    print("\r" + time.strftime("%H:%M:%S ") + testo + "\n> ", end="", flush=True)


S = ViennaSquadra.Squadra(annuncia=lambda t: scrivi(t.replace("Squadra: ", "")), **opz)
time.sleep(1.0)
print("\nRobot", S.nome, "- i miei IP:", ", ".join(ViennaSquadra.miei_ip()) or "nessuno (Wi-Fi spento?)")
for k, v in S.stato_modi.items():
    print(f"  {k}: {v}")
print(f"Il compagno ci può mandare una parola: UDP o TCP porta {S.porta}, oppure http://<IP>:{S.porta_http}/GO,")
print("oppure Bluetooth, oppure un LEGO SPIKE con Pybricks (spike_compagno.py). Scrivete una parola e Invio per mandarla. s = stato, q = esci.")
try:
    while True:
        r = input("> ").strip()
        if r.lower() == "q":
            break
        if r.lower() == "s":
            import json
            print(json.dumps(S.stato(), indent=1, ensure_ascii=False))
            continue
        if r:
            S.manda(r)
except (KeyboardInterrupt, EOFError):
    pass
print("\nCiao")
