#!/usr/bin/env python3
"""TaraCuoppo.py  -  [FIX 167] TARATURA DEL CUOPPO (cilindro con gli elastici) E DEL SUO LASER.

Il cuoppo è mosso dal servo del braccio. Qui si trovano i suoi angoli e le letture del laser che ha dentro, con e
senza pallina. Si salva in ~/taratura_cingoli/cuoppo.json (il programma di gara lo legge all'accensione).

COME SI USA (sul Raspberry, programma di gara chiuso):
    cd ~/Cingoli_V1
    python3 TaraCuoppo.py

Comandi (si scrive e Invio):
    +  -  ++  --        muovono il cuoppo di 1 o di 5 gradi;  un numero (es. 120) = vai a quell'angolo
    su                  questo angolo è "cuoppo alzato" (si gira, porta la pallina)
    giu                 questo angolo è "cuoppo giù sulla pallina"
    meta                questo angolo è "a metà" (davanti alla pallina, prima di scendere)
    scarico             questo angolo è "girato all'indietro" (la pallina esce)
    prova               fa tutto il giro: su, metà, giù, su, scarico, su (piano, come in gara)
    l                   laser del cuoppo in diretta per 10 s
    p                   misura il laser SENZA e CON la pallina e calcola le soglie
    pl                  [FIX 168] laser ANTERIORE con la pallina proprio sotto il cuoppo (per la presa)
    mostra              mostra i valori
    w                   salva
    q                   esci
"""
import json
import os
import time
from datetime import datetime

import ViennaDataConf as RwdConf
from ViennaClsRobot import Robot

CARTELLA = os.path.expanduser(getattr(RwdConf, "TARATURA_CARTELLA", "~/taratura_cingoli"))
FILE = os.path.join(CARTELLA, "cuoppo.json")


def leggi():
    try:
        with open(FILE) as f:
            return json.load(f)
    except Exception:
        return {}


