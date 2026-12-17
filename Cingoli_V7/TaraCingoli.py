#!/usr/bin/env python3
"""TaraCingoli.py  -  [FIX 167] TARATURA DEI DUE SERVO DEI CINGOLI (robot coi cingoli).

I nostri servo sono DIGITALI e "sbloccati" (rotazione continua): NON hanno la vite per tararli. Il punto in cui stanno
fermi ("fermo") e la ZONA MORTA (i tick intorno al fermo in cui il servo non gira) cambiano da servo a servo: si trovano
qui, provando, e si salvano in ~/taratura_cingoli/cingoli.json. Il programma di gara (ViennaClsRobot.py) li legge da lì.

COME SI USA (sul Raspberry, col robot SOLLEVATO per le prove z, m e s: cingoli che non toccano il tavolo):
    cd ~/Cingoli_V1
    python3 TaraCingoli.py
Prima chiudete il programma di gara: un solo programma alla volta può usare la porta dell'Arduino.

Prove (si scrive la lettera e Invio):
    z   zona morta e fermo di un cingolo (robot SOLLEVATO)
    m   velocità massima: quanti tick oltre la zona morta servono per andare al massimo (robot SOLLEVATO)
    s   i servo si fermano togliendo il segnale? (robot SOLLEVATO)
    d   dritto: il robot va dritto o curva? Corregge il guadagno dei cingoli (robot A TERRA, 1 metro libero)
    g   gradi al secondo girando sul posto (robot A TERRA; serve il GY-511 già tarato con TaraGY511.py)
    v   centimetri al secondo andando dritto (robot A TERRA, metro alla mano)
    p   mostra la taratura attuale
    w   salva
    q   esci (chiede se salvare)
"""
import json
import os
import sys
import time
from datetime import datetime

import ViennaDataConf as RwdConf
from ViennaClsRobot import Robot, angle_difference

CARTELLA = os.path.expanduser(getattr(RwdConf, "TARATURA_CARTELLA", "~/taratura_cingoli"))
FILE = os.path.join(CARTELLA, "cingoli.json")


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


def domanda(testo, predefinito=""):
    r = input(testo).strip().lower()
    return r or predefinito


def tick(rob, lato, t):
    rob._set_pwm(rob.address_motori, rob.cingolo[lato], 0, int(t))


def scegli_lato():
    lato = domanda("Quale cingolo? (s = sinistro, d = destro): ")
    return {"s": "sx", "d": "dx", "sx": "sx", "dx": "dx"}.get(lato)


def prova_zona_morta(rob, dati):
    lato = scegli_lato()
    if not lato:
        return
    r = rob.taratura_cingoli[lato]
    t = int(r["fermo"])
    print("\n1) TROVIAMO UN PUNTO IN CUI IL CINGOLO STA FERMO.")
    print("   +  e  -  = un tick in più o in meno;  ++  e  --  = 5 tick;  Invio = è fermo, vado avanti")
    while True:
        tick(rob, lato, t)
        r_in = input(f"   tick {t}: ").strip()
        if r_in == "":
            break
        passi = {"+": 1, "-": -1, "++": 5, "--": -5}
        if r_in in passi:
            t += passi[r_in]
        elif r_in.isdigit():
            t = int(r_in)
    fermo = t
    print("\n2) ORA SALGO DI UN TICK ALLA VOLTA: appena il cingolo comincia a girare scrivete g e Invio")
    print("   (Invio da solo = ancora fermo)")
    sopra = None
    for t in range(fermo + 1, fermo + 60):
        tick(rob, lato, t)
        time.sleep(0.8)
        if domanda(f"   tick {t}: gira? ") == "g":
            sopra = t
            break
    tick(rob, lato, fermo)
    print("\n3) ORA SCENDO DI UN TICK ALLA VOLTA: appena il cingolo comincia a girare scrivete g e Invio")
    sotto = None
    for t in range(fermo - 1, fermo - 60, -1):
        tick(rob, lato, t)
        time.sleep(0.8)
        if domanda(f"   tick {t}: gira? ") == "g":
            sotto = t
            break
    tick(rob, lato, fermo)
    if sopra is None or sotto is None:
        print("Non ho trovato i due bordi: riprovate")
        return
    r["fermo_max"] = sopra - 1
    r["fermo_min"] = sotto + 1
    r["fermo"] = (r["fermo_min"] + r["fermo_max"]) // 2
    tick(rob, lato, r["fermo"])
    print(f"\nZona morta {r['fermo_min']}-{r['fermo_max']} tick, fermo = {r['fermo']} "
          f"({r['fermo'] * 20000 / 4096:.0f} microsecondi)")
    print("\n4) IN CHE VERSO? Faccio girare il cingolo per 2 s con i tick ALTI.")
    tick(rob, lato, r["fermo_max"] + 15)
    time.sleep(2)
    tick(rob, lato, r["fermo"])
    v = domanda("   Con i tick alti il cingolo spingerebbe il robot IN AVANTI? (s/n): ")
    r["avanti"] = 1 if v == "s" else -1
    dati[lato] = dict(r)
    print(f"Fatto: {lato} = {dati[lato]}  (ricordate di salvare con w)")


