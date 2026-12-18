"""ViennaSuoni.py  -  [FIX 170] I SUONI DEL ROBOT COI CINGOLI (scheda Waveshare WM8960 Audio HAT, 2 casse).

Il robot suona quando VEDE UN VERDE (a sinistra, a destra, doppio) e ogni volta che SUPERA qualcosa sulla pista:
ostacolo, rampa, altalena, interruzione, ingresso nell'arena, pallina presa e salvata, uscita, arrivo.

Come funziona:
  - ViennaMonitor.evento() (da dove passano tutti i messaggi importanti) chiama Suoni.da_evento(testo): se il testo
    corrisponde a una riga di EVENTI qui sotto, parte il suono. La logica di gara non cambia.
  - I suoni NON fermano mai il robot: li suona un thread a parte con `aplay` (tempo massimo 3 s ciascuno). Se c'è già
    un suono in coda, quelli nuovi si buttano; lo stesso suono non si ripete prima di SUONI_PAUSA_S secondi.
  - I suoni sono note generate dal programma (file .wav in /tmp). I ragazzi possono mettere i LORO suoni: un file
    ~/suoni_cingoli/<nome>.wav (es. verde_sinistra.wav) prende il posto della nota.
  - Nel simulatore e senza `aplay` non suona niente (ma nella scatola nera c'è l'evento "Suono: ...").
Interruttore SUONI in ViennaDataConf.py. Prova: python3 ProvaSuoni.py
"""
import math
import os
import queue
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
import wave

# nome del suono -> note (frequenza in Hz, durata in s; frequenza 0 = pausa)
DO, MI, SOL, DO2, MI2, SOL2 = 523, 659, 784, 1047, 1319, 1568
MELODIE = {
    "verde_sinistra": [(MI, 0.09), (SOL, 0.09), (DO2, 0.14)],             # sale
    "verde_destra":   [(DO2, 0.09), (SOL, 0.09), (MI, 0.14)],             # scende
    "dietrofront":    [(SOL, 0.08), (0, 0.04), (SOL, 0.08), (0, 0.04), (SOL, 0.12)],
    "ostacolo":       [(DO, 0.08), (MI, 0.08), (SOL, 0.08), (DO2, 0.2)],
    "rampa":          [(SOL, 0.07), (DO2, 0.12)],
    "altalena":       [(DO2, 0.08), (SOL, 0.08), (DO2, 0.08), (MI2, 0.18)],
    "interruzione":   [(MI2, 0.06)],
    "arena":          [(DO, 0.1), (MI, 0.1), (SOL, 0.1), (DO2, 0.1), (SOL, 0.08), (DO2, 0.25)],
    "pallina":        [(DO2, 0.06), (0, 0.03), (DO2, 0.06)],
    "salvata":        [(SOL, 0.08), (DO2, 0.08), (MI2, 0.08), (SOL2, 0.22)],
    "uscita":         [(SOL, 0.1), (MI, 0.1), (SOL, 0.1), (DO2, 0.2)],
    "segnale":        [(MI2, 0.07), (0, 0.05), (MI2, 0.07), (0, 0.05), (SOL2, 0.2)],   # [FIX 171] dal compagno
    "arrivo":         [(DO, 0.12), (DO, 0.12), (SOL, 0.12), (SOL, 0.12), (DO2, 0.12), (0, 0.06), (DO2, 0.4)],
}

# testo dell'evento (come lo scrive ViennaMonitor) -> suono. La prima riga che corrisponde vince.
EVENTI = [
    (r"verde a SINISTRA", "verde_sinistra"),
    (r"verde a DESTRA", "verde_destra"),
    (r"Doppio verde", "dietrofront"),
    (r"^Ostacolo superato|^FINE OSTACOLO", "ostacolo"),
    (r"^PROBABILE ALTALENA SUPERATA|^Era l'altalena", "altalena"),
    (r"^Tratto inclinato finito", "rampa"),
    (r"^Linea interrotta", "interruzione"),
    (r"^Sono entrato nell'arena", "arena"),
    (r"^Pallina PRESA", "pallina"),
    (r"^Pallina scaricata", "salvata"),                  # dopo lo scarico vero (ScaricaCuoppo, laser del cuoppo vuoto)
    (r"^Uscita confermata", "uscita"),
    (r"^Linea ROSSA: arrivo|^GARA FINITA", "arrivo"),
    (r"^Squadra: ricevuto", "segnale"),                 # [FIX 171] messaggio dal robot compagno
]
_EVENTI = [(re.compile(a, re.I), b) for a, b in EVENTI]

