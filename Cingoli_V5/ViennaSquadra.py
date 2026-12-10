"""ViennaSquadra.py  -  COMUNICAZIONE TRA DUE ROBOT (SuperTeam e challenge)

[FIX 171] (Cingoli V4). Lo stesso file serve anche al robot a ruote (ClaudeRob): non dipende dal tipo di robot.

IL PROBLEMA: nelle prove "SuperTeam" il nostro robot viene abbinato A CASO al robot di un'altra squadra (anche straniera)
e i due devono scambiarsi un segnale: "ho finito la mia parte, parti tu". Il robot dell'altra squadra non lo conosciamo:
può avere un Arduino con un HC-05 (Bluetooth), un ESP32 (Wi-Fi o Bluetooth), un Raspberry...
Per questo il nostro robot ascolta e parla IN QUATTRO MODI CONTEMPORANEAMENTE, e i messaggi sono PAROLE SEMPLICI
(es. GO, DONE), una per riga:
  - "udp":  Wi-Fi, pacchetti UDP sulla porta SQUADRA_PORTA (5005). Mandiamo a tutta la rete (broadcast) o all'IP del
            compagno (SQUADRA_COMPAGNO_IP). Il modo più facile per un ESP32 o un altro Raspberry.
  - "tcp":  Wi-Fi, connessione TCP sulla stessa porta: il compagno si collega e scrive righe di testo.
  - "http": Wi-Fi, una pagina web sulla porta SQUADRA_PORTA_HTTP (8080): http://<nostro IP>:8080/GO manda GO al nostro
            robot; http://<nostro IP>:8080/ultimo dice l'ultimo messaggio che abbiamo mandato noi (per chi preferisce
            chiedere). Dal telefono, aprendo http://<nostro IP>:8080/, ci sono i pulsanti (per provare e per i giudici).
  - "bt":   Bluetooth classico (seriale, come un HC-05): o il dispositivo /dev/rfcomm0 (creato con rfcomm, vedi
            SQUADRA_LEGGIMI.md), o la connessione diretta al MAC del compagno (SQUADRA_BT_MAC, canale 1).
  - "spike": [FIX 176] (ClaudeRob V70) un hub LEGO SPIKE (Prime o Essential, anche Robot Inventor / Technic) con il firmware
            PYBRICKS, in Bluetooth BLE. Lo SPIKE fa girare spike_compagno.py (in questa cartella): quello che stampa con
            print() arriva a noi, quello che mandiamo lo legge da stdin. Serve la libreria "bleak"
            (sudo apt install python3-bleak). Con il firmware LEGO originale (app SPIKE) non si può: serve Pybricks.

Regole del robot rispettate: niente aspetta mai per sempre (ogni lettura ha un tempo massimo, i messaggi partono da un
thread), un modo che non funziona (niente Wi-Fi, niente Bluetooth) non ferma gli altri, nel simulatore non si apre
niente (ma i messaggi restano scritti, per le prove). Tutto finisce nella scatola nera ("Squadra: ...").
Prova al banco: python3 ProvaSquadra.py
"""
import json
import os
import queue
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import asyncio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


# [FIX 176] Pybricks (https://pybricks.com): servizio BLE dell'hub e comandi (profilo Pybricks 1.3: stdin/stdout)
PYBRICKS_SERVIZIO = "c5f50001-8280-46da-89f4-6d8051e4aeef"
PYBRICKS_CAR = "c5f50002-8280-46da-89f4-6d8051e4aeef"       # comandi verso l'hub ed eventi dall'hub
PYBRICKS_CMD_AVVIA = 0x01                                     # avvia il programma caricato sull'hub
PYBRICKS_CMD_STDIN = 0x06                                     # testo verso lo stdin del programma
PYBRICKS_EVENTO_STDOUT = 0x01                                 # testo stampato dal programma (print)
NUS_RX = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"              # firmware Pybricks più vecchi: UART Nordic
NUS_TX = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"


def _conf(nome, riserva):
    try:
        import ViennaDataConf as RwdConf
        return getattr(RwdConf, nome, riserva)
    except Exception:
        return riserva


def pulisci(testo):
    """Un messaggio: maiuscolo, senza spazi ai lati, solo caratteri stampabili, al massimo 40."""
    t = "".join(c for c in str(testo) if c.isprintable()).strip().upper()
    return t[:40]


