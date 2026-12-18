#!/usr/bin/env python3
# =====================================================================================================================
#  BIOS DEL ROBOT (V69, FIX 175, 10/12). Idea del prof: una schermata come il "Setup" dei vecchi computer, che parte
#  all'accensione del robot, da cui:
#    - si lancia una versione di Cingoli (con un conto alla rovescia: se nessuno tocca la tastiera parte da sola la
#      versione di gara, come prima con avvia_ultima_versione.sh);
#    - si accendono e si spengono gli interruttori vero/falso di ViennaDataConf.py SENZA toccare il codice: si scrivono in
#      impostazioni.json nella cartella della versione, e dalla V69 il programma li applica e li scrive nella scatola nera;
#    - si sceglie la versione di gara, si controllano i pezzi (Arduino, camere), si guardano le ultime scatole nere.
#  Non cancella niente: "Ripristina" rinomina impostazioni.json in impostazioni.json.bak.
#
#  Uso:  python3 ~/bios.py               (all'accensione: vedi Raspberry/LEGGIMI.md)
#        python3 ~/bios.py --subito      (niente conto alla rovescia: va diretto al menu)
#        python3 ~/bios.py --secondi 10  (conto alla rovescia di 10 s)
#  Tasti: frecce, Invio, Esc (indietro), numeri del menu, F10 o S (salva), Q (esci al terminale).
#  (1.2, 11/12) Mentre gira il programma del robot, F2 (o Ctrl+B, 1.5) lo ferma come Ctrl+C (motori fermi, scatola nera chiusa) e torna
#  al BIOS. Il programma gira in un terminale "di mezzo" (pty): il BIOS passa tutto lo schermo e tutti i tasti, tranne F2.
#  Serve un terminale di almeno 80 x 24 (la cabina usa 120 x 40) in UTF-8.
# =====================================================================================================================
import curses
import glob
import json
import os
import re
import subprocess
import sys
import time
import hashlib
import textwrap

VERSIONE_BIOS = "1.8"   # 1.1 (V70): SuperTeam; 1.2 (11/12): F2; 1.3: finestra grande; 1.4: UTF-8; 1.5: anche Ctrl+B;
                        # 1.6 (14/12): spiegazioni semplici degli interruttori (interruttori_spiegati.json);
                        # 1.7 (15/12): versioni col punto (Cingoli_V7.1);
                        # 1.8 (17/12): esempi ACCESO/SPENTO nelle spiegazioni, tasto I = spiegazione intera
CASA = os.environ.get("CASA_ROBOT", "/home/pi" if os.path.isdir("/home/pi") else os.path.expanduser("~"))
CARTELLA_SCATOLE = os.path.join(CASA, "OneDrive", "ScatolaNera")
MODELLI = ["best_ncnn_model_Cross3", "best_ncnn_model_PalCol3", "best_ncnn_model_TrianFull3", "best_ncnn_model_Exit3"]
SECONDI_ATTESA = 5

# Gruppi degli interruttori: si riconoscono dall'inizio del nome (il primo che corrisponde vince)
GRUPPI = [
    ("Cingoli, cuoppo, giroscopio", ("CINGOLI", "GY511", "ROTTA_FUSA", "CUOPPO", "SCARICO_DI_SCHIENA", "PRESA_COL_LASER")),   # robot coi cingoli
    ("Suoni", ("SUONI",)),                                                                                    # robot coi cingoli
    ("Ostacolo", ("OST_",)),
    ("Linea, verdi, incroci", ("VERDE_", "CONTROLLO_VERDE", "DIETRO_", "INCROCI_", "RECUPERO_", "GAP_", "OSCILLA_",
                               "CURVA_")),
    ("Salite, altalena, muso", ("FINE_SALITA", "ALTALENA", "IMPENNATA", "ROLLIO")),
    ("Ingresso dell'arena", ("INGRESSO_", "ARGENTO_", "GAP_ARGENTO")),
    ("Arena e palline", ("ARENA_", "RICERCA_", "PALLINA_", "LOP_", "AZZERA_", "SCARICO_")),
    ("Uscita dall'arena", ("USCITA_", "PARETE_")),
    ("Arrivo", ("ARRIVO_", "FERMO_DOPO", "FESTA")),
    ("Arduino e sensori", ("ARDUINO_", "LASER_", "BUSSOLA_", "SWITCH_")),
    ("Camere e luce", ("CAM_", "BLOCCA_ESPOSIZIONE", "LUCE_", "SALVA_FOTO")),
    ("Cabina e scatola nera", ("PANNELLO", "FINESTRE_", "CABINA_", "SCATOLA_", "CRUSCOTTO", "DEBUG", "UN_SOLO")),
    ("SuperTeam", ("SQUADRA",)),
]
ESCLUSI = {"BIOS_IMPOSTAZIONI"}

RE_BOOL = re.compile(r"^([A-Z][A-Z0-9_]*)\s*=\s*(True|False)\b\s*(#.*)?$")
RE_FIX = re.compile(r"\[FIX ([0-9][0-9/ ,\-]*)\]")


# ---------------------------------------------------------------------------------------------------------------------
#  Le versioni sul robot
# ---------------------------------------------------------------------------------------------------------------------
def numero(nome):
    """(1.7) V7 = (7, 0), V7.1 = (7, 1): dal 15/12 le versioni possono avere il punto. (-1,) = non è una versione."""
    m = re.match(r"^Cingoli_V(\d+)(?:\.(\d+))?$", nome)
    return (int(m.group(1)), int(m.group(2) or 0)) if m else (-1,)


def versioni():
    """Le cartelle Cingoli_V<n> con RwdFoto.py, dalla più alta."""
    tutte = [os.path.basename(p) for p in glob.glob(os.path.join(CASA, "Cingoli_V*"))]
    tutte = [n for n in tutte if numero(n) >= (0,) and os.path.isfile(os.path.join(CASA, n, "RwdFoto.py"))]
    return sorted(tutte, key=numero, reverse=True)


def impronta(nome):
    """Come avvia_ultima_versione.sh e la scatola nera: sha256 di nome+contenuto dei .py in ordine."""
    h = hashlib.sha256()
    cartella = os.path.join(CASA, nome)
    try:
        for f in sorted(os.listdir(cartella)):
            if f.endswith(".py"):
                h.update(f.encode())
                with open(os.path.join(cartella, f), "rb") as fp:
                    h.update(fp.read())
    except OSError:
        return "?"
    return h.hexdigest()[:16]


def modello_buono(percorso):
    try:
        return (os.path.getsize(os.path.join(percorso, "model.ncnn.bin")) > 1_000_000
                and os.path.getsize(os.path.join(percorso, "model.ncnn.param")) > 1000)
    except OSError:
        return False


def modelli_ok(nome):
    return sum(modello_buono(os.path.join(CASA, nome, m)) for m in MODELLI)


def fissata():
    try:
        with open(os.path.join(CASA, "Cingoli_FISSA"), encoding="utf-8") as f:
            n = f.readline().strip()
        return n if os.path.isfile(os.path.join(CASA, n, "RwdFoto.py")) else None
    except OSError:
        return None


def versione_di_gara():
    v = versioni()
    return fissata() or (v[0] if v else None)


def legge_dalla_v69(nome):
    """Dalla V69 (FIX 175) il programma legge impostazioni.json."""
    try:
        with open(os.path.join(CASA, nome, "ViennaDataConf.py"), encoding="utf-8") as f:
            return "impostazioni.json" in f.read()
    except OSError:
        return False


# ---------------------------------------------------------------------------------------------------------------------
#  Gli interruttori di una versione (si LEGGE il file, non lo si esegue)
# ---------------------------------------------------------------------------------------------------------------------
def gruppo_di(nome):
    """(1.6) Vince l'inizio piu' lungo: GAP_ARGENTO_CONTROLLO va nell'ingresso, GAP_SEGUI_... nella linea."""
    migliore, lung = "Altro", 0
    for titolo, inizi in GRUPPI:
        for inizio in inizi:
            if nome.startswith(inizio) and len(inizio) > lung:
                migliore, lung = titolo, len(inizio)
    return migliore


def leggi_spiegazioni():
    """(1.6) Spiegazioni semplici, scritte per la squadra, in interruttori_spiegati.json (accanto a bios.py o in CASA).
    Una voce per interruttore: cosa, acceso, esempio_acceso, spento, esempio_spento, spegni_se, consiglio. Se il file o la voce mancano: il commento del
    codice, come prima. Il file non e' codice del robot: si corregge senza fare una versione nuova."""
    for cartella in (os.path.dirname(os.path.abspath(__file__)), CASA):
        try:
            with open(os.path.join(cartella, "interruttori_spiegati.json"), encoding="utf-8") as f:
                dati = json.load(f)
            if isinstance(dati, dict):
                return {k: v for k, v in dati.items() if isinstance(v, dict)}
        except (OSError, ValueError):
            continue
    return {}


