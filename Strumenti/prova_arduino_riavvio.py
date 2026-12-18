"""Prova della NANO ESP32 ALIMENTATA DALLO SWITCH (FIX 172-174, scatole nere V64 del 10/12, 12:08:35 e 12:09:58).

Niente simulatore e niente hardware: si costruisce il Robot vero di ViennaClsRobot.py (con __init__) su un bus I2C finto
e un Arduino finto, e si prende LaserVeri() da RwdFoto.py.

1. AVVIO: la porta dell'Arduino non c'è per 4 s (switch spento: la Nano ESP32 è spenta). Quanto ci mette Robot() a
   tornare? (V65: aspetta la porta, quindi la cabina non parte; V68: subito.)
2. RIAVVIO a metà gara (come a 462 s): l'Arduino manda rotta 100 e laser 30/150/40; poi "[Errno 5]" per 0,8 s (USB
   sparita); ricompare con la rotta del BNO055 ripartita da 20 e, per i primi 0,3 s, i laser a 0 (appena accesi).
   Subito dopo la riconnessione si chiede LaserVeri() (come CercaApertura) e la rotta (GetGyro).
3. (V71, FIX 179) ARDUINO SCOLLEGATO A LUNGO: la porta USB sparisce per 7 s (foto della cabina 11/12 09:12). A 0,6 s si
   chiede LaserVeri(): V68-V70 dopo 3 s restituiscono gli 0 ("muro a 0 cm"); dalla V71 si aspetta che l'Arduino torni.

Uso: python3 prova_arduino_riavvio.py <cartella versione>
"""
import ast
import os
import sys
import threading
import time
import types

STATO = {"porta": False, "errore": False, "riga": b"", "da": 0.0, "riga_avvio": None}


class PortaFinta:
    port = "/dev/ttyACM0"

    def __init__(self, *a, **k):
        if not STATO["porta"]:
            raise OSError(2, "No such file or directory")
        self.t0 = time.time()

    def _riga(self):
        if STATO["riga_avvio"] and time.time() - STATO["da"] < 0.3:
            return STATO["riga_avvio"]
        return STATO["riga"]

    @property
    def in_waiting(self):
        if STATO["errore"]:
            raise OSError(5, "Input/output error")
        time.sleep(0.02)                     # 50 pacchetti al secondo
        return len(self._riga())

    def read(self, n=1):
        if STATO["errore"]:
            raise OSError(5, "Input/output error")
        return self._riga()

    def reset_input_buffer(self):
        pass

    def close(self):
        pass


class BusFinto:
    def __init__(self, *a, **k):
        pass

    def __getattr__(self, nome):
        return lambda *a, **k: 0