# un suono che NON parte se poco prima ne è partito un altro della stessa prova: (suono, dopo quale, entro quanti s)
# (finita l'altalena il robot torna in piano: "Tratto inclinato finito" non è un'altra rampa)
SILENZI = [("rampa", "altalena", 8.0)]

CARTELLA_TMP = os.path.join("/tmp", "suoni_robot")


def _conf(nome, riserva):
    try:
        import ViennaDataConf as RwdConf
        return getattr(RwdConf, nome, riserva)
    except Exception:
        return riserva


def crea_wav(percorso, note, volume=60, freq_camp=22050):
    """Note semplici (onda quasi quadra, più "da robot", con attacco e rilascio per non fare click)."""
    amp = max(0.0, min(1.0, volume / 100.0)) * 0.6 * 32767
    campioni = bytearray()
    for f, d in note:
        n = int(d * freq_camp)
        for i in range(n):
            if f <= 0:
                v = 0.0
            else:
                x = math.sin(2 * math.pi * f * i / freq_camp)
                v = math.copysign(abs(x) ** 0.4, x)              # tra seno e quadra
            inv = min(1.0, i / (0.005 * freq_camp), (n - i) / (0.01 * freq_camp))
            s = int(amp * v * inv)
            campioni += struct.pack("<hh", s, s)                  # stereo: le 2 casse
    with wave.open(percorso, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(freq_camp)
        w.writeframes(bytes(campioni))


class Suoni:
    def __init__(self):
        self.acceso = bool(_conf("SUONI", True))
        self.dispositivo = str(_conf("SUONI_DISPOSITIVO", "") or "")
        self.pausa = float(_conf("SUONI_PAUSA_S", 1.5))
        self.ultimo = {}
        self.storia = []                    # (istante, nome) dei suoni chiesti (anche nel simulatore)
        self.file = {}
        self.coda = queue.Queue(maxsize=int(_conf("SUONI_CODA", 2)))
        self.simulatore = "finto_hw" in sys.modules
        self.aplay = shutil.which("aplay")
        self.attivo = self.acceso and not self.simulatore and self.aplay is not None
        if self.acceso and not self.simulatore and self.aplay is None:
            print("SUONI: manca il programma 'aplay' (sudo apt install alsa-utils): il robot gara SENZA suoni")
        if self.attivo:
            try:
                self._prepara()
                threading.Thread(target=self._suonatore, daemon=True, name="suoni").start()
            except Exception as e:
                print("SUONI: non riesco a prepararli, il robot gara senza suoni:", e)
                self.attivo = False

    def _prepara(self):
        os.makedirs(CARTELLA_TMP, exist_ok=True)
        propri = os.path.expanduser(str(_conf("SUONI_CARTELLA", "~/suoni_cingoli")))
        vol = _conf("SUONI_VOLUME", 60)
        for nome, note in MELODIE.items():
            mio = os.path.join(propri, nome + ".wav")
            if os.path.isfile(mio):
                self.file[nome] = mio                             # il suono dei ragazzi
                continue
            p = os.path.join(CARTELLA_TMP, f"{nome}_{vol}.wav")
            if not os.path.isfile(p):
                crea_wav(p, note, vol)
            self.file[nome] = p

    def _suonatore(self):
        while True:
            nome = self.coda.get()
            f = self.file.get(nome)
            if not f:
                continue
            cmd = [self.aplay, "-q"] + (["-D", self.dispositivo] if self.dispositivo else []) + [f]
            try:
                subprocess.run(cmd, timeout=3, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass                                              # un suono che non va non deve fermare niente

    def suona(self, nome):
        """Chiede un suono. Non aspetta mai. Restituisce True se è stato chiesto (anche nel simulatore)."""
        if not self.acceso or nome not in MELODIE:
            return False
        adesso = time.time()
        if adesso - self.ultimo.get(nome, -1e9) < self.pausa:
            return False
        for questo, dopo, entro in SILENZI:
            if nome == questo and adesso - self.ultimo.get(dopo, -1e9) < entro:
                return False
        self.ultimo[nome] = adesso
        self.storia.append((adesso, nome))
        del self.storia[:-50]
        if self.attivo:
            try:
                self.coda.put_nowait(nome)
            except queue.Full:
                return False
        return True

    def da_evento(self, testo):
        """Il suono che corrisponde al testo di un evento (e lo suona), oppure None."""
        if not self.acceso:
            return None
        for rx, nome in _EVENTI:
            if rx.search(testo or ""):
                return nome if self.suona(nome) else None
        return None


_unico = []


def Suoni_robot():
    """Un solo oggetto Suoni per tutto il programma."""
    if not _unico:
        _unico.append(Suoni())
    return _unico[0]