def righe_spiegazione(v, larg):
    """(1.8) Le righe della spiegazione di un interruttore, come (etichetta, testo, stile): cosa fa, ACCESO = e un esempio,
    SPENTO = e un esempio, quando cambiarlo, consiglio. Senza spiegazione semplice: il commento del codice."""
    sp = v.get("semplice") or {}
    if not sp.get("cosa"):
        return [("", r, "fondo") for r in a_capo(v["descr"], larg)]
    pezzi = [("", sp.get("cosa", ""), "fondo", True),
             ("ACCESO = ", sp.get("acceso", ""), "verde", False),
             ("  Esempio: ", sp.get("esempio_acceso", ""), "ciano", True),
             ("SPENTO = ", sp.get("spento", ""), "rosso", False),
             ("  Esempio: ", sp.get("esempio_spento", ""), "ciano", True),
             ("Cambialo se: ", sp.get("spegni_se", ""), "ciano", True),
             ("Consiglio: ", sp.get("consiglio", ""), "giallo", True)]
    righe = []
    for etichetta, testo, stile, vuota_dopo in pezzi:
        if not testo:
            continue
        rientro = " " * (len(etichetta) - len(etichetta.lstrip()))
        for n, r in enumerate(textwrap.wrap(etichetta.strip() + " " + testo if etichetta else testo, max(10, larg - len(rientro)))):
            if n == 0 and etichetta:
                righe.append((rientro + etichetta.strip(), r[len(etichetta.strip()):], stile))
            else:
                righe.append(("", rientro + r, "fondo"))
        if vuota_dopo:
            righe.append(("", "", "fondo"))
    while righe and not righe[-1][1] and not righe[-1][0]:
        righe.pop()
    return righe


def aiuto_interruttore(S, v, y, x, larg, y_max):
    """Scrive la spiegazione nel riquadro AIUTO, dalla riga y fino a y_max esclusa. (1.8) Se non ci sta, l'ultima riga
    dice di premere I (la pagina con tutta la spiegazione). Restituisce la riga dopo l'ultima scritta."""
    righe = righe_spiegazione(v, larg)
    for i, (etichetta, testo, stile) in enumerate(righe):
        if y >= y_max - 1 and i < len(righe) - 1:
            S.scrivi(y, x, "... continua: premi I per tutta la spiegazione", "giallo")
            return y + 1
        if etichetta:
            S.scrivi(y, x, etichetta, stile)
        S.scrivi(y, x + len(etichetta), testo)
        y += 1
    return y


def pagina_spiegazione(S, v, valori):
    """(1.8) Tasto I: tutta la spiegazione di un interruttore su una pagina intera (anche gli esempi)."""
    S.base(f"Spiegazione di {v['nome']}", [("un tasto qualsiasi", "torna agli interruttori")])
    H, W = S.dim
    S.cornice(3, 1, H - 5, W - 2, v["nome"] + (f"  (FIX {v['fix']})" if v["fix"] else ""))
    y = aiuto_interruttore(S, v, 5, 4, W - 8, H - 6)
    S.scrivi(H - 5, 4, f"Nel codice: {'ACCESO' if v['codice'] else 'SPENTO'}      "
                       f"Adesso: {'ACCESO' if valori[v['nome']] else 'SPENTO'}", "ciano")
    S.scr.refresh()
    S.scr.getch()


def leggi_interruttori(nome):
    """Elenco di dict {nome, codice, fix, descr, gruppo, riga} in ordine di gruppo e di file."""
    percorso = os.path.join(CASA, nome, "ViennaDataConf.py")
    try:
        with open(percorso, encoding="utf-8") as f:
            righe = f.read().splitlines()
    except OSError:
        return []
    elenco = []
    spiegate = leggi_spiegazioni()
    for i, riga in enumerate(righe):
        m = RE_BOOL.match(riga)
        if not m or m.group(1) in ESCLUSI:
            continue
        testo = (m.group(3) or "").lstrip("#").strip()
        j = i + 1                                    # commento che continua sulle righe sotto (rientrate)
        while j < len(righe) and re.match(r"^\s+#", righe[j]):
            testo += " " + righe[j].strip().lstrip("#").strip()
            j += 1
        if not testo:                                # niente commento sulla riga: quello subito sopra
            sopra = []
            k = i - 1
            while k >= 0 and righe[k].startswith("#") and len(sopra) < 3:
                sopra.insert(0, righe[k].lstrip("#").strip())
                k -= 1
            testo = " ".join(sopra)
        fix = RE_FIX.search(testo)
        testo = RE_FIX.sub("", testo).strip()
        testo = re.sub(r"^interruttore\s*:\s*", "", testo, flags=re.I).strip()
        elenco.append({"nome": m.group(1), "codice": m.group(2) == "True", "fix": fix.group(1).strip() if fix else "",
                       "descr": testo or "(nessuna spiegazione nel codice)", "gruppo": gruppo_di(m.group(1)),
                       "riga": i + 1, "semplice": spiegate.get(m.group(1), {})})
    ordine = [g for g, _ in GRUPPI] + ["Altro"]
    elenco.sort(key=lambda x: (ordine.index(x["gruppo"]), x["riga"]))
    return elenco


def file_impostazioni(nome):
    return os.path.join(CASA, nome, "impostazioni.json")


