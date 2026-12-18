#!/usr/bin/env python3
"""TaraGY511.py  -  [FIX 167] TARATURA DEL GY-511 (bussola + accelerometro) COL ROBOT MONTATO.

Perché serve: il magnetometro sente il campo della Terra, ma anche il ferro e i magneti dei servo, le viti, la
batteria. Montato sul robot il campo è SPOSTATO (centro) e SCHIACCIATO (scala): senza taratura la rotta sbaglia di
decine di gradi. La taratura si fa col robot COMPLETO (batteria, cingoli, cuoppo) e va RIFATTA se si sposta il GY-511
o si cambia qualcosa vicino. Il risultato va in ~/taratura_cingoli/gy511.json, letto dal programma di gara.

COME SI USA (sul Raspberry, programma di gara chiuso):
    cd ~/Cingoli_V1
    python3 TaraGY511.py

Prove (lettera e Invio):
    a   assi: controlla GY511_ASSE_AVANTI e GY511_ASSE_SINISTRA (robot fermo in piano, poi muso in su)
    c   taratura della bussola: il robot gira SUL POSTO da solo per 2 giri (motori accesi: così la taratura tiene
        conto anche del campo dei servo). Lontano da ferro, termosifoni, cavi; sul pavimento della pista se si può.
    t   taratura A MANO: per 40 s girate il robot in tutte le direzioni, anche inclinato e capovolto (la più completa)
    z   zero del beccheggio e del rollio (robot fermo su un piano in bolla)
    v   verifica: rotta, bussola, disturbo e assetto in diretta per 30 s (provate a girarlo a mano, a muovere i motori)
    p   mostra la taratura
    w   salva
    q   esci
"""
import json
import math
import os
import time
from datetime import datetime

import ViennaDataConf as RwdConf
import ViennaGY511
from ViennaClsRobot import Robot

FILE = ViennaGY511.file_taratura(RwdConf)


def leggi():
    try:
        with open(FILE) as f:
            return json.load(f)
    except Exception:
        return {}