def miei_ip():
    """Gli indirizzi IP di questo Raspberry (da dire al compagno)."""
    ip = set()
    try:
        out = subprocess.run(["hostname", "-I"], capture_output=True, text=True, timeout=2).stdout
        ip.update(x for x in out.split() if "." in x)
    except Exception:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))           # non manda niente: serve solo a sapere l'IP della rete
        ip.add(s.getsockname()[0])
        s.close()
    except Exception:
        pass
    ip.discard("127.0.0.1")
    return sorted(ip)


_locali = {}


def _ip_locale(ip):
    """True se l'IP è di questo Raspberry (per non leggere i nostri stessi messaggi mandati a tutta la rete)."""
    if ip in _locali:
        return _locali[ip]
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind((ip, 0))
        s.close()
        _locali[ip] = True
    except OSError:
        _locali[ip] = False
    return _locali[ip]


class Squadra:
    def __init__(self, annuncia=None, **opzioni):
        o = lambda n, r: opzioni.get(n.lower(), _conf(n, r))
        self.acceso = bool(o("SQUADRA", False))
        self.nome = str(o("SQUADRA_NOME", "ROBOT"))
        self.modi = [m.lower() for m in o("SQUADRA_MODI", ["udp", "tcp", "http", "bt"])]
        self.porta = int(o("SQUADRA_PORTA", 5005))
        self.porta_http = int(o("SQUADRA_PORTA_HTTP", 8080))
        self.compagno_ip = str(o("SQUADRA_COMPAGNO_IP", "") or "")
        self.compagno_porta = int(o("SQUADRA_COMPAGNO_PORTA", 0) or self.porta)
        self.compagno_url = str(o("SQUADRA_COMPAGNO_URL", "") or "")
        self.bt_porta = str(o("SQUADRA_BT_PORTA", "/dev/rfcomm0") or "")
        self.bt_mac = str(o("SQUADRA_BT_MAC", "") or "")
        self.bt_baud = int(o("SQUADRA_BT_BAUD", 9600))
        self.ripeti = max(1, int(o("SQUADRA_RIPETI", 3)))
        self.bottoni = [pulisci(x) for x in o("SQUADRA_PAROLE", ["GO", "DONE", "STOP"])]
        self.spike_nome = str(o("SQUADRA_SPIKE_NOME", "") or "")      # [FIX 176] nome dell'hub ("" = il primo Pybricks)
        self.spike_mac = str(o("SQUADRA_SPIKE_MAC", "") or "")        # [FIX 176] oppure il suo indirizzo
        self.spike_avvia = bool(o("SQUADRA_SPIKE_AVVIA", True))       # [FIX 176] collegati, fai partire il suo programma
        self._spike_coda = queue.Queue(maxsize=20)   # [FIX 176] righe da mandare allo SPIKE (le spedisce il suo thread)
        self._spike_pronto = False
        self.annuncia = annuncia                     # funzione(testo) per la scatola nera (ViennaMonitor.evento)
        self.simulatore = "finto_hw" in sys.modules
        self.attivo = self.acceso and not self.simulatore
        self._lock = threading.Lock()
        self.ricevuti = []                           # [istante, testo, da_dove, consumato]
        self.mandati = []                            # [istante, testo]
        self.stato_modi = {}                         # modo -> testo ("ascolto porta 5005", "errore: ...")
        self._coda = queue.Queue(maxsize=20)
        self._clienti_tcp = []
        self._bt = None                              # oggetto con .write() (seriale o socket Bluetooth)
        self._ultimo_dup = {}
        if self.attivo:
            self._avvia()

    # ------------------------------------------------------------------ avvio
    def _thread(self, f, nome):
        threading.Thread(target=f, daemon=True, name="squadra-" + nome).start()

    def _avvia(self):
        if "udp" in self.modi:
            self._thread(self._ascolta_udp, "udp")
        if "tcp" in self.modi:
            self._thread(self._ascolta_tcp, "tcp")
        if "http" in self.modi:
            self._thread(self._ascolta_http, "http")
        if "bt" in self.modi:
            self._thread(self._ascolta_bt, "bt")
        if "spike" in self.modi:
            self._thread(self._ascolta_spike, "spike")      # [FIX 176]
        self._thread(self._postino, "manda")

    def _di(self, testo):
        if self.annuncia:
            try:
                self.annuncia("Squadra: " + testo)
            except Exception:
                pass

    # ------------------------------------------------------------------ ricevere
    def _arrivato(self, testo, da):
        for riga in re.split(r"[\r\n;]+", str(testo)):
            t = pulisci(riga)
            if not t:
                continue
            adesso = time.time()
            # lo stesso messaggio entro 1,5 s, da QUALSIASI canale, conta una volta sola: in UDP parte 3 volte, e il
            # compagno può mandarlo insieme in UDP e in TCP (come facciamo noi)
            if adesso - self._ultimo_dup.get(t, -1e9) < 1.5:
                continue
            self._ultimo_dup[t] = adesso
            with self._lock:
                self.ricevuti.append([adesso, t, da, False])
                del self.ricevuti[:-50]
            self._di(f"ricevuto '{t}' ({da})")

    def _ascolta_udp(self):
        while True:
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.bind(("", self.porta))
                s.settimeout(0.5)
                self.stato_modi["udp"] = f"ascolto porta {self.porta}"
                while True:
                    try:
                        dati, (ip, porta) = s.recvfrom(512)
                    except socket.timeout:
                        continue
                    if porta == self.porta and _ip_locale(ip):
                        continue                     # è il nostro stesso messaggio, mandato a tutta la rete
                    self._arrivato(dati.decode(errors="ignore"), f"udp {ip}")
            except Exception as e:
                self.stato_modi["udp"] = f"errore: {e}"
                time.sleep(3)

    def _ascolta_tcp(self):
        while True:
            try:
                srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                srv.bind(("", self.porta))
                srv.listen(4)
                srv.settimeout(1.0)
                self.stato_modi["tcp"] = f"ascolto porta {self.porta}"
                while True:
                    try:
                        c, (ip, _) = srv.accept()
                    except socket.timeout:
                        continue
                    self._thread(lambda c=c, ip=ip: self._cliente_tcp(c, ip), "tcp-cliente")
            except Exception as e:
                self.stato_modi["tcp"] = f"errore: {e}"
                time.sleep(3)

    def _cliente_tcp(self, c, ip):
        c.settimeout(1.0)
        with self._lock:
            self._clienti_tcp.append(c)
        self._di(f"collegato in TCP: {ip}")
        buf = ""
        try:
            while True:
                try:
                    dati = c.recv(256)
                except socket.timeout:
                    if buf:                          # riga senza "a capo" da più di 1 s: vale lo stesso
                        self._arrivato(buf, f"tcp {ip}")
                        buf = ""
                    continue
                if not dati:
                    break
                buf += dati.decode(errors="ignore")
                while "\n" in buf:
                    riga, buf = buf.split("\n", 1)
                    self._arrivato(riga, f"tcp {ip}")
        except Exception:
            pass
        finally:
            with self._lock:
                if c in self._clienti_tcp:
                    self._clienti_tcp.remove(c)
            try:
                c.close()
            except Exception:
                pass

    def _ascolta_http(self):
        squadra = self

        class Pagina(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _rispondi(self, codice, corpo, tipo="text/plain; charset=utf-8"):
                b = corpo.encode()
                self.send_response(codice)
                self.send_header("Content-Type", tipo)
                self.send_header("Content-Length", str(len(b)))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                u = urllib.parse.urlparse(self.path)
                q = urllib.parse.parse_qs(u.query)
                parte = urllib.parse.unquote(u.path.strip("/"))
                ip = self.client_address[0]
                if parte == "" and not q:
                    return self._rispondi(200, squadra.pagina(), "text/html; charset=utf-8")
                if parte in ("ultimo", "last"):
                    with squadra._lock:
                        u_m = squadra.mandati[-1][1] if squadra.mandati else ""
                    return self._rispondi(200, u_m + "\n")
                if parte in ("stato", "status"):
                    return self._rispondi(200, json.dumps(squadra.stato(), ensure_ascii=False),
                                          "application/json; charset=utf-8")
                if parte in ("noi", "send") and "m" in q:
                    squadra.manda(q["m"][0])         # pulsanti della pagina: manda il messaggio AL COMPAGNO
                    return self._rispondi(200, "OK " + pulisci(q["m"][0]) + "\n")
                msg = q.get("m", [parte])[0]         # /GO oppure /?m=GO oppure /msg?m=GO
                if parte in ("msg", "m"):
                    msg = q.get("m", [""])[0]
                if pulisci(msg):
                    squadra._arrivato(msg, f"http {ip}")
                    return self._rispondi(200, "OK " + pulisci(msg) + "\n")
                return self._rispondi(400, "?\n")

            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0) or 0)
                corpo = self.rfile.read(min(n, 512)).decode(errors="ignore") if n else ""
                squadra._arrivato(corpo, f"http {self.client_address[0]}")
                self._rispondi(200, "OK\n")

        while True:
            try:
                srv = ThreadingHTTPServer(("", self.porta_http), Pagina)
                srv.daemon_threads = True
                srv.timeout = 1.0
                self.stato_modi["http"] = f"pagina sulla porta {self.porta_http}"
                srv.serve_forever(poll_interval=0.5)
            except Exception as e:
                self.stato_modi["http"] = f"errore: {e}"
                time.sleep(3)

    def _ascolta_bt(self):
        while True:
            conn = None
            try:
                if self.bt_mac and hasattr(socket, "AF_BLUETOOTH"):
                    conn = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
                    conn.settimeout(5.0)
                    conn.connect((self.bt_mac, int(_conf("SQUADRA_BT_CANALE", 1))))
                    conn.settimeout(0.3)
                    leggi = lambda: conn.recv(256)
                    self._bt = conn.send
                    self.stato_modi["bt"] = f"collegato a {self.bt_mac}"
                elif self.bt_porta and os.path.exists(self.bt_porta):
                    import serial
                    conn = serial.Serial(self.bt_porta, self.bt_baud, timeout=0.3)
                    leggi = lambda: conn.read(256)
                    self._bt = conn.write
                    self.stato_modi["bt"] = f"seriale {self.bt_porta}"
                else:
                    self.stato_modi["bt"] = (f"aspetto {self.bt_porta} (rfcomm)" if not self.bt_mac
                                             else "questo Python non ha il Bluetooth")
                    time.sleep(2)
                    continue
                self._di(self.stato_modi["bt"])
                buf, t_buf = "", time.time()
                while True:
                    try:
                        dati = leggi()
                    except socket.timeout:
                        dati = b""
                    if dati:
                        buf += dati.decode(errors="ignore")
                        t_buf = time.time()
                        while "\n" in buf:
                            riga, buf = buf.split("\n", 1)
                            self._arrivato(riga, "bt")
                    elif buf and time.time() - t_buf > 0.3:
                        self._arrivato(buf, "bt")     # compagno che manda solo lettere, senza "a capo" (es. 'G')
                        buf = ""
            except Exception as e:
                self.stato_modi["bt"] = f"errore: {e}"
            finally:
                self._bt = None
                try:
                    if conn is not None:
                        conn.close()
                except Exception:
                    pass
            time.sleep(3)

    # ------------------------------------------------------------------ [FIX 176] LEGO SPIKE con Pybricks (BLE)
    def _ascolta_spike(self):
        try:
            import bleak                              # noqa: F401
        except ImportError:
            self.stato_modi["spike"] = "manca la libreria bleak: sudo apt install python3-bleak"
            return
        while True:
            try:
                asyncio.run(self._spike_giro())
            except Exception as e:
                if isinstance(e, FileNotFoundError) or "bluez" in str(e).lower() or "dbus" in str(e).lower():
                    self.stato_modi["spike"] = f"Bluetooth non disponibile (acceso? sudo systemctl start bluetooth): {e}"
                else:
                    self.stato_modi["spike"] = f"errore: {e}"
            self._spike_pronto = False
            time.sleep(3)

    async def _spike_giro(self):
        """Un giro: cerca l'hub, si collega, ascolta e manda finché resta collegato."""
        from bleak import BleakClient, BleakScanner
        cerca = self.spike_mac or self.spike_nome or "il primo hub Pybricks"
        self.stato_modi["spike"] = f"cerco lo SPIKE ({cerca})"
        if self.spike_mac:
            hub = await BleakScanner.find_device_by_address(self.spike_mac, timeout=8.0)
        else:
            def adatto(dev, adv):
                nome = (adv.local_name or dev.name or "")
                if self.spike_nome:
                    return nome.strip().lower() == self.spike_nome.strip().lower()
                return PYBRICKS_SERVIZIO in [u.lower() for u in (adv.service_uuids or [])]
            hub = await BleakScanner.find_device_by_filter(adatto, timeout=8.0)
        if hub is None:
            return
        nome_hub = hub.name or self.spike_mac or "SPIKE"
        buf = [""]
        uso = {"pybricks": None}

        def notifica(_car, dati):
            dati = bytes(dati)
            if uso["pybricks"]:
                if not dati or dati[0] != PYBRICKS_EVENTO_STDOUT:
                    return                            # stato dell'hub, non testo
                dati = dati[1:]
            buf[0] += dati.decode(errors="ignore")
            while "\n" in buf[0]:
                riga, buf[0] = buf[0].split("\n", 1)
                self._arrivato(riga, "spike")

        async with BleakClient(hub, timeout=10.0) as hubc:
            caratteristiche = {c.uuid.lower() for srv in hubc.services for c in srv.characteristics}
            if PYBRICKS_CAR in caratteristiche:      # firmware Pybricks 3.3 e dopo: stdin/stdout nel servizio Pybricks
                uso["pybricks"], ascolto, scrivo, prima = True, PYBRICKS_CAR, PYBRICKS_CAR, bytes([PYBRICKS_CMD_STDIN])
            elif NUS_TX in caratteristiche:          # Pybricks più vecchio: servizio "UART" Nordic
                uso["pybricks"], ascolto, scrivo, prima = False, NUS_TX, NUS_RX, b""
            else:
                self.stato_modi["spike"] = f"{nome_hub}: non è un hub con Pybricks"
                await asyncio.sleep(5)
                return
            await hubc.start_notify(ascolto, notifica)
            if self.spike_avvia and uso["pybricks"]:
                try:                                   # fa partire il programma caricato sull'hub
                    await hubc.write_gatt_char(PYBRICKS_CAR, bytes([PYBRICKS_CMD_AVVIA]), response=True)
                except Exception:
                    pass
            self.stato_modi["spike"] = f"collegato a {nome_hub}"
            self._spike_pronto = True
            self._di(f"collegato allo SPIKE {nome_hub}")
            while hubc.is_connected:
                try:
                    riga = self._spike_coda.get_nowait()
                except queue.Empty:
                    await asyncio.sleep(0.05)
                    continue
                await hubc.write_gatt_char(scrivo, prima + riga, response=True)
            self._spike_pronto = False
            self._di(f"SPIKE {nome_hub} scollegato")

    # ------------------------------------------------------------------ mandare
    def manda(self, testo):
        """Manda un messaggio al compagno in tutti i modi accesi. NON aspetta mai (lo spedisce un thread)."""
        t = pulisci(testo)
        if not t or not self.acceso:
            return False
        with self._lock:
            self.mandati.append([time.time(), t])
            del self.mandati[:-50]
        if not self.attivo:
            self._di(f"mandato '{t}' (simulatore: solo scritto)")
            return True
        try:
            self._coda.put_nowait(t)
        except queue.Full:
            return False
        return True

    def _postino(self):
        while True:
            t = self._coda.get()
            fatti = []
            riga = (t + "\n").encode()
            if "udp" in self.modi:
                try:
                    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                    dove = (self.compagno_ip or "255.255.255.255", self.compagno_porta)
                    for i in range(self.ripeti):
                        s.sendto(riga, dove)
                        if i + 1 < self.ripeti:
                            time.sleep(0.15)
                    s.close()
                    fatti.append("udp")
                except Exception:
                    pass
            if "tcp" in self.modi:
                with self._lock:
                    clienti = list(self._clienti_tcp)
                for c in clienti:                    # chi si è collegato a noi
                    try:
                        c.sendall(riga)
                        fatti.append("tcp")
                    except Exception:
                        pass
                if self.compagno_ip:                 # e il server TCP del compagno, se c'è
                    try:
                        with socket.create_connection((self.compagno_ip, self.compagno_porta), timeout=0.5) as c:
                            c.sendall(riga)
                        fatti.append("tcp->compagno")
                    except Exception:
                        pass
            if "http" in self.modi and self.compagno_url:
                try:
                    url = self.compagno_url.replace("{m}", urllib.parse.quote(t))
                    urllib.request.urlopen(url, timeout=1.0).read(64)
                    fatti.append("http")
                except Exception:
                    pass
            if "bt" in self.modi and self._bt is not None:
                try:
                    self._bt(riga)
                    fatti.append("bt")
                except Exception:
                    pass
            if "spike" in self.modi and self._spike_pronto:          # [FIX 176]
                try:
                    self._spike_coda.put_nowait(riga)
                    fatti.append("spike")
                except queue.Full:
                    pass
            self._di(f"mandato '{t}' ({', '.join(dict.fromkeys(fatti)) or 'NESSUN canale pronto'})")

    # ------------------------------------------------------------------ usare i messaggi
    def ricevuto(self, parola, consuma=True):
        """True se è arrivata la parola (anche PRIMA di chiederla) e non è ancora stata usata."""
        p = {pulisci(x) for x in (parola if isinstance(parola, (list, tuple, set)) else [parola])}
        trovato = False
        with self._lock:
            for r in self.ricevuti:
                if not r[3] and r[1] in p:
                    trovato = True
                    if consuma:
                        r[3] = True                  # tutte le copie: la parola si usa una volta
        return trovato

    def aspetta(self, parola, tempo_max, continua=None):
        """Aspetta la parola al massimo tempo_max secondi. continua(): se restituisce False si smette (es. switch
        spento). Restituisce True (arrivata), False (tempo finito o interrotto)."""
        t0 = time.time()
        while time.time() - t0 < tempo_max:
            if self.ricevuto(parola):
                return True
            if continua is not None and not continua():
                return False
            time.sleep(0.05)
        return False

    def azzera(self):
        """Dimentica i messaggi arrivati (es. all'inizio di una gara nuova)."""
        with self._lock:
            for r in self.ricevuti:
                r[3] = True

    def da_evento(self, testo):
        """Se l'evento corrisponde a una riga di SQUADRA_EVENTI, manda il suo messaggio. Restituisce il messaggio."""
        if not self.acceso or str(testo).startswith("Squadra: "):
            return None
        for rx, msg in _conf("SQUADRA_EVENTI", []):
            try:
                if re.search(rx, testo, re.I):
                    self.manda(msg)
                    return msg
            except re.error:
                pass
        return None

    def stato(self):
        with self._lock:
            return {"nome": self.nome, "attivo": self.attivo, "ip": miei_ip() if self.attivo else [],
                    "modi": dict(self.stato_modi),
                    "ricevuti": [[round(t, 1), m, d] for t, m, d, _ in self.ricevuti[-10:]],
                    "mandati": [[round(t, 1), m] for t, m in self.mandati[-10:]]}

    def pagina(self):
        st = self.stato()
        bott = "".join(f'<button onclick="fetch(\'/noi?m={b}\').then(()=>location.reload())">{b}</button> '
                       for b in self.bottoni)
        ric = "".join(f"<li>{time.strftime('%H:%M:%S', time.localtime(t))} <b>{m}</b> ({d})</li>"
                      for t, m, d in reversed(st["ricevuti"]))
        man = "".join(f"<li>{time.strftime('%H:%M:%S', time.localtime(t))} <b>{m}</b></li>"
                      for t, m in reversed(st["mandati"]))
        modi = "".join(f"<li>{k}: {v}</li>" for k, v in st["modi"].items())
        ip = ", ".join(st["ip"]) or "?"
        return f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{self.nome}</title><style>body{{font-family:sans-serif;margin:1em}}button{{font-size:1.4em;margin:.2em;
padding:.4em 1em}}code{{background:#eee;padding:0 .3em}}</style></head><body>
<h2>Robot {self.nome}</h2>
<p>IP: <b>{ip}</b>. To send us a word / Per mandarci una parola: <code>http://{ip}:{self.porta_http}/GO</code>,
UDP or TCP port <code>{self.porta}</code>, one word per line.</p>
<p>Send to the partner robot / Manda al robot compagno: {bott}</p>
<h3>Received / Ricevuti</h3><ul>{ric or "<li>-</li>"}</ul>
<h3>Sent / Mandati</h3><ul>{man or "<li>-</li>"}</ul>
<h3>Channels / Canali</h3><ul>{modi}</ul>
<p><a href="/">refresh / aggiorna</a></p></body></html>"""


_unico = []


def Squadra_robot(annuncia=None):
    """Un solo oggetto Squadra per tutto il programma (lo usano RwdFoto e ViennaMonitor)."""
    if not _unico:
        _unico.append(Squadra(annuncia=annuncia))
    elif annuncia and not _unico[0].annuncia:
        _unico[0].annuncia = annuncia
    return _unico[0]