def leggi_impostazioni(nome):
    """Tutto impostazioni.json della versione (interruttori e impostazioni della squadra)."""
    try:
        with open(file_impostazioni(nome), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def salva_impostazioni(nome, valori, codice):
    """Aggiorna impostazioni.json con 'valori' ({nome: valore}): chi torna uguale al codice ('codice' = {nome: valore del
    codice}) si toglie, le altre voci del file restano. File vuoto = si mette da parte (.bak). Restituisce quante voci
    restano diverse dal codice."""
    tutto = leggi_impostazioni(nome)
    for n, v in valori.items():
        if n in codice and v == codice[n]:
            tutto.pop(n, None)
        else:
            tutto[n] = v
    percorso = file_impostazioni(nome)
    if not tutto:
        if os.path.exists(percorso):
            os.replace(percorso, percorso + ".bak")
        return 0
    tmp = percorso + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(tutto, f, indent=1, sort_keys=True, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, percorso)
    with open(os.path.join(CASA, "bios.log"), "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%d/%m %H:%M:%S')} {nome}: {json.dumps(tutto, sort_keys=True, ensure_ascii=False)}\n")
    return len(tutto)


def cambiati(nome):
    """Quante impostazioni di questa versione il BIOS ha cambiato (solo quelle che esistono davvero nel codice)."""
    imp = leggi_impostazioni(nome)
    if not imp:
        return 0
    codice = {x["nome"]: x["codice"] for x in leggi_interruttori(nome)}
    codice.update({k: v["codice"] for k, v in leggi_squadra(nome).items()})
    return sum(1 for k, v in imp.items() if k in codice and v != codice[k])


# ---------------------------------------------------------------------------------------------------------------------
#  [V70] SuperTeam: le impostazioni SQUADRA_* di una versione (lette con ast, senza eseguire il file)
# ---------------------------------------------------------------------------------------------------------------------
CAMPI_SQUADRA = [
    # (nome, etichetta, spiegazione)
    ("SQUADRA", "Comunicazione col compagno", "ACCESO solo nelle prove a squadre (SuperTeam, challenge): apre le porte "
     "Wi-Fi e il Bluetooth. Nelle gare normali SPENTO."),
    ("CANALE:udp", "Canale Wi-Fi UDP", "Pacchetti UDP sulla porta della squadra (5005): il più facile per un ESP32 o un "
     "Raspberry. Mandiamo a tutta la rete o all'IP del compagno."),
    ("CANALE:tcp", "Canale Wi-Fi TCP", "Il compagno si collega alla nostra porta TCP e scrive una parola per riga."),
    ("CANALE:http", "Canale pagina web", "http://<nostro IP>:8080/GO manda GO al robot; dal telefono la pagina ha i "
     "pulsanti. Se il compagno vuole una richiesta web: 'URL del compagno'."),
    ("CANALE:bt", "Canale Bluetooth classico", "Come un HC-05/HC-06: MAC del compagno qui sotto, oppure /dev/rfcomm0."),
    ("CANALE:spike", "Canale LEGO SPIKE (BLE)", "Hub LEGO SPIKE Prime/Essential con il firmware Pybricks e il programma "
     "spike_compagno.py (nella cartella della versione). Serve la libreria bleak."),
    ("SQUADRA_NOME", "Nome del nostro robot", "Si vede sulla pagina web."),
    ("SQUADRA_ASPETTA_PARTENZA", "Parola per partire", "Se c'è (es. GO): acceso lo switch il robot aspetta questa parola "
     "dal compagno prima di partire (vale anche se è arrivata prima). Vuota = parte subito."),
    ("SQUADRA_ASPETTA_MAX_S", "Attesa massima (s)", "Mai aspettare per sempre: dopo tanti secondi senza la parola..."),
    ("SQUADRA_PARTI_DOPO_MAX", "...e poi parto lo stesso", "ACCESO = finita l'attesa parte lo stesso; SPENTO = resta fermo."),
    ("SQUADRA_COMPAGNO_IP", "IP del compagno", "Vuoto = UDP a tutta la rete. Con l'IP, UDP e TCP vanno solo a lui."),
    ("SQUADRA_COMPAGNO_PORTA", "Porta del compagno", "0 = la nostra."),
    ("SQUADRA_COMPAGNO_URL", "URL del compagno", "Se il compagno vuole una richiesta web, es. http://192.168.4.1/go?m={m} "
     "({m} = la parola)."),
    ("SQUADRA_PORTA", "Nostra porta UDP/TCP", "Di solito 5005: si cambia per andare d'accordo col compagno."),
    ("SQUADRA_PORTA_HTTP", "Nostra porta web", "Di solito 8080."),
    ("SQUADRA_BT_MAC", "MAC Bluetooth del compagno", "Il suo HC-05/ESP32, già associato con bluetoothctl (pair, trust)."),
    ("SQUADRA_SPIKE_NOME", "Nome dello SPIKE", "Il nome dell'hub LEGO (si vede in code.pybricks.com). Vuoto = il primo hub "
     "Pybricks acceso che si trova."),
    ("SQUADRA_SPIKE_MAC", "Indirizzo dello SPIKE", "In alternativa al nome."),
    ("SQUADRA_SPIKE_AVVIA", "Avvia il programma dello SPIKE", "Appena collegati, fa partire il programma caricato sull'hub."),
]


def leggi_squadra(nome):
    """{nome: {"codice": valore, "commento": testo}} delle impostazioni SQUADRA_* (anche SQUADRA e SQUADRA_MODI)."""
    import ast
    percorso = os.path.join(CASA, nome, "ViennaDataConf.py")
    try:
        with open(percorso, encoding="utf-8") as f:
            testo = f.read()
        albero = ast.parse(testo)
    except (OSError, SyntaxError, ValueError):
        return {}
    righe = testo.splitlines()
    trovate = {}
    for nodo in albero.body:
        if (isinstance(nodo, ast.Assign) and len(nodo.targets) == 1 and isinstance(nodo.targets[0], ast.Name)
                and nodo.targets[0].id.startswith("SQUADRA")):
            try:
                valore = ast.literal_eval(nodo.value)
            except ValueError:
                continue
            riga = righe[nodo.lineno - 1]
            trovate[nodo.targets[0].id] = {"codice": valore,
                                           "commento": riga.split("#", 1)[1].strip() if "#" in riga else ""}
    return trovate


def squadra_dal_bios(nome):
    """La V70 e dopo leggono dal BIOS anche le impostazioni della squadra (FIX 177)."""
    try:
        with open(os.path.join(CASA, nome, "ViennaDataConf.py"), encoding="utf-8") as f:
            return "FIX 177" in f.read()
    except OSError:
        return False


def info_rete():
    ip = []
    try:
        ip = [x for x in subprocess.run(["hostname", "-I"], capture_output=True, text=True, timeout=2).stdout.split()
              if "." in x]
    except Exception:
        pass
    mac = ""
    try:
        out = subprocess.run(["bluetoothctl", "show"], capture_output=True, text=True, timeout=3).stdout
        m = re.search(r"Controller ([0-9A-Fa-f:]{17})", out)
        mac = m.group(1) if m else ""
    except Exception:
        pass
    import importlib.util
    return ip, mac, importlib.util.find_spec("bleak") is not None


# ---------------------------------------------------------------------------------------------------------------------
#  Controllo dei pezzi
# ---------------------------------------------------------------------------------------------------------------------
def programma_in_corso():
    try:
        out = subprocess.run(["pgrep", "-f", r"^python[0-9.]* ([^ ]*/)?RwdFoto\.py"], capture_output=True, text=True,
                             timeout=2).stdout.split()
        return out
    except Exception:
        return []


def controlla_arduino(secondi=1.5):
    porte = glob.glob("/dev/ttyACM*") + glob.glob("/dev/ttyUSB*")
    if not porte:
        return ["ARDUINO", "x", "nessuna porta (/dev/ttyACM*, /dev/ttyUSB*): cavo USB? switch acceso (Nano ESP32 vecchia)?"], None
    if programma_in_corso():
        return ["ARDUINO", "?", f"porta {porte[0]}: il programma del robot la sta usando"], None
    try:
        import serial
    except ImportError:
        return ["ARDUINO", "?", f"porta {porte[0]} c'è (manca pyserial per leggerla)"], None
    try:
        s = serial.Serial(porte[0], 230400, timeout=0.1)
        s.reset_input_buffer()
        t0, buone, ultima, buf = time.time(), 0, None, b""
        while time.time() - t0 < secondi:
            buf += s.read(512)
            while b"\n" in buf:
                riga, buf = buf.split(b"\n", 1)
                parti = riga.decode(errors="ignore").strip().split(",")
                if len(parti) == 10 and all(re.match(r"^-?\d+$", p) for p in parti):
                    buone += 1
                    ultima = [int(p) for p in parti]
        s.close()
    except Exception as e:
        return ["ARDUINO", "x", f"porta {porte[0]}: non si apre ({e})"], None
    if not buone:
        return ["ARDUINO", "x", f"porta {porte[0]} aperta ma nessuna riga giusta in {secondi:.1f} s (sketch caricato?)"], None
    return ["ARDUINO", "v", f"porta {porte[0]}: {buone / secondi:.0f} righe al secondo"], ultima


def controlla_camere():
    try:
        r = subprocess.run(["rpicam-hello", "--list-cameras"], capture_output=True, text=True, timeout=8)
        testo = r.stdout + r.stderr
    except FileNotFoundError:
        return ["CAMERE", "?", "rpicam-hello non c'è (non è il Raspberry?)"]
    except subprocess.TimeoutExpired:
        return ["CAMERE", "x", "rpicam-hello non risponde (programma del robot acceso? cavo flat?)"]
    n = len(re.findall(r"^\s*\d+\s*:", testo, flags=re.M))
    if n >= 2:
        return ["CAMERE", "v", f"{n} camere viste (linea e arena)"]
    return ["CAMERE", "x", f"solo {n} camera vista su 2: controllare i cavi flat"]


def controlla_sistema():
    righe = []
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            t = int(f.read()) / 1000
        righe.append(["CPU", "v" if t < 70 else "x", f"temperatura {t:.0f} gradi"])
    except OSError:
        pass
    try:
        st = os.statvfs(CASA)
        libero = st.f_bavail * st.f_frsize / 1e9
        righe.append(["DISCO", "v" if libero > 2 else "x", f"{libero:.1f} GB liberi"])
    except OSError:
        pass
    try:
        r = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=2).stdout
        valore = int(r.strip().split("=")[1], 16)
        righe.append(["ALIMENTAZIONE", "v" if not valore & 0x5 else "x",
                      "ok" if not valore & 0x5 else "SOTTOTENSIONE (batteria? buck?)"])
    except Exception:
        pass
    return righe


def ultime_scatole(n=12):
    file = glob.glob(os.path.join(CARTELLA_SCATOLE, "run_*.jsonl"))
    file.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    elenco = []
    for p in file[:n]:
        voce = {"nome": os.path.basename(p), "mb": os.path.getsize(p) / 1e6, "durata": None, "lop": None,
                "impostazioni": None}
        try:
            with open(p, encoding="utf-8") as f:
                testa = json.loads(f.readline())
            voce["impostazioni"] = testa.get("impostazioni")
            with open(p, "rb") as f:                 # l'ultimo campione: durata e LoP
                f.seek(max(0, os.path.getsize(p) - 20000))
                for riga in f.read().decode(errors="ignore").splitlines()[1:]:
                    try:
                        r = json.loads(riga)
                    except ValueError:
                        continue
                    if r.get("tipo") == "c":
                        voce["durata"], voce["lop"] = r.get("t"), r.get("lop")
        except Exception:
            pass
        elenco.append(voce)
    return elenco