def main():
    cartella = os.path.abspath(sys.argv[1])
    sys.path.insert(0, cartella)
    os.chdir(cartella)
    sys.modules["serial"] = types.SimpleNamespace(SerialException=type("SerialException", (Exception,), {}),
                                                  Serial=PortaFinta)
    sys.modules["smbus2"] = types.SimpleNamespace(SMBus=BusFinto)
    import glob
    vero_glob = glob.glob
    glob.glob = lambda p, *a, **k: (["/dev/ttyACM0"] if STATO["porta"] else []) if "ttyACM" in p else (
        [] if "ttyUSB" in p or "rfcomm" in p or "gpiochip" in p else vero_glob(p, *a, **k))
    import builtins
    vero_print = builtins.print
    t_inizio = [time.time()]
    builtins.print = lambda *a, **k: vero_print(f"      [{time.time() - t_inizio[0]:5.2f}] ", *a, **k)
    import ViennaDataConf as RwdConf
    import ViennaClsRobot as VR

    # ---------------- 1. avvio senza Arduino ----------------
    vero_print("\n1. AVVIO CON LO SWITCH SPENTO (porta dell'Arduino assente per 4 s)")
    STATO["riga"] = b"30,150,40,100,0,0,0,1,0,0\n"
    threading.Timer(4.0, lambda: STATO.update(porta=True)).start()
    t0 = time.time()
    t_inizio[0] = t0
    r = VR.Robot()
    pronto = time.time() - t0
    vero_print(f"   Robot() pronto dopo {pronto:.1f} s  -> la cabina parte {'SUBITO' if pronto < 1 else 'solo con lo switch acceso'}")
    while time.time() - t0 < 7 and not r.StatoArduino()["ok"]:
        time.sleep(0.1)
    vero_print(f"   Arduino OK dopo {time.time() - t0:.1f} s: laser {r.Distanze()}, rotta {r.GetGyro()[2]}")

    # LaserVeri preso da RwdFoto.py (senza importare tutto il programma di gara)
    sorgente = open(os.path.join(cartella, "RwdFoto.py"), encoding="utf-8").read()
    nodo = next(n for n in ast.parse(sorgente).body if isinstance(n, ast.FunctionDef) and n.name == "LaserVeri")
    spazio = {"Rwd": r, "RwdConf": RwdConf, "time": time}
    exec(compile(ast.Module(body=[nodo], type_ignores=[]), "RwdFoto.py", "exec"), spazio)
    LaserVeri = spazio["LaserVeri"]

    # ---------------- 2. riavvio a metà gara ----------------
    vero_print("\n2. RIAVVIO DELL'ARDUINO SULLA STRISCIA D'USCITA (rotta vera 100, davanti la porta: 150 cm)")
    time.sleep(1.0)
    vero_print(f"   prima: rotta {r.GetGyro()[2]}, LaserVeri {LaserVeri()}")
    STATO["errore"] = True
    t_inizio[0] = time.time()

    def ricompare():                                        # dopo 0,8 s la Nano ESP32 è ripartita
        STATO["riga"] = b"30,150,40,20,0,0,0,1,0,0\n"       # il BNO055 riparte da un'altra rotta
        STATO["riga_avvio"] = b"0,0,0,20,0,0,0,1,0,0\n"     # laser appena accesi: 0 per 0,3 s
        STATO["da"] = time.time() + 5.0                      # (finché la porta non è riaperta)
        STATO["errore"] = False
    threading.Timer(0.8, ricompare).start()

    def guarda_apertura():                                  # appena riaperta, i primi 0,3 s sono "laser a 0"
        while r.StatoArduino()["ok"]:
            time.sleep(0.005)
        while not r.StatoArduino()["ok"]:
            time.sleep(0.005)
        STATO["da"] = time.time()
    threading.Thread(target=guarda_apertura, daemon=True).start()
    time.sleep(0.6)                                         # come a 463,31 s: l'Arduino tace ancora
    t1 = time.time()
    d = LaserVeri()
    vero_print(f"   a 0,6 s dal silenzio CercaApertura chiede LaserVeri = {d} (risposta dopo {time.time() - t1:.1f} s) -> "
               f"davanti {'MURO A ' + str(d[1]) + ' cm (sbagliato)' if d[1] < 100 else 'la porta (giusto)'}")
    time.sleep(0.6)
    rotta = r.GetGyro()[2]
    vero_print(f"   rotta dopo il riavvio: {rotta} -> {'continua (giusto)' if abs(rotta - 100) <= 2 else 'SALTATA (prima era 100)'}")

    # ---------------- 3. Arduino scollegato a lungo (FIX 179) ----------------
    vero_print("\n3. ARDUINO SCOLLEGATO PER 7 s (porta USB sparita), davanti la porta: 150 cm")
    time.sleep(1.5)
    STATO["riga"], STATO["riga_avvio"] = b"30,150,40,100,0,0,0,1,0,0\n", None
    time.sleep(0.5)
    STATO["errore"] = True
    t_inizio[0] = time.time()
    threading.Timer(7.0, lambda: STATO.update(errore=False)).start()
    time.sleep(0.6)
    t1 = time.time()
    d = LaserVeri()
    vero_print(f"   a 0,6 s: LaserVeri = {d} (risposta dopo {time.time() - t1:.1f} s) -> "
               f"{'MURO A ' + str(d[1]) + ' cm (sbagliato)' if d[1] < 100 else 'la porta (giusto)'}")
    r.running = False


if __name__ == "__main__":
    main()