def prova_massimo(rob, dati):
    lato = scegli_lato()
    if not lato:
        return
    r = rob.taratura_cingoli[lato]
    print("Faccio girare il cingolo con 10, 20, 30... tick oltre la zona morta, 2 s ciascuno.")
    print("Guardate quando NON va più veloce: quello è il massimo (scrivetelo alla fine).")
    for extra in range(10, 101, 10):
        t = r["fermo_max"] + extra if r.get("avanti", 1) >= 0 else r["fermo_min"] - extra
        print(f"   +{extra} tick (tick {t})")
        tick(rob, lato, t)
        time.sleep(2)
    tick(rob, lato, r["fermo"])
    v = domanda(f"Quanti tick oltre la zona morta per la velocità massima? (ora {r.get('max', 90)}): ")
    if v.isdigit():
        r["max"] = int(v)
        dati[lato] = dict(r)
        print(f"Fatto: max {lato} = {r['max']}")


def prova_senza_segnale(rob, dati):
    print("Faccio girare i due cingoli e poi TOLGO IL SEGNALE (nessun impulso).")
    rob.Sterzo(40, 0)
    time.sleep(1.5)
    for lato in ("sx", "dx"):
        rob._set_pwm(rob.address_motori, rob.cingolo[lato], 0, 4096)
    time.sleep(2)
    v = domanda("Si sono FERMATI tutti e due? (s/n): ")
    rob._ferma_cingoli()
    dati["fermo_senza_segnale"] = v == "s"
    if v == "s":
        print("Bene: potete mettere CINGOLI_FERMO_SENZA_SEGNALE = True in ViennaDataConf.py (fermo sicuro).")
    else:
        print("Senza segnale continuano a girare: lasciate CINGOLI_FERMO_SENZA_SEGNALE = False.")


def rotta(rob):
    _, _, h = rob.GetGyro()
    return h


def bussola_ferma(rob, secondi=0.8):
    # media della bussola grezza da fermo (la rotta fusa non va bene: usa la stima che stiamo misurando)
    t0 = time.time()
    valori = []
    while time.time() - t0 < secondi:
        b = (rob.StatoBussola() or {}).get("bussola")
        if b is not None:
            valori.append(b)
        time.sleep(0.05)
    if not valori:
        return None
    rif = valori[0]
    return (rif + sum(angle_difference(v, rif) for v in valori) / len(valori)) % 360