# ---------------------------------------------------------------------------------------------------------------------
#  Disegno
# ---------------------------------------------------------------------------------------------------------------------
class Schermo:
    def __init__(self, scr):
        self.scr = scr
        curses.curs_set(0)
        scr.keypad(True)
        curses.start_color()
        try:
            curses.use_default_colors()
        except curses.error:
            pass
        B, W, Y, C, K, R, G = (curses.COLOR_BLUE, curses.COLOR_WHITE, curses.COLOR_YELLOW, curses.COLOR_CYAN,
                               curses.COLOR_BLACK, curses.COLOR_RED, curses.COLOR_GREEN)
        coppie = {"fondo": (W, B), "titolo": (B, C), "giallo": (Y, B), "ciano": (C, B), "sel": (W, R),
                  "barra": (K, C), "verde": (G, B), "rosso": (R, B), "grigio": (C, B), "riquadro": (W, B)}
        self.c = {}
        for i, (k, (fg, bg)) in enumerate(coppie.items(), start=1):
            curses.init_pair(i, fg, bg)
            self.c[k] = curses.color_pair(i)
        self.c["rosso"] |= curses.A_BOLD
        self.c["verde"] |= curses.A_BOLD
        self.c["giallo"] |= curses.A_BOLD
        scr.bkgd(" ", self.c["fondo"])

    @property
    def dim(self):
        return self.scr.getmaxyx()

    def scrivi(self, y, x, testo, stile="fondo", larg=None):
        H, W = self.dim
        if y < 0 or y >= H or x >= W:
            return
        testo = str(testo)
        if larg is not None:
            testo = testo[:larg].ljust(larg)
        testo = testo[:max(0, W - x - (1 if y == H - 1 else 0))]
        try:
            self.scr.addstr(y, x, testo, self.c.get(stile, stile) if isinstance(stile, str) else stile)
        except curses.error:
            pass

    def cornice(self, y, x, h, w, titolo=""):
        H, W = self.dim
        w = min(w, W - x)
        h = min(h, H - y - 1)
        if w < 4 or h < 2:
            return
        self.scrivi(y, x, "╔" + "═" * (w - 2) + "╗", "riquadro")
        for i in range(1, h - 1):
            self.scrivi(y + i, x, "║", "riquadro")
            self.scrivi(y + i, x + w - 1, "║", "riquadro")
        self.scrivi(y + h - 1, x, "╚" + "═" * (w - 2) + "╝", "riquadro")
        if titolo:
            self.scrivi(y, x + 2, f" {titolo} ", "giallo")

    def base(self, sottotitolo, tasti):
        self.scr.erase()
        H, W = self.dim
        titolo = "JUSTICE LEAGUE - CINGOLI BIOS SETUP UTILITY"
        self.scrivi(0, 0, " " * W, "titolo")
        self.scrivi(0, max(0, (W - len(titolo)) // 2), titolo, self.c["titolo"] | curses.A_BOLD)
        self.scrivi(0, max(0, W - 12), f"v{VERSIONE_BIOS}".rjust(10), "titolo")
        self.scrivi(1, 0, " " * W, "titolo")
        self.scrivi(1, 2, sottotitolo, "titolo")
        ora = time.strftime("%d/%m/%Y  %H:%M")
        self.scrivi(1, max(0, W - len(ora) - 2), ora, "titolo")
        riga = "   ".join(f"{k}:{v}" for k, v in tasti)
        self.scrivi(H - 1, 0, " " * (W - 1), "barra")
        self.scrivi(H - 1, 1, riga, "barra")

    def avvisa(self, testo, stile="giallo"):
        H, W = self.dim
        self.scrivi(H - 2, 0, " " * (W - 1))
        self.scrivi(H - 2, 2, testo, stile)


def a_capo(testo, larg):
    return textwrap.wrap(testo, max(10, larg)) or [""]


# ---------------------------------------------------------------------------------------------------------------------
#  Le schermate
# ---------------------------------------------------------------------------------------------------------------------
def schermata_attesa(S, secondi):
    """Conto alla rovescia: True = partire da soli, False = qualcuno ha premuto un tasto."""
    gara = versione_di_gara()
    if gara is None:
        return False
    S.scr.timeout(100)
    fine = time.time() + secondi
    while True:
        resta = fine - time.time()
        if resta <= 0:
            return True
        S.base("Accensione", [("un tasto qualsiasi", "entra nel BIOS")])
        H, W = S.dim
        logo = ["  ____       _                                         ",
                " |  _ \\ ___ | |__   ___   ___ __ _ ___ ___  __ _ _ __   ___",
                " | |_) / _ \\| '_ \\ / _ \\ / __/ _` / __/ __|/ _` | '_ \\ / _ \\",
                " |  _ < (_) | |_) | (_) | (_| (_| \\__ \\__ \\ (_| | | | | (_) |",
                " |_| \\_\\___/|_.__/ \\___/ \\___\\__,_|___/___/\\__,_|_| |_|\\___/  27"]
        y0 = max(3, H // 2 - 8)
        for i, r in enumerate(logo):
            S.scrivi(y0 + i, max(0, (W - 64) // 2), r, "ciano")
        n_ok = modelli_ok(gara)
        imp = cambiati(gara)
        info = [f"Versione di gara : {gara}" + ("   (fissata)" if fissata() else "   (l'ultima sul robot)"),
                f"Impronta         : {impronta(gara)}",
                f"Modelli YOLO     : {n_ok} su 4 " + ("buoni" if n_ok == 4 else "(si ricopiano all'avvio)"),
                f"Interruttori     : " + (f"{imp} cambiati dal BIOS" if imp else "come nel codice")]
        for i, r in enumerate(info):
            S.scrivi(y0 + 7 + i, max(2, (W - 64) // 2), r)
        barra_l = 40
        pieno = int(barra_l * (1 - resta / secondi))
        y = y0 + 13
        S.scrivi(y, max(2, (W - 64) // 2), f"Avvio automatico tra {resta:4.1f} s  ", "giallo")
        S.scrivi(y + 1, max(2, (W - 64) // 2), "█" * pieno + "░" * (barra_l - pieno), "verde")
        S.scrivi(y + 3, max(2, (W - 64) // 2), "Premi un tasto per entrare nel BIOS (cambiare versione o interruttori)",
                 "ciano")
        S.scr.refresh()
        if S.scr.getch() != -1:
            S.scr.timeout(-1)
            return False


def menu_principale(S, stato):
    voci = [("1", "Avvia una versione", "Fa partire il programma del robot con la versione scelta. Quando il programma"
             " si chiude si torna qui."),
            ("2", "Interruttori", "Accendi e spegni gli interruttori vero/falso della versione scelta, senza toccare il"
             " codice (impostazioni.json)."),
            ("3", "Versione di gara", "Quale versione parte da sola all'accensione: l'ultima copiata sul robot oppure"
             " una fissata (file ~/Cingoli_FISSA)."),
            ("4", "Controllo dei pezzi", "Arduino (righe al secondo, laser, bussola, switch), camere, temperatura,"
             " disco, alimentazione."),
            ("5", "Ultime scatole nere", "Le ultime run registrate: durata, LoP, interruttori cambiati."),
            ("6", "Ripristina interruttori", "Rimette gli interruttori della versione scelta come nel codice"
             " (impostazioni.json diventa .bak)."),
            ("7", "SuperTeam", "Comunicazione col robot compagno (Wi-Fi, Bluetooth, LEGO SPIKE): impostazioni e prova di"
             " collegamento dal vivo."),
            ("Q", "Esci al terminale", "Chiude il BIOS senza far partire il robot.")]
    sel = stato.get("menu", 0)
    while True:
        scelta = stato["versione"]
        S.base("Menu principale", [("↑↓", "scegli"), ("Invio", "entra"), ("1-7", "diretto"), ("Q", "esci")])
        H, W = S.dim
        sx = min(46, W // 2)
        S.cornice(3, 1, H - 5, sx, "MENU")
        for i, (tasto, testo, _) in enumerate(voci):
            stile = "sel" if i == sel else "fondo"
            S.scrivi(5 + i * 2, 4, f" {tasto}  {testo} ".ljust(sx - 7), stile)
        dx = W - sx - 3
        S.cornice(3, sx + 2, H - 5, dx, "INFORMAZIONI")
        y = 5
        for r in a_capo(voci[sel][2], dx - 4):
            S.scrivi(y, sx + 4, r, "ciano")
            y += 1
        y += 1
        n_ok = modelli_ok(scelta) if scelta else 0
        imp = cambiati(scelta) if scelta else 0
        righe = [("Versione scelta", scelta or "(nessuna)"),
                 ("Impronta", impronta(scelta) if scelta else "-"),
                 ("Modelli YOLO", f"{n_ok} su 4 buoni"),
                 ("Interruttori", f"{imp} cambiati" if imp else "come nel codice"),
                 ("Legge il BIOS", "sì (V69 e dopo)" if scelta and legge_dalla_v69(scelta) else "NO (prima della V69)"),
                 ("Versione di gara", versione_di_gara() or "-")]
        for k, v in righe:
            S.scrivi(y, sx + 4, f"{k:17s}: ", "fondo")
            S.scrivi(y, sx + 23, v, "giallo" if k in ("Versione scelta", "Versione di gara") else "fondo")
            y += 1
        if H < 38 or W < 100:                            # (1.3)
            S.avvisa(f"Finestra {W} x {H}: per la cabina serve almeno 100 x 38. Ingrandiscila (doppio clic sul titolo).",
                     "rosso")
        if stato.get("messaggio"):
            S.avvisa(stato.pop("messaggio"))
        S.scr.refresh()
        k = S.scr.getch()
        if k in (curses.KEY_UP, ord("k")):
            sel = (sel - 1) % len(voci)
        elif k in (curses.KEY_DOWN, ord("j")):
            sel = (sel + 1) % len(voci)
        elif k in (10, 13, curses.KEY_ENTER, curses.KEY_RIGHT):
            stato["menu"] = sel
            return voci[sel][0]
        elif k == 27:
            return "Q"
        elif 0 <= k < 256 and chr(k).upper() in [v[0] for v in voci]:
            stato["menu"] = [v[0] for v in voci].index(chr(k).upper())
            return chr(k).upper()


def scegli_versione(S, stato, titolo, azione):
    """Elenco delle versioni. Restituisce il nome scelto o None."""
    elenco = versioni()
    if not elenco:
        stato["messaggio"] = f"Nessuna cartella Cingoli_V<n> con RwdFoto.py in {CASA}"
        return None
    sel = elenco.index(stato["versione"]) if stato["versione"] in elenco else 0
    gara = versione_di_gara()
    info = {n: (impronta(n), modelli_ok(n), cambiati(n), legge_dalla_v69(n)) for n in elenco}
    while True:
        S.base(titolo, [("↑↓", "scegli"), ("Invio", azione), ("Esc", "indietro")])
        H, W = S.dim
        S.cornice(3, 1, H - 5, W - 2, "VERSIONI SUL ROBOT")
        S.scrivi(4, 4, f"{'versione':16s} {'impronta':18s} {'modelli':9s} {'interruttori':16s} {'BIOS':6s} gara", "ciano")
        alt = H - 9
        primo = max(0, min(sel - alt // 2, len(elenco) - alt))
        for i, n in enumerate(elenco[primo:primo + alt]):
            j = primo + i
            imp, mod, camb, v69 = info[n]
            riga = (f"{n:16s} {imp:18s} {str(mod) + '/4':9s} {(str(camb) + ' cambiati') if camb else 'come il codice':16s} "
                    f"{'sì' if v69 else 'no':6s} {'◄ GARA' if n == gara else ''}")
            S.scrivi(5 + i, 3, riga.ljust(W - 7), "sel" if j == sel else ("rosso" if mod < 4 else "fondo"))
        S.scrivi(H - 2, 3, "In rosso: modelli YOLO mancanti o vuoti (avvia_ultima_versione.sh li ricopia all'avvio).",
                 "ciano")
        S.scr.refresh()
        k = S.scr.getch()
        if k == curses.KEY_UP:
            sel = (sel - 1) % len(elenco)
        elif k == curses.KEY_DOWN:
            sel = (sel + 1) % len(elenco)
        elif k in (10, 13, curses.KEY_ENTER):
            stato["versione"] = elenco[sel]
            return elenco[sel]
        elif k in (27, ord("q"), ord("Q"), curses.KEY_LEFT):
            return None


def interruttori(S, stato):
    nome = stato["versione"]
    elenco = leggi_interruttori(nome)
    if not elenco:
        stato["messaggio"] = f"Nessun interruttore trovato in {nome}/ViennaDataConf.py"
        return
    salvati = leggi_impostazioni(nome)
    valori = {x["nome"]: salvati.get(x["nome"], x["codice"]) if isinstance(salvati.get(x["nome"]), bool) else x["codice"]
              for x in elenco}
    codice = {x["nome"]: x["codice"] for x in elenco}
    iniziali = dict(valori)
    gruppi = []
    for x in elenco:
        if x["gruppo"] not in gruppi:
            gruppi.append(x["gruppo"])
    g, sel, messaggio = 0, 0, ""
    if not legge_dalla_v69(nome):
        messaggio = f"ATTENZIONE: {nome} è prima della V69 e NON legge impostazioni.json: le modifiche non contano"
    while True:
        voci = [x for x in elenco if x["gruppo"] == gruppi[g]]
        sel = min(sel, len(voci) - 1)
        modificato = valori != iniziali
        S.base(f"Interruttori di {nome}" + ("   * NON SALVATO" if modificato else ""),
               [("←→", "gruppo"), ("↑↓", "scegli"), ("Invio/Spazio", "acceso/spento"), ("I", "spiegazione"),
                ("C", "come il codice"), ("F10/S", "salva"), ("Esc", "indietro")])
        H, W = S.dim
        # i gruppi in alto, come le schede dei BIOS
        etichette = []
        for t in gruppi:
            n_camb = sum(1 for v in elenco if v["gruppo"] == t and valori[v["nome"]] != v["codice"])
            etichette.append(f" {t}{' *' if n_camb else ''} ")
        inizio = 0                                   # le schede scorrono: quella scelta si vede sempre
        while inizio < g and sum(len(e) + 1 for e in etichette[inizio:g + 1]) > W - 6:
            inizio += 1
        x = 1
        if inizio:
            S.scrivi(2, x, "◄", "giallo")
            x += 2
        for i in range(inizio, len(gruppi)):
            if x + len(etichette[i]) >= W - 3:
                S.scrivi(2, W - 2, "►", "giallo")
                break
            S.scrivi(2, x, etichette[i], "sel" if i == g else "titolo")
            x += len(etichette[i]) + 1
        lista_w = min(62, W - 30)
        S.cornice(3, 1, H - 5, lista_w, gruppi[g].upper())
        alt = H - 7
        primo = max(0, min(sel - alt // 2, len(voci) - alt))
        for i, v in enumerate(voci[primo:primo + alt]):
            j = primo + i
            acceso = valori[v["nome"]]
            diverso = acceso != v["codice"]
            nome_v = v["nome"][:lista_w - 17]
            S.scrivi(4 + i, 3, f"{nome_v:{lista_w - 17}s}", "sel" if j == sel else "fondo")
            S.scrivi(4 + i, lista_w - 13, "[ ACCESO ]" if acceso else "[ SPENTO ]",
                     ("sel" if j == sel else ("verde" if acceso else "rosso")))
            S.scrivi(4 + i, lista_w - 3, "*" if diverso else " ", "giallo")
        # la spiegazione a destra
        v = voci[sel]
        dx = W - lista_w - 3
        S.cornice(3, lista_w + 2, H - 5, dx, "AIUTO")
        y = 5
        S.scrivi(y, lista_w + 4, v["nome"], "giallo")
        y += 1
        if v["fix"]:
            S.scrivi(y, lista_w + 4, f"FIX {v['fix']}", "ciano")
            y += 1
        y += 1
        aiuto_interruttore(S, v, y, lista_w + 4, dx - 4, H - 9)     # (1.8) fino in fondo al riquadro
        S.scrivi(H - 8, lista_w + 4, f"Nel codice: {'ACCESO' if v['codice'] else 'SPENTO'}", "ciano")
        S.scrivi(H - 7, lista_w + 4, f"Adesso:     {'ACCESO' if valori[v['nome']] else 'SPENTO'}",
                 "giallo" if valori[v["nome"]] != v["codice"] else "ciano")
        S.scrivi(H - 5, lista_w + 4, "* = diverso dal codice   I = tutta la spiegazione", "ciano")
        if messaggio:
            S.avvisa(messaggio, "rosso" if messaggio.startswith("ATTENZIONE") else "giallo")
        S.scr.refresh()
        k = S.scr.getch()
        messaggio = ""
        if k == curses.KEY_UP:
            sel = (sel - 1) % len(voci)
        elif k == curses.KEY_DOWN:
            sel = (sel + 1) % len(voci)
        elif k in (curses.KEY_RIGHT, 9):
            g, sel = (g + 1) % len(gruppi), 0
        elif k in (curses.KEY_LEFT, curses.KEY_BTAB):
            g, sel = (g - 1) % len(gruppi), 0
        elif k in (10, 13, curses.KEY_ENTER, ord(" ")):
            valori[v["nome"]] = not valori[v["nome"]]
        elif k in (ord("c"), ord("C")):
            valori[v["nome"]] = v["codice"]
        elif k in (ord("i"), ord("I"), ord("?")):          # (1.8) la spiegazione su una pagina intera
            pagina_spiegazione(S, v, valori)
        elif k in (curses.KEY_F10, ord("s"), ord("S")):
            n = salva_impostazioni(nome, valori, codice)
            iniziali = dict(valori)
            messaggio = (f"Salvato: {n} impostazioni diverse dal codice in {nome}/impostazioni.json" if n
                         else "Salvato: tutto come nel codice")
        elif k in (27, ord("q"), ord("Q")):
            if valori != iniziali:
                S.avvisa("Ci sono modifiche NON salvate: S = salva ed esci, N = esci senza salvare, "
                         "altro = resta", "rosso")
                S.scr.refresh()
                r = S.scr.getch()
                if r in (ord("s"), ord("S"), curses.KEY_F10):
                    n = salva_impostazioni(nome, valori, codice)
                    stato["messaggio"] = f"Salvato: {n} impostazioni diverse dal codice"
                    return
                if r in (ord("n"), ord("N")):
                    stato["messaggio"] = "Uscito senza salvare"
                    return
                continue
            return


def chiedi_testo(S, etichetta, valore):
    """Riga di scrittura in fondo allo schermo. Invio = conferma, Esc = annulla (restituisce None)."""
    testo = str(valore)
    S.scr.timeout(-1)
    curses.curs_set(1)
    try:
        while True:
            H, W = S.dim
            S.scrivi(H - 2, 0, " " * (W - 1), "sel")
            S.scrivi(H - 2, 1, f"{etichetta}: {testo}", "sel")
            try:
                S.scr.move(H - 2, min(W - 2, 3 + len(etichetta) + len(testo)))
            except curses.error:
                pass
            S.scr.refresh()
            k = S.scr.get_wch()
            if k in ("\n", "\r", curses.KEY_ENTER):
                return testo
            if k in ("\x1b",):
                return None
            if k in (curses.KEY_BACKSPACE, "\x7f", "\b"):
                testo = testo[:-1]
            elif isinstance(k, str) and k.isprintable() and len(testo) < 80:
                testo += k
    finally:
        curses.curs_set(0)


def superteam(S, stato):
    """[V70] Pagina SuperTeam: le impostazioni della squadra della versione scelta e la prova di collegamento."""
    nome = stato["versione"]
    squadra = leggi_squadra(nome)
    if "SQUADRA" not in squadra:
        stato["messaggio"] = f"{nome} non ha la comunicazione col compagno (serve la V70, o la V67)"
        return
    salvati = leggi_impostazioni(nome)
    codice = {k: v["codice"] for k, v in squadra.items()}
    valori = {k: (salvati[k] if k in salvati and type(salvati[k]) is type(codice[k]) else codice[k]) for k in codice}
    iniziali = dict(valori)
    campi = [c for c in CAMPI_SQUADRA if c[0] in codice or (c[0].startswith("CANALE:") and "SQUADRA_MODI" in codice)]
    ha_spike = "SQUADRA_SPIKE_NOME" in codice
    if not ha_spike:
        campi = [c for c in campi if c[0] != "CANALE:spike"]
    ip, mac, bleak_ok = info_rete()
    sel, messaggio = 0, ""
    if not squadra_dal_bios(nome):
        messaggio = (f"ATTENZIONE: {nome} legge dal BIOS solo gli interruttori vero/falso: i testi (IP, parole) qui "
                     "valgono solo per la prova")

    def valore_di(campo):
        if campo.startswith("CANALE:"):
            return campo[7:] in valori.get("SQUADRA_MODI", [])
        return valori[campo]

    while True:
        modificato = valori != iniziali
        S.base(f"SuperTeam: comunicazione col robot compagno ({nome})" + ("   * NON SALVATO" if modificato else ""),
               [("↑↓", "scegli"), ("Invio", "cambia"), ("C", "come il codice"), ("S", "salva"),
                ("P", "PROVA DI COLLEGAMENTO"), ("Esc", "indietro")])
        H, W = S.dim
        lista_w = min(72, W - 34)
        S.cornice(3, 1, H - 5, lista_w, "IMPOSTAZIONI DELLA SQUADRA")
        alt = H - 7
        primo = max(0, min(sel - alt // 2, len(campi) - alt))
        for i, (campo, etichetta, _) in enumerate(campi[primo:primo + alt]):
            j = primo + i
            v = valore_di(campo)
            if isinstance(v, bool):
                testo_v, stile_v = ("[ ACCESO ]" if v else "[ SPENTO ]"), ("verde" if v else "rosso")
            else:
                testo_v, stile_v = (str(v) if str(v) != "" else "(vuoto)"), "giallo"
            diverso = (v != (campo[7:] in codice.get("SQUADRA_MODI", [])) if campo.startswith("CANALE:")
                       else v != codice[campo])
            rientro = "   " if campo.startswith("CANALE:") else ""
            S.scrivi(4 + i, 3, f"{rientro}{etichetta}"[:30].ljust(31), "sel" if j == sel else "fondo")
            S.scrivi(4 + i, 35, testo_v[:lista_w - 39].ljust(lista_w - 39), "sel" if j == sel else stile_v)
            S.scrivi(4 + i, lista_w - 2, "*" if diverso else " ", "giallo")
        # a destra: aiuto e cosa dire al compagno
        dx = W - lista_w - 3
        S.cornice(3, lista_w + 2, H - 5, dx, "AIUTO")
        campo, etichetta, aiuto = campi[sel]
        y = 5
        S.scrivi(y, lista_w + 4, etichetta, "giallo")
        y += 1
        if not campo.startswith("CANALE:"):
            S.scrivi(y, lista_w + 4, campo, "ciano")
            y += 1
        y += 1
        for r in a_capo(aiuto, dx - 4)[:8]:
            S.scrivi(y, lista_w + 4, r)
            y += 1
        y += 1
        S.scrivi(y, lista_w + 4, "IL NOSTRO ROBOT (da dire al compagno)", "giallo")
        y += 1
        porta, web = valori.get("SQUADRA_PORTA", 5005), valori.get("SQUADRA_PORTA_HTTP", 8080)
        for r in [f"IP: {', '.join(ip) or '? (Wi-Fi spento?)'}",
                  f"UDP e TCP porta {porta}",
                  f"web: http://{ip[0] if ip else '<IP>'}:{web}/GO",
                  f"Bluetooth: {mac or '?'}",
                  ("SPIKE: pronto (bleak installato)" if bleak_ok else "SPIKE: manca bleak: sudo apt install python3-bleak")
                  if ha_spike else "SPIKE: serve la V70"]:
            for rr in a_capo(r, dx - 4):
                S.scrivi(y, lista_w + 4, rr, "ciano")
                y += 1
        if ha_spike:
            y += 1
            for r in a_capo("Allo SPIKE: firmware Pybricks e spike_compagno.py (cartella della versione) caricato da "
                            "code.pybricks.com.", dx - 4):
                S.scrivi(y, lista_w + 4, r)
                y += 1
        if messaggio:
            S.avvisa(messaggio, "rosso" if messaggio.startswith("ATTENZIONE") else "giallo")
        S.scr.refresh()
        k = S.scr.getch()
        messaggio = ""
        if k == curses.KEY_UP:
            sel = (sel - 1) % len(campi)
        elif k == curses.KEY_DOWN:
            sel = (sel + 1) % len(campi)
        elif k in (10, 13, curses.KEY_ENTER, ord(" ")):
            v = valore_di(campo)
            if campo.startswith("CANALE:"):
                modi = [m for m in valori["SQUADRA_MODI"] if m != campo[7:]]
                if not v:
                    modi.append(campo[7:])
                ordine = ["udp", "tcp", "http", "bt", "spike"]
                valori["SQUADRA_MODI"] = sorted(modi, key=lambda m: ordine.index(m) if m in ordine else 99)
            elif isinstance(v, bool):
                valori[campo] = not v
            else:
                nuovo = chiedi_testo(S, etichetta, v)
                if nuovo is not None:
                    try:
                        valori[campo] = type(codice[campo])(nuovo.strip()) if not isinstance(codice[campo], str) \
                            else nuovo.strip()
                    except ValueError:
                        messaggio = f"'{nuovo}' non è un numero"
        elif k in (ord("c"), ord("C")):
            if campo.startswith("CANALE:"):
                valori["SQUADRA_MODI"] = list(codice["SQUADRA_MODI"])
            else:
                valori[campo] = codice[campo]
        elif k in (ord("s"), ord("S"), curses.KEY_F10):
            n = salva_impostazioni(nome, valori, codice)
            iniziali = dict(valori)
            messaggio = f"Salvato in {nome}/impostazioni.json ({n} impostazioni diverse dal codice)"
        elif k in (ord("p"), ord("P")):
            messaggio = prova_collegamento(S, nome, valori)
        elif k in (27, ord("q"), ord("Q")):
            if valori != iniziali:
                S.avvisa("Modifiche NON salvate: S = salva ed esci, N = esci senza salvare, altro = resta", "rosso")
                S.scr.refresh()
                r = S.scr.getch()
                if r in (ord("s"), ord("S")):
                    salva_impostazioni(nome, valori, codice)
                    stato["messaggio"] = "SuperTeam: salvato"
                    return
                if r in (ord("n"), ord("N")):
                    return
                continue
            return


def prova_collegamento(S, nome, valori):
    """Lancia ProvaSquadra.py della versione con le impostazioni della pagina (le porte si liberano quando finisce)."""
    cartella = os.path.join(CASA, nome)
    if not os.path.isfile(os.path.join(cartella, "ProvaSquadra.py")):
        return f"{nome} non ha ProvaSquadra.py"
    if programma_in_corso():
        return "Il programma del robot sta girando e usa le stesse porte: chiudilo prima della prova"
    cmd = [sys.executable, "ProvaSquadra.py", "--modi", ",".join(valori.get("SQUADRA_MODI", []))]
    for chiave, campo in (("--ip", "SQUADRA_COMPAGNO_IP"), ("--url", "SQUADRA_COMPAGNO_URL"),
                          ("--mac", "SQUADRA_BT_MAC"), ("--porta", "SQUADRA_PORTA"), ("--http", "SQUADRA_PORTA_HTTP"),
                          ("--spike", "SQUADRA_SPIKE_NOME"), ("--spike-mac", "SQUADRA_SPIKE_MAC"),
                          ("--nome", "SQUADRA_NOME")):
        if valori.get(campo) not in (None, ""):
            cmd += [chiave, str(valori[campo])]
    curses.def_prog_mode()
    curses.endwin()
    print("\033[2J\033[H\033[44;97m" + " PROVA DI COLLEGAMENTO COL COMPAGNO ".center(80) + "\033[0m")
    print("Scrivete una parola e Invio per mandarla (GO, DONE...). s = stato, q = torna al BIOS.\n", flush=True)
    try:
        codice = subprocess.call(cmd, cwd=cartella)
    except KeyboardInterrupt:
        codice = 130
    curses.reset_prog_mode()
    S.scr.clear()
    return f"Prova di collegamento finita (codice {codice})"


def versione_gara(S, stato):
    elenco = versioni()
    voci = ["L'ultima copiata sul robot (" + (elenco[0] if elenco else "-") + ")"] + elenco
    attuale = fissata()
    sel = voci.index(attuale) if attuale in voci else 0
    while True:
        S.base("Versione di gara", [("↑↓", "scegli"), ("Invio", "conferma"), ("Esc", "indietro")])
        H, W = S.dim
        S.cornice(3, 1, H - 5, W - 2, "QUALE VERSIONE PARTE DA SOLA ALL'ACCENSIONE")
        alt = H - 9
        primo = max(0, min(sel - alt // 2, len(voci) - alt))
        for i, v in enumerate(voci[primo:primo + alt]):
            j = primo + i
            segno = "◄ ADESSO" if (j == 0 and not attuale) or v == attuale else ""
            S.scrivi(5 + i, 4, f" {v:50s} {segno}".ljust(W - 9), "sel" if j == sel else "fondo")
        S.scrivi(H - 2, 3, "Fissare una versione = scriverla in ~/Cingoli_FISSA (come prima a mano).", "ciano")
        S.scr.refresh()
        k = S.scr.getch()
        if k == curses.KEY_UP:
            sel = (sel - 1) % len(voci)
        elif k == curses.KEY_DOWN:
            sel = (sel + 1) % len(voci)
        elif k in (10, 13, curses.KEY_ENTER):
            percorso = os.path.join(CASA, "Cingoli_FISSA")
            if sel == 0:
                if os.path.exists(percorso):
                    os.replace(percorso, percorso + ".bak")
                stato["messaggio"] = "Versione di gara: l'ultima copiata sul robot"
            else:
                with open(percorso, "w", encoding="utf-8") as f:
                    f.write(voci[sel] + "\n")
                stato["messaggio"] = f"Versione di gara FISSATA: {voci[sel]}"
            return
        elif k in (27, ord("q"), ord("Q")):
            return


def controllo_pezzi(S, stato):
    S.base("Controllo dei pezzi", [("attendere", "controllo in corso...")])
    S.scrivi(4, 4, "Controllo in corso (Arduino 1,5 s, camere fino a 8 s)...", "giallo")
    S.scr.refresh()
    righe, ultima = [], None
    ard, ultima = controlla_arduino()
    righe.append(ard)
    righe.append(controlla_camere())
    righe += controlla_sistema()
    in_corso = programma_in_corso()
    righe.append(["PROGRAMMA", "x" if in_corso else "v",
                  f"il programma del robot sta GIÀ girando (pid {', '.join(in_corso)})" if in_corso
                  else "il programma del robot non è acceso"])
    while True:
        S.base("Controllo dei pezzi", [("R", "rifai"), ("Esc", "indietro")])
        H, W = S.dim
        S.cornice(3, 1, H - 5, W - 2, "RISULTATO")
        y = 5
        for nome, esito, testo in righe:
            segno, stile = {"v": ("[ OK ]", "verde"), "x": ("[ !! ]", "rosso")}.get(esito, ("[ ?? ]", "giallo"))
            S.scrivi(y, 4, segno, stile)
            S.scrivi(y, 12, f"{nome:14s}", "giallo")
            S.scrivi(y, 27, testo[:W - 31])
            y += 1
        if ultima:
            y += 1
            d1, d2, d3, hd, rl, pt, sw1, sw2, t0, t1 = ultima
            S.scrivi(y, 4, "Ultima riga dell'Arduino:", "ciano")
            laser = lambda v: f"{v} cm" if v else "0 (niente o ROTTO)"
            S.scrivi(y + 1, 6, f"laser sinistro {laser(d1)}   davanti {laser(d2)}   destro {laser(d3)}")
            S.scrivi(y + 2, 6, f"rotta {hd}   rollio {rl}   beccheggio {pt}" +
                     ("   (BNO055 a zero: non risponde?)" if (hd, rl, pt) in ((0, 0, 0), (0, -2, -2)) else ""))
            S.scrivi(y + 3, 6, f"switch di avvio {'ACCESO' if sw1 == 0 else 'SPENTO'}   riavvii dei sensori {t0}")
        S.scr.refresh()
        k = S.scr.getch()
        if k in (ord("r"), ord("R")):
            return controllo_pezzi(S, stato)
        if k in (27, ord("q"), ord("Q"), 10, 13):
            return


def scatole_nere(S, stato):
    elenco = ultime_scatole()
    while True:
        S.base("Ultime scatole nere", [("Esc", "indietro")])
        H, W = S.dim
        S.cornice(3, 1, H - 5, W - 2, CARTELLA_SCATOLE)
        if not elenco:
            S.scrivi(5, 4, "Nessuna scatola nera in questa cartella.", "giallo")
        S.scrivi(4, 4, f"{'file':42s} {'MB':>6s} {'durata':>8s} {'LoP':>4s}  interruttori dal BIOS", "ciano")
        for i, v in enumerate(elenco[:H - 9]):
            durata = f"{v['durata']:.0f} s" if isinstance(v["durata"], (int, float)) else "-"
            imp = v["impostazioni"]
            testo_imp = ("-" if imp is None else ("nessuno" if not imp else
                         ", ".join(f"{n} {'ON' if x[1] else 'OFF'}" for n, x in sorted(imp.items()))))
            S.scrivi(5 + i, 4, f"{v['nome']:42s} {v['mb']:6.1f} {durata:>8s} {str(v['lop'] or 0):>4s}  {testo_imp}"[:W - 7])
        S.scr.refresh()
        if S.scr.getch() in (27, ord("q"), ord("Q"), 10, 13):
            return


def ripristina(S, stato):
    nome = stato["versione"]
    percorso = file_impostazioni(nome)
    if not os.path.exists(percorso):
        stato["messaggio"] = f"{nome}: gli interruttori sono già come nel codice"
        return
    S.avvisa(f"Ripristinare gli interruttori di {nome} come nel codice? S = sì, altro = no", "rosso")
    S.scr.refresh()
    if S.scr.getch() in (ord("s"), ord("S")):
        os.replace(percorso, percorso + ".bak")
        stato["messaggio"] = f"{nome}: interruttori come nel codice (il vecchio file è impostazioni.json.bak)"


# ---------------------------------------------------------------------------------------------------------------------
#  Avvio del programma del robot
# ---------------------------------------------------------------------------------------------------------------------
def script_avvio():
    for p in (os.path.join(os.path.dirname(os.path.abspath(__file__)), "avvia_ultima_versione.sh"),
              os.path.join(CASA, "avvia_ultima_versione.sh")):
        if os.path.isfile(p):
            return p
    return None


# (1.2) F2 nei terminali più comuni: xterm/lxterminal/VTE, rxvt e VT220, console di Linux, xterm con modificatori
TASTI_F2 = (b"\x1bOQ", b"\x1b[12~", b"\x1b[[B", b"\x1b[1;2Q", b"\x1b[1;5Q", b"\x1b[Q",
            b"\x02")    # (1.5, 13/12) anche Ctrl+B ("B" di BIOS): il prof (VNC dal Mac) premeva F2 e non succedeva niente.
                         # Sulla tastiera del Mac F2 è la luminosità: il vero F2 arriva solo con fn+F2, e non tutti i
                         # programmi VNC lo passano. Ctrl+B arriva sempre e il programma del robot non lo usa.


def ferma_motori():
    """Dopo un programma chiuso a forza: spegne le uscite delle due PCA9685 (come Rwd.SpegniPWM), per sicurezza."""
    try:
        import smbus2
        bus = smbus2.SMBus(1)
        for indirizzo in (0x41, 0x40):
            try:
                bus.write_byte_data(indirizzo, 0xFD, 0x10)    # ALL_LED_OFF_H: tutte le uscite spente
            except OSError:
                pass
        bus.close()
    except Exception:
        pass


def esegui_con_f2(cmd, cwd, env):
    """Fa girare cmd in un terminale di mezzo (pty): schermo e tasti passano, F2 ferma il programma.
    Restituisce (codice d'uscita, True se è stato premuto F2)."""
    import pty
    import select
    import signal
    import termios
    import tty
    import fcntl
    import struct
    pid, fd = pty.fork()
    if pid == 0:                                   # figlio: il programma del robot
        try:
            if cwd:
                os.chdir(cwd)
            os.execvpe(cmd[0], cmd, env)
        finally:
            os._exit(127)

    def misura(*_):
        try:
            dim = fcntl.ioctl(sys.stdout.fileno(), termios.TIOCGWINSZ, b"\0" * 8)
            fcntl.ioctl(fd, termios.TIOCSWINSZ, dim)
            os.killpg(pid, signal.SIGWINCH)
        except Exception:
            pass
    misura()
    vecchio_winch = signal.signal(signal.SIGWINCH, misura)
    ingresso = sys.stdin.fileno()
    vecchio_tty = termios.tcgetattr(ingresso)
    tty.setraw(ingresso)
    premuto_f2, codice, fine_f2 = False, None, None
    try:
        while True:
            try:
                pronti, _, _ = select.select([fd, ingresso], [], [], 0.2)
            except InterruptedError:
                continue
            if fd in pronti:
                try:
                    dati = os.read(fd, 65536)
                except OSError:
                    dati = b""
                if not dati:
                    break                              # il programma è finito
                os.write(sys.stdout.fileno(), dati)
            if ingresso in pronti:
                tasti = os.read(ingresso, 1024)
                if tasti.startswith(b"\x1b") and len(tasti) > 1:     # (1.5) i tasti speciali che arrivano, per capire F2
                    try:
                        with open(os.path.join(CASA, "bios_tasti.log"), "a") as f:
                            f.write(f"{time.strftime('%d/%m %H:%M:%S')} {tasti!r}\n")
                    except OSError:
                        pass
                if any(f2 in tasti for f2 in TASTI_F2) and not premuto_f2:
                    premuto_f2, fine_f2 = True, time.time()
                    os.write(sys.stdout.fileno(), b"\r\n\x1b[0m\x1b[44;97m F2 / Ctrl+B: fermo il programma e torno al BIOS... \x1b[0m\r\n")
                    try:
                        os.killpg(pid, signal.SIGINT)      # come Ctrl+C: arresto sicuro del programma (FIX 6)
                    except ProcessLookupError:
                        pass
                elif not premuto_f2:
                    os.write(fd, tasti)
            if premuto_f2:                             # non si chiude da solo: prima SIGTERM, poi SIGKILL
                attesa = time.time() - fine_f2
                try:
                    if attesa > 10:
                        os.killpg(pid, signal.SIGKILL)
                    elif attesa > 6:
                        os.killpg(pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
    finally:
        termios.tcsetattr(ingresso, termios.TCSADRAIN, vecchio_tty)
        signal.signal(signal.SIGWINCH, vecchio_winch)
        try:
            _, stato = os.waitpid(pid, 0)
            codice = os.waitstatus_to_exitcode(stato)
        except ChildProcessError:
            pass
        os.close(fd)
    if premuto_f2:
        ferma_motori()
    return codice, premuto_f2


def finestra_grande(colonne=120, righe=40, minimo=(100, 38)):
    """(1.3) Chiede al terminale di diventare colonne x righe; se resta più piccolo del minimo della cabina avvisa e
    aspetta un tasto (con un tempo massimo, così all'accensione si parte lo stesso)."""
    import shutil
    if not sys.stdout.isatty():
        return
    c, r = shutil.get_terminal_size((0, 0))
    if c >= minimo[0] and r >= minimo[1]:
        return
    sys.stdout.write(f"\033[8;{righe};{colonne}t")   # "ridimensiona la finestra" (xterm, lxterminal/VTE)
    sys.stdout.flush()
    time.sleep(0.5)
    c, r = shutil.get_terminal_size((0, 0))
    if c >= minimo[0] and r >= minimo[1]:
        return
    sys.stdout.write(f"\033[2J\033[H\033[41;97m FINESTRA PICCOLA: {c} x {r}. La cabina vuole almeno {minimo[0]} x {minimo[1]}. "
                     "\033[0m\n\nIngrandisci la finestra (doppio clic sulla barra del titolo) e premi Invio.\n"
                     "Fra 15 s parto lo stesso: si vedrà il pannello vecchio (anche dopo, ingrandendo, compare la cabina).\n")
    sys.stdout.flush()
    import select
    fine = time.time() + 15
    while time.time() < fine:
        if select.select([sys.stdin], [], [], 0.5)[0]:
            sys.stdin.readline()
            break
        c, r = shutil.get_terminal_size((0, 0))
        if c >= minimo[0] and r >= minimo[1]:
            break


def lancia(nome):
    """Fa partire il robot con 'nome' (passando da avvia_ultima_versione.sh: modelli, Cingoli_GARA, log).
    Restituisce (codice d'uscita del programma, True se si è tornati al BIOS con F2)."""
    if programma_in_corso():
        print("Il programma del robot sta già girando: non ne parte un secondo (FIX 110).")
        return None, False
    env = dict(os.environ, CINGOLI_SCELTA=nome, LANG="C.UTF-8", LC_ALL="C.UTF-8")
    script = script_avvio()
    cmd, cwd = (["bash", script], None) if script else (["bash", "./avvia.sh"], os.path.join(CASA, nome))
    # (1.3, 11/12) la cabina vuole almeno 100 x 38 (con meno la versione mostra il pannello vecchio, foto del prof 11/12:
    # finestra di circa 34 righe). Si chiede al terminale di diventare 120 x 40 e, se resta piccolo, lo si dice in rosso.
    finestra_grande()
    # (1.2) schermo e cronologia puliti: la cabina parte in alto (prima restava sotto le scritte del BIOS);
    # nel titolo della finestra il promemoria di F2
    sys.stdout.write(f"\033]0;{nome}  -  F2 o Ctrl+B = torna al BIOS\007\033[0m\033[3J\033[2J\033[H")
    sys.stdout.write(f"=== BIOS: parte {nome}   (F2 o Ctrl+B = ferma il programma e torna al BIOS) ===\n\n")
    sys.stdout.flush()
    try:
        if sys.stdin.isatty() and sys.stdout.isatty():
            return esegui_con_f2(cmd, cwd, env)
        return subprocess.call(cmd, cwd=cwd, env=env), False
    except KeyboardInterrupt:
        return 130, False


def principale(scr, args):
    S = Schermo(scr)
    stato = {"versione": versione_di_gara()}
    if not args["subito"] and not args.get("tornato") and schermata_attesa(S, args["secondi"]):
        return ("lancia", versione_di_gara())
    if args.get("messaggio"):
        stato["messaggio"] = args["messaggio"]
    while True:
        scelta = menu_principale(S, stato)
        if scelta == "1":
            nome = scegli_versione(S, stato, "Avvia una versione", "avvia")
            if nome:
                return ("lancia", nome)
        elif scelta == "2":
            nome = scegli_versione(S, stato, "Interruttori: di quale versione?", "apri")
            if nome:
                interruttori(S, stato)
        elif scelta == "3":
            versione_gara(S, stato)
        elif scelta == "4":
            controllo_pezzi(S, stato)
        elif scelta == "5":
            scatole_nere(S, stato)
        elif scelta == "6":
            ripristina(S, stato)
        elif scelta == "7":
            nome = scegli_versione(S, stato, "SuperTeam: di quale versione?", "apri")
            if nome:
                superteam(S, stato)
        elif scelta == "Q":
            return ("esci", None)


def terminale_utf8():
    """(1.4, 11/12) Foto del prof 11/12 (BIOS lanciato a mano in VNC): cabina piena di "â" e disegnata due volte. Il sistema
    è in it_IT@euro, non UTF-8: lxterminal aperto a mano mostra i caratteri della cabina come lettere strane. Se il
    terminale non è in UTF-8 e c'è lo schermo, il BIOS si riapre da solo in una finestra nuova 120 x 40 in UTF-8
    (--no-remote: un lxterminal nuovo, che non riusa quello vecchio con la lingua sbagliata)."""
    import locale
    import shutil
    lingua = " ".join(os.environ.get(v, "") for v in ("LC_ALL", "LC_CTYPE", "LANG")).upper()
    utf8 = ("UTF-8" in lingua or "UTF8" in lingua) and "utf" in (locale.getpreferredencoding(False) or "").lower()
    if utf8 or os.environ.get("BIOS_RIAPERTO"):
        return
    schermo = os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
    if schermo and shutil.which("lxterminal"):
        print("BIOS: questo terminale non e' in UTF-8 (la cabina si vedrebbe piena di lettere strane):")
        print("      lo riapro in una finestra nuova 120 x 40 in UTF-8. Questa finestra si puo' chiudere.")
        env = dict(os.environ, LANG="C.UTF-8", LC_ALL="C.UTF-8", BIOS_RIAPERTO="1")
        subprocess.Popen(["lxterminal", "--no-remote", "--geometry=120x40", "-e",
                          sys.executable, os.path.abspath(__file__)] + sys.argv[1:], env=env,
                         start_new_session=True)
        sys.exit(0)
    os.environ.update(LANG="C.UTF-8", LC_ALL="C.UTF-8")
    print("BIOS: ATTENZIONE, terminale non in UTF-8: se la cabina si vede con lettere strane apri il BIOS cosi':")
    print("      env LANG=C.UTF-8 LC_ALL=C.UTF-8 lxterminal --no-remote --geometry=120x40 -e python3 ~/bios.py")
    time.sleep(3)


def main():
    terminale_utf8()                               # (1.4)
    args = {"subito": "--subito" in sys.argv, "secondi": SECONDI_ATTESA}
    if "--secondi" in sys.argv:
        try:
            args["secondi"] = float(sys.argv[sys.argv.index("--secondi") + 1])
        except (IndexError, ValueError):
            pass
    os.environ.setdefault("ESCDELAY", "50")        # Esc risponde subito
    while True:
        try:
            azione, nome = curses.wrapper(principale, args)
        except KeyboardInterrupt:
            return
        except curses.error as e:
            print(f"BIOS: il terminale non va bene ({e}): parto con la versione di gara")
            azione, nome = "lancia", versione_di_gara()
        except Exception:
            # un errore nel BIOS non deve lasciare il robot fermo in gara: si parte con la versione di gara
            import traceback
            traceback.print_exc()
            print("BIOS: ERRORE (sopra). Parto con la versione di gara tra 3 s (Ctrl+C per fermare)")
            try:
                time.sleep(3)
            except KeyboardInterrupt:
                return
            azione, nome = "lancia", versione_di_gara()
        if azione != "lancia" or not nome:
            print("BIOS chiuso. Per riaprirlo: python3 ~/bios.py")
            return
        codice, con_f2 = lancia(nome)
        args["tornato"] = True
        if con_f2:
            args["messaggio"] = f"F2: programma di {nome} fermato (codice {codice}). Sei nel BIOS."
            continue
        args["messaggio"] = f"Il programma di {nome} si è chiuso (codice {codice}). Sei di nuovo nel BIOS."
        try:
            input("\nIl programma del robot si è chiuso. Premi Invio per tornare al BIOS...")
        except (EOFError, KeyboardInterrupt):
            return


if __name__ == "__main__":
    main()
