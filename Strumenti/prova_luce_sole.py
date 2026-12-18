"""Prova del SOLE SULLA CAMERA LINEA (FIX 184-186 del robot a ruote, portati nella Cingoli V7; scatola nera del robot a ruote 15/12 09:06, V72).

Niente simulatore e niente robot. Si prendono dal codice vero della versione (con ast) le funzioni della taratura
della camera linea (ViennaClsWebCam: AutoregolaCam, _misura_otsu_linea, AutotaraturaLinea, ImpostaSogliaNero,
SoccorsoLuceLinea), del controllo della luce (ViennaMonitor: _controlla_luce, _soccorso_luce) e della ritaratura alla
ripartenza (RwdFoto: _taratura_camera_linea_avvio, RitaraturaAlloSwitch), e le si fa girare con una CAMERA FINTA:
  - la luce della scena si cambia a mano (SOLE = 15 volte l'ombra, OMBRA = 1);
  - la camera finta, in automatico, sceglie l'esposizione che fa il pavimento V=170 (col sole 516 us, all'ombra 7900 us,
    come sul robot: 515 e 7882 us); bloccata, tiene l'esposizione e il pavimento cambia con la luce;
  - l'immagine è pavimento bianco con una linea nera (nero = 0,32 del bianco, come 58/180 sul robot).

Casi:
  sole_avvio   (il 15/12 09:06) taratura col sole, poi 60 s all'ombra, una LoP, altri 30 s all'ombra;
  sole_dopo    taratura all'ombra, poi arriva il sole per 30 s, poi di nuovo ombra;
  soccorso     come sole_avvio ma con CAM_LINEA_ESPOSIZIONE_MIN_US = 0 (cioè senza il FIX 184): deve salvare il FIX 185;
  led_spenti   taratura all'ombra, poi LED spenti (dopo l'arrivo, 23/11 10:58: bianco V=23-28): il soccorso NON deve
               scattare (è giusto che sia scuro).
Per ogni secondo si conta quanta parte del PAVIMENTO la camera prende per nero (pixel sotto la soglia del nero) e quanta
parte della LINEA vede ancora nera: il robot è "cieco" se più di metà del pavimento sembra nero (15/12: "vede tutto
nero") o se meno di metà della linea sembra nera (pavimento bruciato: la linea diventa grigia).

Uso: python3 prova_luce_sole.py <cartella versione> [caso]
"""
import ast
import importlib.util
import os
import sys
import types

import cv2
import numpy as np

QUI = os.path.dirname(os.path.abspath(__file__))
VERS = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(QUI, "..", "Cingoli_V7"))
CASO = sys.argv[2] if len(sys.argv) > 2 else "sole_avvio"

SOLE, OMBRA = 15.3, 1.0
RIF_EXP, RIF_GAIN = 7900.0, 1.12        # all'ombra, pavimento V = 170


class CameraFinta:
    def __init__(self):
        self.luce = OMBRA
        self.ae = True
        self.exp, self.gain = RIF_EXP, RIF_GAIN
        self.rng = np.random.default_rng(1)

    def _auto(self):
        if self.ae:
            self.gain = RIF_GAIN
            self.exp = max(100.0, min(33000.0, RIF_EXP * RIF_GAIN / (self.luce * self.gain)))

    def bianco(self):
        self._auto()
        return float(np.clip(170.0 * self.luce * self.exp * self.gain / (RIF_EXP * RIF_GAIN), 0, 255))

    def capture_array(self):
        b = self.bianco()
        img = np.full((260, 440), b, np.float32)
        img[:, 190:250] = b * 0.32                                  # la linea nera
        img += self.rng.normal(0, 3, img.shape)
        g = np.clip(img, 0, 255).astype(np.uint8)
        return cv2.merge([g, g, g])

    def capture_metadata(self):
        self._auto()
        return {"ExposureTime": float(round(self.exp)), "AnalogueGain": self.gain, "Lux": 400.0 * self.luce}

    def set_controls(self, c):
        if "AeEnable" in c:
            self.ae = bool(c["AeEnable"])
        if "ExposureTime" in c:
            self.exp = float(c["ExposureTime"])
        if "AnalogueGain" in c:
            self.gain = float(c["AnalogueGain"])

    @property
    def controls(self):
        cam = self

        class Ctrl:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def __setattr__(self, k, v):
                cam.set_controls({k: v})
        return Ctrl()


def funzioni(file, nomi):
    albero = ast.parse(open(os.path.join(VERS, file), encoding="utf-8").read())
    trovate = [n for n in albero.body if isinstance(n, ast.FunctionDef) and n.name in nomi]
    return compile(ast.Module(body=trovate, type_ignores=[]), file, "exec"), {n.name for n in trovate}