def prova_dritto(rob, dati):
    vel = int(domanda(f"Velocità (Invio = {RwdConf.Vel}): ", str(RwdConf.Vel)))
    print("Il robot va dritto per 3 s SENZA correzioni. Mettetelo a terra con 1 metro libero davanti.")
    input("Invio per partire...")
    h0 = bussola_ferma(rob)
    rob.Sterzo(vel, 0)
    time.sleep(3)
    rob.Stop()
    time.sleep(0.5)
    h1 = bussola_ferma(rob)
    if h0 is None or h1 is None:
        g = domanda("Bussola non disponibile. Di quanti gradi ha girato (+ = a destra, - = a sinistra)? ")
        try:
            girato = float(g)
        except ValueError:
            return
    else:
        girato = angle_difference(h1, h0)
        print(f"La bussola dice: girato di {girato:+.0f} gradi (+ = a destra)")
    gsx = float(dati.get("guadagno_sx", rob.taratura_cingoli["sx"]["guadagno"]))
    gdx = float(dati.get("guadagno_dx", rob.taratura_cingoli["dx"]["guadagno"]))
    corr = min(0.15, abs(girato) / 200.0)          # 10 gradi in 3 s -> 5 %
    if abs(girato) < 2:
        print("Va dritto: niente da correggere")
        return
    if girato > 0:                                  # curva a destra: il sinistro è più veloce
        gsx *= 1 - corr
    else:
        gdx *= 1 - corr
    print(f"Proposta: guadagno sx {gsx:.3f}, dx {gdx:.3f}")
    if domanda("Li uso? (s/n): ") == "s":
        dati["guadagno_sx"], dati["guadagno_dx"] = round(gsx, 3), round(gdx, 3)
        rob.taratura_cingoli["sx"]["guadagno"], rob.taratura_cingoli["dx"]["guadagno"] = gsx, gdx
        print("Fatto. Rifate la prova d finché gira meno di 2-3 gradi.")


def prova_gradi(rob, dati):
    vel = int(domanda(f"Velocità (Invio = {RwdConf.VelRuota}): ", str(RwdConf.VelRuota)))
    print("Il robot gira SUL POSTO a destra per 2 s. Serve la bussola tarata (TaraGY511.py).")
    input("Invio per partire...")
    h0 = bussola_ferma(rob)
    rob.Sterzo(vel, 100)
    time.sleep(2)
    rob.Stop()
    time.sleep(0.5)
    h1 = bussola_ferma(rob)
    if h0 is None or h1 is None:
        print("Bussola non disponibile")
        return
    girato = (h1 - h0) % 360
    print(f"Girato di {girato:.0f} gradi in 2 s = {girato / 2:.0f} gradi al secondo")
    if girato > 300:
        print("Quasi un giro intero: la misura è dubbia, riprovate con una velocità più bassa")
        return
    k = girato / 2.0 / vel
    print(f"GRADI_S_PER_VEL = {k:.3f}  (il robot a ruote: 0,74)")
    if domanda("Lo uso? (s/n): ") == "s":
        dati["gradi_s_per_vel"] = round(k, 3)


def prova_velocita(rob, dati):
    vel = int(domanda(f"Velocità (Invio = {RwdConf.Vel}): ", str(RwdConf.Vel)))
    input("Il robot va dritto 2 s. Segnate il punto di partenza e premete Invio...")
    rob.Dritto(vel, 2.0)
    rob.Stop()
    cm = domanda("Quanti cm ha fatto? ")
    try:
        cms = float(cm) / 2.0
    except ValueError:
        return
    print(f"{cms:.1f} cm/s a velocità {vel}")
    dati.setdefault("cm_s", {})[str(vel)] = round(cms, 1)


def main():
    rob = Robot()
    if not rob.cingoli:
        print("ATTENZIONE: CINGOLI = False in ViennaDataConf.py")
    rob._ferma_cingoli()
    dati = leggi()
    for lato in ("sx", "dx"):
        dati.setdefault(lato, dict(rob.taratura_cingoli[lato]))
        dati[lato].pop("guadagno", None)
    print(__doc__.split("Prove (")[1].split('"""')[0])
    azioni = {"z": prova_zona_morta, "m": prova_massimo, "s": prova_senza_segnale, "d": prova_dritto,
              "g": prova_gradi, "v": prova_velocita}
    try:
        while True:
            c = domanda("\nProva (z m s d g v p w q): ")
            if c in azioni:
                try:
                    azioni[c](rob, dati)
                finally:
                    rob._ferma_cingoli()
            elif c == "p":
                print(json.dumps(dati, indent=1))
            elif c == "w":
                salva(dati)
            elif c == "q":
                if domanda("Salvo prima di uscire? (s/n): ") == "s":
                    salva(dati)
                break
    finally:
        rob._ferma_cingoli()
        rob.StopLetture()


if __name__ == "__main__":
    main()