def salva(dati):
    os.makedirs(os.path.dirname(FILE), exist_ok=True)
    dati["data"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    with open(FILE, "w") as f:
        json.dump(dati, f, indent=1)
    print(f"Salvato in {FILE}. Il programma di gara la legge alla prossima accensione.")


def grezzo(rob):
    g = getattr(rob, "_gy_grezzo", None)
    if not g or time.time() - g[0] > 0.5:
        return None
    return g


def aspetta_dati(rob):
    t0 = time.time()
    while time.time() - t0 < 5:
        if grezzo(rob):
            return True
        time.sleep(0.1)
    print("Nessun dato del GY-511: c'è lo sketch InoSensorCingoli sull'Arduino? (deve mandare righe di 13 valori)")
    return False


def raccogli(rob, secondi, durante=None):
    campioni, ultimo = [], None
    t0 = time.time()
    while time.time() - t0 < secondi:
        if durante:
            durante(time.time() - t0)
        g = grezzo(rob)
        if g and g[0] != ultimo:
            ultimo = g[0]
            campioni.append((g[1], g[2]))
        time.sleep(0.02)
    return campioni


def prova_assi(rob, dati):
    if not aspetta_dati(rob):
        return
    gy = rob.gy
    input("Robot FERMO e IN PIANO. Invio...")
    acc = [c[0] for c in raccogli(rob, 1.0)]
    m = [sum(a[i] for a in acc) / len(acc) for i in range(3)]
    f, l, u = gy.nel_robot(m)
    print(f"Accelerometro (avanti, sinistra, su) = ({f:.0f}, {l:.0f}, {u:.0f}) mg")
    ok1 = u > 800 and abs(f) < 250 and abs(l) < 250
    print("  'su' circa +1000:", "OK" if ok1 else "NO! Controllate GY511_ASSE_AVANTI / GY511_ASSE_SINISTRA")
    input("Ora ALZATE IL MUSO del robot (circa 30 gradi) e tenetelo fermo. Invio...")
    acc = [c[0] for c in raccogli(rob, 1.0)]
    m = [sum(a[i] for a in acc) / len(acc) for i in range(3)]
    f2, l2, u2 = gy.nel_robot(m)
    print(f"Accelerometro (avanti, sinistra, su) = ({f2:.0f}, {l2:.0f}, {u2:.0f}) mg")
    print("  'avanti' cresciuto (circa +500):", "OK" if f2 > 300 else "NO! L'asse avanti è sbagliato o al contrario")
    input("Ora ALZATE IL FIANCO DESTRO (il robot si inclina verso sinistra). Invio...")
    acc = [c[0] for c in raccogli(rob, 1.0)]
    m = [sum(a[i] for a in acc) / len(acc) for i in range(3)]
    f3, l3, u3 = gy.nel_robot(m)
    print(f"Accelerometro (avanti, sinistra, su) = ({f3:.0f}, {l3:.0f}, {u3:.0f}) mg")
    print("  'sinistra' calato (circa -500):", "OK" if l3 < -300 else "NO! L'asse sinistra è sbagliato o al contrario")
    print("Gli assi si cambiano in ViennaDataConf.py (GY511_ASSE_AVANTI, GY511_ASSE_SINISTRA).")


def calcola(campioni, dati):
    mag = [c[1] for c in campioni]
    if len(mag) < 50:
        print("Troppo pochi dati")
        return False
    mn = [min(m[i] for m in mag) for i in range(3)]
    mx = [max(m[i] for m in mag) for i in range(3)]
    centro = [(mn[i] + mx[i]) / 2.0 for i in range(3)]
    scala = [(mx[i] - mn[i]) / 2.0 for i in range(3)]
    print(f"Minimi {mn}, massimi {mx}")
    # Girando in piano l'asse verticale cambia poco: il suo centro e la sua scala non si possono misurare.
    # Allora si tiene centro 0 e la scala degli altri due (corretta per il guadagno diverso dell'asse Z del sensore).
    media_xy = sorted(scala)[1:]
    media_xy = sum(media_xy) / 2.0
    for i in range(3):
        if scala[i] < 0.3 * media_xy:
            nome = "xyz"[i]
            print(f"  L'asse {nome} è cambiato poco (robot girato in piano): uso centro 0 e scala stimata. Per una "
                  f"taratura completa usate la prova t (a mano, in tutte le direzioni).")
            centro[i] = 0.0
            scala[i] = media_xy * (980.0 / 1100.0 if i == 2 else 1.0)
    media = sum(scala) / 3.0
    norme = []
    for m in mag:
        v = [(m[i] - centro[i]) / scala[i] * media for i in range(3)]
        norme.append(math.sqrt(sum(x * x for x in v)))
    campo = sum(norme) / len(norme)
    spread = (max(norme) - min(norme)) / campo * 100
    dati.update({"centro": [round(x, 1) for x in centro], "scala": [round(x, 1) for x in scala],
                 "campo": round(campo, 1)})
    dati.setdefault("acc_zero", [0.0, 0.0])
    print(f"Centro {dati['centro']}, scala {dati['scala']}, campo {dati['campo']}")
    print(f"La forza del campo dopo la taratura varia del {spread:.0f}% (meno del 20% = bene)")
    rob_gy_aggiorna(dati)
    return True


_rob = [None]


def rob_gy_aggiorna(dati):
    if _rob[0] is not None and "centro" in dati:
        t = dict(dati)
        t.setdefault("acc_zero", [0.0, 0.0])
        _rob[0].gy.taratura = {"centro": t["centro"], "scala": t["scala"], "campo": t["campo"],
                               "acc_zero": t["acc_zero"]}


def prova_motori(rob, dati):
    if not aspetta_dati(rob):
        return
    vel = int(getattr(RwdConf, "VelRuota", 47))
    print("Il robot gira sul posto a destra per 2 giri circa (si ferma da solo dopo 25 s al massimo).")
    print("Se gira troppo poco o troppo, durante la prova potete fermarlo spegnendo lo switch.")
    input("Robot a terra, spazio libero intorno. Invio...")

    def gira(t):
        rob.Sterzo(vel, 100)

    k = getattr(RwdConf, "GRADI_S_PER_VEL", 0.74) * vel
    durata = min(25.0, max(8.0, 720.0 / max(k, 1)))
    campioni = raccogli(rob, durata, gira)
    rob.Stop()
    calcola(campioni, dati)


def prova_mano(rob, dati):
    if not aspetta_dati(rob):
        return
    print("Per 40 s girate il robot LENTAMENTE in tutte le direzioni: in piano, col muso in su e in giù, sui fianchi,")
    print("capovolto. Più direzioni = taratura migliore.")
    input("Invio per cominciare...")
    campioni = raccogli(rob, 40.0, lambda t: print(f"\r  {40 - t:4.0f} s", end="", flush=True))
    print()
    calcola(campioni, dati)


def prova_zero(rob, dati):
    if not aspetta_dati(rob):
        return
    input("Robot fermo su un piano IN BOLLA (controllate con una livella). Invio...")
    gy = ViennaGY511.Gy511(RwdConf)            # un calcolatore a parte, senza lo zero vecchio
    gy.taratura = None
    becc, roll = [], []
    for acc, mag in raccogli(rob, 1.5):
        r = gy.calcola(acc, mag)
        becc.append(r["becc"])
        roll.append(r["roll"])
    if not becc:
        return
    zero = [round(sum(becc) / len(becc), 1), round(sum(roll) / len(roll), 1)]
    dati["acc_zero"] = zero
    rob_gy_aggiorna(dati)
    print(f"Zero: beccheggio {zero[0]:+.1f} gradi, rollio {zero[1]:+.1f} gradi (il GY-511 è montato un po' storto)")


def prova_verifica(rob, dati):
    if not aspetta_dati(rob):
        return
    print("30 s di letture (Ctrl+C per smettere): girate il robot a mano, provate i motori, avvicinate la batteria...")
    t0 = time.time()
    try:
        while time.time() - t0 < 30:
            b, r, h = rob.GetGyro()
            st = rob.StatoBussola() or {}
            print(f"\r rotta {h:3d}  bussola {str(st.get('bussola')):>4}  disturbo {str(st.get('disturbo')):>4}%  "
                  f"corregge {'si' if st.get('corregge') else 'NO'}  becc {b:+3d}  roll {r:+3d}  "
                  f"[{rob.BussolaStato()}]      ", end="", flush=True)
            time.sleep(0.2)
    except KeyboardInterrupt:
        pass
    print()


def main():
    rob = Robot()
    _rob[0] = rob
    rob.Stop()
    dati = leggi()
    print(__doc__.split("Prove (")[1].split('"""')[0])
    azioni = {"a": prova_assi, "c": prova_motori, "t": prova_mano, "z": prova_zero, "v": prova_verifica}
    try:
        while True:
            c = input("\nProva (a c t z v p w q): ").strip().lower()
            if c in azioni:
                try:
                    azioni[c](rob, dati)
                finally:
                    rob.Stop()
            elif c == "p":
                print(json.dumps(dati, indent=1))
            elif c == "w":
                if "centro" not in dati:
                    print("Manca la taratura della bussola (prova c o t)")
                else:
                    salva(dati)
            elif c == "q":
                if "centro" in dati and input("Salvo prima di uscire? (s/n): ").strip().lower() == "s":
                    salva(dati)
                break
    finally:
        rob.Stop()
        rob.StopLetture()


if __name__ == "__main__":
    main()