def carica_conf():
    spec = importlib.util.spec_from_file_location("ViennaDataConf", os.path.join(VERS, "ViennaDataConf.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


EVENTI = []


def main():
    conf = carica_conf()
    if CASO == "soccorso":
        conf.CAM_LINEA_ESPOSIZIONE_MIN_US = 0
    cam = CameraFinta()
    orologio = [0.0]

    # --- ViennaClsWebCam finto (le funzioni sono quelle vere)
    wc = types.ModuleType("WebCam")
    wc.__dict__.update(cv2=cv2, np=np, RwdConf=conf, time=types.SimpleNamespace(sleep=lambda s: None),
                       CamSL=cam, SOGLIA_NERO=110, SOGLIA_NERO_RISERVA=110, upper_black=None,
                       _INFO_FUOCO_LINEA={}, LineaBloccata=[False], LineaDaRitarare=[False])
    codice, trovate_wc = funzioni("ViennaClsWebCam.py", {"AutoregolaCam", "ImpostaSogliaNero", "_misura_otsu_linea",
                                                         "AutotaraturaLinea", "SoccorsoLuceLinea"})
    exec(codice, wc.__dict__)

    # --- ViennaMonitor finto
    mon = types.ModuleType("Monitor")

    def evento(testo, cat="info"):
        EVENTI.append((orologio[0], testo))
    led = {"Luce1": types.SimpleNamespace(value=0), "Luce2": types.SimpleNamespace(value=0)}     # 0 = acceso
    mon.__dict__.update(cv2=cv2, np=np, RwdConf=conf, _webcam=wc,
                        _rwd=types.SimpleNamespace(_last_imu=(0, 0, 0), linee=led),
                        _G={}, _run={"sw": True}, _cam_meta={"arena": {"lux": 400.0}}, evento=evento,
                        _ora=lambda: orologio[0],
                        _luce={"testo": "", "candidato": None, "conta": 0, "ultimo_avviso": -99.0,
                               "in_allarme": False, "soccorso": 0})
    codice, trovate_mon = funzioni("ViennaMonitor.py", {"_controlla_luce", "_soccorso_luce"})
    exec(codice, mon.__dict__)

    # --- RwdFoto: taratura all'avvio e ritaratura alla ripartenza
    rwd = types.SimpleNamespace(**{k: (lambda *a: None) for k in ("Stop", "GetOnLed1", "GetOnLed2", "GetOffLed1",
                                                                     "GetOffLed2")})
    rf = {"WebCam": wc, "Monitor": mon, "Rwd": rwd, "RwdConf": conf, "_sys": types.SimpleNamespace(modules={}),
          "print": lambda *a, **k: None, "TaraturaLineaDaRifare": False}
    codice, _ = funzioni("RwdFoto.py", {"_taratura_camera_linea_avvio", "RitaraturaAlloSwitch"})
    exec(codice, rf)

    print(f"== {os.path.basename(VERS)}, caso {CASO}  (funzioni nuove trovate: "
          f"{sorted((trovate_wc | trovate_mon) & {'SoccorsoLuceLinea', '_soccorso_luce'}) or 'nessuna'})")

    def secondo(luce):
        cam.luce = luce
        img = cam.capture_array()
        mon._G["Immagine"] = img
        mon._controlla_luce()
        orologio[0] += 1.0
        v = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)[:, :, 2]
        pavimento = np.concatenate([v[:, :180].ravel(), v[:, 260:].ravel()])
        linea = v[:, 195:245].ravel()
        return float((pavimento <= wc.SOGLIA_NERO).mean()) > 0.5 or float((linea <= wc.SOGLIA_NERO).mean()) < 0.5

    def tratto(nome, luce, secondi):
        ciechi = [secondo(luce) for _ in range(secondi)]
        print(f"   {nome:34s} esposizione {'bloccata ' if not cam.ae else 'automatica'} {cam.exp:6.0f} us, "
              f"pavimento V={cam.bianco():5.1f}, soglia {wc.SOGLIA_NERO}: CIECO {sum(ciechi):3d} s su {secondi}")
        return sum(ciechi)

    def taratura(nome, luce, funzione):
        cam.luce = luce
        cam.ae = True
        rf[funzione]()
        print(f"   {nome:34s} -> esposizione {'BLOCCATA' if not cam.ae else 'automatica'} a {cam.exp:.0f} us, "
              f"soglia {wc.SOGLIA_NERO}")

    ciechi = 0
    if CASO in ("sole_avvio", "soccorso"):
        taratura("avvio del programma col SOLE", SOLE, "_taratura_camera_linea_avvio")
        rf["RitaraturaAlloSwitch"]()                                 # switch acceso: ancora sole
        ciechi += tratto("partenza (sole)", SOLE, 5)
        ciechi += tratto("all'ombra", OMBRA, 60)
        print("   -- LoP: switch spento e riacceso, robot fermo sulla linea all'ombra")
        cam.luce = OMBRA
        rf["RitaraturaAlloSwitch"]()
        ciechi += tratto("dopo la LoP, all'ombra", OMBRA, 30)
    elif CASO == "sole_dopo":
        taratura("avvio del programma all'ombra", OMBRA, "_taratura_camera_linea_avvio")
        ciechi += tratto("all'ombra", OMBRA, 20)
        ciechi += tratto("arriva il SOLE", SOLE, 30)
        ciechi += tratto("di nuovo ombra", OMBRA, 30)
        print("   -- LoP")
        rf["RitaraturaAlloSwitch"]()
        ciechi += tratto("dopo la LoP, all'ombra", OMBRA, 20)
    elif CASO == "led_spenti":
        taratura("avvio del programma all'ombra", OMBRA, "_taratura_camera_linea_avvio")
        ciechi += tratto("all'ombra", OMBRA, 10)
        led["Luce1"].value = led["Luce2"].value = 1
        tratto("LED spenti (dopo l'arrivo)", 0.15, 20)          # qui è giusto non vedere: non conta
        print(f"   soccorso partito: {'SI (sbagliato)' if any('SOCCORSO' in t for _, t in EVENTI) else 'no (giusto)'}")
    for t, testo in EVENTI:
        if "SOCCORSO" in testo or "rifaccio la taratura" in testo:
            print(f"   evento {t:5.0f} s: {testo[:140]}")
    print(f"== TOTALE: cieco {ciechi:.0f} s")


if __name__ == "__main__":
    main()