def salva(dati):
    os.makedirs(CARTELLA, exist_ok=True)
    dati["data"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    with open(FILE, "w") as f:
        json.dump(dati, f, indent=1)
    print(f"Salvato in {FILE}")


def media_laser(rob, secondi=1.5):
    valori = []
    t0 = time.time()
    while time.time() - t0 < secondi:
        mm = rob._last_cuoppo
        if mm > 0:
            valori.append(mm / 10.0)
        time.sleep(0.05)
    if not valori:
        return None, None, None
    return sum(valori) / len(valori), min(valori), max(valori)


def main():
    rob = Robot()
    rob.Stop()
    dati = leggi()
    val = {"su": dati.get("cuoppo_su", RwdConf.CUOPPO_SU), "giu": dati.get("cuoppo_giu", RwdConf.CUOPPO_GIU),
           "meta": dati.get("presa_meta", RwdConf.PRESA_META),
           "scarico": dati.get("cuoppo_scarico", RwdConf.CUOPPO_SCARICO)}
    chiavi = {"su": "cuoppo_su", "giu": "cuoppo_giu", "meta": "presa_meta", "scarico": "cuoppo_scarico"}
    ang = int(val["su"])
    rob.Cuoppo(ang)
    print(__doc__.split("Comandi (")[1].split('"""')[0])
    print("ATTENZIONE: andate piano verso i bordi (0 e 180): se il servo forza e ronza, tornate indietro.")
    try:
        while True:
            c = input(f"\nCuoppo a {ang} gradi, laser {rob.LaserCuoppo()} cm > ").strip().lower()
            passi = {"+": 1, "-": -1, "++": 5, "--": -5}
            if c in passi:
                ang = max(0, min(180, ang + passi[c]))
                rob.Cuoppo(ang)
            elif c.isdigit():
                nuovo = max(0, min(180, int(c)))
                rob.MuoviCuoppo(nuovo, da=ang)
                ang = nuovo
            elif c in chiavi:
                val[c] = ang
                dati[chiavi[c]] = ang
                print(f"{c} = {ang}")
            elif c == "prova":
                for nome in ("su", "meta", "giu", "su", "scarico", "su"):
                    print(f"  -> {nome} ({val[nome]})")
                    rob.MuoviCuoppo(int(val[nome]), da=ang)
                    ang = int(val[nome])
                    time.sleep(0.5)
            elif c == "l":
                t0 = time.time()
                while time.time() - t0 < 10:
                    print(f"\r  laser del cuoppo: {rob.LaserCuoppo():5.1f} cm   pallina: {rob.PallinaNelCuoppo()}   ",
                          end="", flush=True)
                    time.sleep(0.1)
                print()
            elif c == "p":
                rob.MuoviCuoppo(int(val["su"]), da=ang)
                ang = int(val["su"])
                input("Cuoppo VUOTO, alzato. Invio...")
                vuoto = media_laser(rob)
                print(f"  vuoto: media {vuoto[0]} cm (min {vuoto[1]}, max {vuoto[2]})")
                input("Mettete una pallina nel cuoppo (tra gli elastici). Invio...")
                pieno = media_laser(rob)
                print(f"  con la pallina: media {pieno[0]} cm (min {pieno[1]}, max {pieno[2]})")
                input("Ora con la pallina NERA (se non l'avete già fatto). Invio...")
                nera = media_laser(rob)
                print(f"  pallina nera: media {nera[0]} cm (min {nera[1]}, max {nera[2]})")
                if None in (vuoto[1], pieno[2]) or (nera[2] is None):
                    print("  Il laser non dà misure: controllate i fili e il pin XSHUT del quarto laser (D4)")
                    continue
                dentro_max = max(pieno[2], nera[2])
                if dentro_max >= vuoto[1]:
                    print("  Con e senza pallina le letture si sovrappongono: il laser non basta così (spostatelo o "
                          "cambiate il suo angolo nel cuoppo)")
                    continue
                gap = vuoto[1] - dentro_max
                dati["cuoppo_pallina_cm"] = round(dentro_max + gap * 0.3, 1)
                dati["cuoppo_vuoto_cm"] = round(dentro_max + gap * 0.7, 1)
                RwdConf.CUOPPO_PALLINA_CM = dati["cuoppo_pallina_cm"]
                RwdConf.CUOPPO_VUOTO_CM = dati["cuoppo_vuoto_cm"]
                print(f"  Soglie: pallina sotto {dati['cuoppo_pallina_cm']} cm, vuoto sopra {dati['cuoppo_vuoto_cm']} cm")
            elif c == "pl":
                # [FIX 168] dove deve stare la pallina per finire sotto il cuoppo, letto col laser anteriore
                rob.MuoviCuoppo(int(val["su"]), da=ang)
                ang = int(val["su"])
                input("Cuoppo ALZATO. Mettete la pallina sul pavimento davanti al muso, nel punto in cui il cuoppo, "
                      "scendendo, la prende in pieno (provate abbassandolo a mano). Invio...")
                letture = []
                t0 = time.time()
                while time.time() - t0 < 1.5:
                    d = rob.Distanze()[1]
                    if d > 0:
                        letture.append(d)
                    time.sleep(0.05)
                if not letture:
                    print("  Il laser anteriore non legge niente: la pallina è troppo vicina (sotto 1 cm?) o fuori dal raggio")
                    continue
                letture.sort()
                med = letture[len(letture) // 2]
                print(f"  laser anteriore: {med} cm (min {letture[0]}, max {letture[-1]})")
                dati["presa_laser_cm"] = med
            elif c == "mostra":
                print(json.dumps(dati, indent=1))
            elif c == "w":
                salva(dati)
            elif c == "q":
                if input("Salvo prima di uscire? (s/n): ").strip().lower() == "s":
                    salva(dati)
                break
    finally:
        rob.StopLetture()


if __name__ == "__main__":
    main()
