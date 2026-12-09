"""ViennaGY511.py  -  [FIX 162] il GY-511 (LSM303DLHC) al posto del BNO055.

IL PROBLEMA: il GY-511 ha un ACCELEROMETRO e un MAGNETOMETRO, ma NON ha il giroscopio. Il BNO055 dava già pronti
beccheggio, rollio e rotta; il GY-511 dà solo i numeri grezzi e i conti li facciamo qui:
  - BECCHEGGIO e ROLLIO (rampe, altalena) dall'accelerometro: da fermo l'accelerometro "sente" solo la gravità, che
    punta in basso; se il robot è inclinato la gravità si vede storta. Quando il robot accelera o sbatte i valori
    ballano: per questo sono filtrati (GY511_FILTRO_ASSETTO).
  - ROTTA dal magnetometro (bussola), corretta con l'inclinazione presa dall'accelerometro (in salita la bussola
    senza correzione sbaglia di molti gradi). Prima va TARATA col robot montato (TaraGY511.py): il ferro e i magneti
    dei servo spostano il campo magnetico, la taratura toglie lo spostamento ("centro") e lo schiacciamento ("scala").
  - DISTURBO: dopo la taratura il campo ha sempre la stessa forza. Se la forza cambia di più di GY511_DISTURBO_PERC %
    qualcosa lo sta disturbando (motori, ferro sotto la pista, cavi con corrente): in quel momento la bussola NON si
    usa per correggere la rotta (vedi la rotta fusa, FIX 163, in ViennaClsRobot.py).

Le rotte crescono girando a DESTRA, come col BNO055. Beccheggio > 0 = muso in su. Rollio > 0 = inclinato verso
sinistra (come il BNO055 sul robot a ruote; se sul robot è al contrario c'è ROLLIO_POSITIVO_A_DESTRA).
Questo file non tocca l'hardware: lo usano ViennaClsRobot.py (in gara) e TaraGY511.py (taratura).
"""
import json
import math
import os
import time

ASSI = {"+x": (1, 0, 0), "-x": (-1, 0, 0), "+y": (0, 1, 0), "-y": (0, -1, 0), "+z": (0, 0, 1), "-z": (0, 0, -1)}


def _vett(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _scal(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _norma(a):
    return math.sqrt(_scal(a, a))


def file_taratura(conf):
    cartella = os.path.expanduser(getattr(conf, "TARATURA_CARTELLA", "~/taratura_cingoli"))
    return os.path.join(cartella, "gy511.json")


def leggi_taratura(conf):
    """La taratura salvata da TaraGY511.py, oppure None (bussola non tarata: la rotta è molto meno precisa)."""
    try:
        with open(file_taratura(conf)) as f:
            t = json.load(f)
        t["centro"] = [float(x) for x in t["centro"]]
        t["scala"] = [float(x) for x in t["scala"]]
        t["campo"] = float(t["campo"])
        t["acc_zero"] = [float(x) for x in t.get("acc_zero", [0.0, 0.0])]
        return t
    except Exception:
        return None


class Gy511:
    def __init__(self, conf):
        self.conf = conf
        avanti = ASSI.get(str(getattr(conf, "GY511_ASSE_AVANTI", "+x")), (1, 0, 0))
        sinistra = ASSI.get(str(getattr(conf, "GY511_ASSE_SINISTRA", "+y")), (0, 1, 0))
        if _scal(avanti, sinistra) != 0:
            print("GY-511: GY511_ASSE_AVANTI e GY511_ASSE_SINISTRA sono lo stesso asse! Uso +x avanti e +y sinistra")
            avanti, sinistra = (1, 0, 0), (0, 1, 0)
        self.avanti, self.sinistra = avanti, sinistra
        self.su = _vett(avanti, sinistra)          # avanti x sinistra = su (terna destrorsa)
        self.taratura = leggi_taratura(conf)
        self.acc_f = None                          # accelerometro filtrato (sistema del robot)
        self._grezzo_prec = None
        self._uguale_da = None
        self.bloccato = False

    def nel_robot(self, v):
        """Da assi della scheda ad assi del robot: (avanti, sinistra, su)."""
        return (_scal(v, self.avanti), _scal(v, self.sinistra), _scal(v, self.su))

    def mag_tarato(self, mag):
        """Magnetometro grezzo -> tarato (assi della scheda). Senza taratura: grezzo."""
        t = self.taratura
        if not t:
            return tuple(float(x) for x in mag)
        media = sum(t["scala"]) / 3.0
        return tuple((mag[i] - t["centro"][i]) / (t["scala"][i] or 1.0) * media for i in range(3))

    def disturbo_perc(self, mag_t):
        """Di quanti % la forza del campo è lontana da quella della taratura (None = non tarato)."""
        t = self.taratura
        if not t or t["campo"] <= 0:
            return None
        return abs(_norma(mag_t) / t["campo"] - 1.0) * 100.0

    def calcola(self, acc, mag, adesso=None):
        """acc in mg, mag grezzo (assi della scheda). Restituisce un dizionario:
        becc, roll (gradi), rotta (0-360, cresce girando a destra, None se non si può calcolare),
        disturbo (% o None), bloccato (True/False)."""
        adesso = time.time() if adesso is None else adesso
        # BLOCCATO: valori grezzi identici per GY511_BLOCCATO_S (un sensore vivo cambia sempre di qualche unità)
        grezzo = tuple(acc) + tuple(mag)
        if grezzo == self._grezzo_prec:
            if self._uguale_da is None:
                self._uguale_da = adesso
            self.bloccato = adesso - self._uguale_da > getattr(self.conf, "GY511_BLOCCATO_S", 0.6)
        else:
            self._uguale_da = None
            self.bloccato = False
        self._grezzo_prec = grezzo
        if not any(acc) and not any(mag):
            self.bloccato = True                   # tutti zero: l'Arduino non riesce a leggerlo

        a = self.nel_robot(acc)
        alfa = min(1.0, max(0.01, float(getattr(self.conf, "GY511_FILTRO_ASSETTO", 0.25))))
        if self.acc_f is None or _norma(self.acc_f) < 1:
            self.acc_f = a
        else:
            self.acc_f = tuple(self.acc_f[i] + alfa * (a[i] - self.acc_f[i]) for i in range(3))
        f, l, u = self.acc_f
        becc = math.degrees(math.atan2(f, math.hypot(l, u))) if (f or l or u) else 0.0
        roll = -math.degrees(math.atan2(l, u)) if (l or u) else 0.0
        if self.taratura:
            becc -= self.taratura["acc_zero"][0]
            roll -= self.taratura["acc_zero"][1]

        mt = self.mag_tarato(mag)
        m = self.nel_robot(mt)
        rotta = None
        if _norma(self.acc_f) > 100 and _norma(m) > 1:
            # Rotta con l'inclinazione compensata, senza formule di beccheggio e rollio: SU viene dall'accelerometro,
            # EST = campo x SU (il campo magnetico punta a nord e in basso), NORD = SU x EST. La rotta è l'angolo del
            # muso del robot (asse avanti = (1, 0, 0)) tra NORD ed EST: girando a destra cresce.
            nu = _norma(self.acc_f)
            su = tuple(x / nu for x in self.acc_f)
            est = _vett(m, su)
            ne = _norma(est)
            if ne > 1e-6:
                est = tuple(x / ne for x in est)
                nord = _vett(su, est)
                rotta = (math.degrees(math.atan2(est[0], nord[0])) + getattr(self.conf, "GY511_DECLINAZIONE", 0.0)) % 360
        return {"becc": becc, "roll": roll, "rotta": rotta, "disturbo": self.disturbo_perc(mt),
                "bloccato": self.bloccato}
