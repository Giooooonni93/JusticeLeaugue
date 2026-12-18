# [FIX 110] UN SOLO PROGRAMMA DEL ROBOT ALLA VOLTA. Se ne partono due (due avvii automatici, o un avvio a mano mentre
# l'altro gira) comandano gli stessi motori e leggono la stessa seriale dell'Arduino. Il primo prende un "lucchetto"
# (file LUCCHETTO in ViennaDataConf.py, bloccato con flock: si libera da solo quando il programma finisce, anche se
# si pianta); il secondo lo trova chiuso, lo dice ed esce PRIMA di aprire camere, seriale e motori.
# Nel simulatore non serve (lì le gare girano anche in parallelo).
import sys as _sys
import ViennaDataConf as RwdConf
if "finto_hw" not in _sys.modules and getattr(RwdConf, "UN_SOLO_PROGRAMMA", True):
    import fcntl as _fcntl
    import os as _os
    import time as _time
    try:
        _lucchetto = open(getattr(RwdConf, "LUCCHETTO", "/tmp/clauderob_robot.lock"), "a+")
        _fcntl.flock(_lucchetto, _fcntl.LOCK_EX | _fcntl.LOCK_NB)
        _lucchetto.seek(0)
        _lucchetto.truncate()
        _lucchetto.write(str(_os.getpid()))
        _lucchetto.flush()
    except BlockingIOError:
        try:
            _lucchetto.seek(0)
            _chi = _lucchetto.read().strip()
        except Exception:
            _chi = "?"
        print("\n*** ATTENZIONE: il programma del robot sta GIA' girando (processo " + _chi + "). ***")
        print("*** Questo secondo programma NON parte: due programmi comanderebbero gli stessi motori. ***")
        print("*** Per fermare quello che gira: chiudete la sua finestra, oppure  kill " + _chi + "  ***\n")
        _time.sleep(getattr(RwdConf, "LUCCHETTO_ATTESA_S", 20))     # così si fa in tempo a leggere
        _sys.exit(1)
    except Exception as _e:                                      # niente lucchetto: si parte lo stesso, come prima
        print("[FIX 110] lucchetto non disponibile:", _e)

from ViennaClsRobot import Robot, angle_difference
import ViennaClsWebCam as WebCam
import ViennaDataConf as RwdConf
import ViennaMonitor as Monitor   # [FIX 37] terminale chiaro, scatola nera, cruscotto 3D
import threading
from datetime import datetime
import time
import cv2
import math

PrAng=0
ArenaCompleta=False

Rwd=Robot()
Monitor.avvia(Rwd, WebCam, globals())   # [FIX 37]
VelCross=0
print("avviato robot") 
Arg=0
Nera=0
Immagine = None
# [FIX 21] Memoria degli angoli in arena: un dizionario {classe YOLO: heading}.
# Prima c'erano PosVerde/PosRosso/PosPorta, ma i numeri delle classi usati per
# salvare e per riusare non coincidevano (es. salvato con tipo==2, riusato
# con TipoAzione==3), quindi la memoria non veniva mai usata correttamente.
PosMem = {}


def log(*args):
    # [FIX 10] stampa solo se DEBUG = True in ViennaDataConf
    if RwdConf.DEBUG:
        print(*args)


def MascheraAlta(img):
    # [FIX 9] Copia il fotogramma e copre le prime SogMask righe ripetendo la
    # riga SogMask (usato in salita). Prima si modificava direttamente il
    # fotogramma condiviso con il thread della camera e, in alcuni casi, si
    # analizzava un fotogramma VECCHIO (catturato prima della manovra).
    c = img.copy()
    c[0:RwdConf.SogMask, :] = c[RwdConf.SogMask:RwdConf.SogMask+1, :]
    return c


def NuovaRun(lop=False):
    # [FIX 7] Azzera lo stato della gara (palline salvate, memoria angoli).
    # [FIX 128] lop=True (switch spento per poco): si rimisura come prima la direzione delle piastrelle (il robot è stato
    # rimesso dritto su una piastrella) e si azzerano le memorie degli angoli, ma la GARA resta com'era: palline salvate,
    # arena fatta, uscita fatta, festa fatta.
    global Arg, Nera, ArenaCompleta, PosMem, FestaFatta, RottaArena, RiferimentoGriglia, UscitaArenaFatta
    global ArenaIniziata, ArenaLibera, ArenaDaRifareFino
    PosMem = {}
    RiferimentoGriglia = None   # [FIX 62] direzione delle piastrelle, si rimisura alla partenza
    RottaArena = None       # [FIX 34]
    PorteScartate.clear()   # [FIX 38]
    if lop:
        print(f"LoP: la gara continua, arena {'fatta' if UscitaArenaFatta else 'da fare'}, "
              f"palline argento {Arg}, nere {Nera}")
        if ArenaIniziata and not UscitaArenaFatta and ArenaCompleta and getattr(RwdConf, "ARENA_RIENTRO_USCITA", True):
            # [FIX 139] LoP MENTRE CERCAVA L'USCITA. Scatola nera 23/11 12:45 (V57): palline tutte a posto (281 s), poi
            # bloccato in un angolo cercando l'uscita, LoP a 368 s; rientrato ha rifatto 69 s di ricerca libera (387-457 s)
            # prima di tornare all'uscita. Ora l'arena resta completa: rientrato, cerca subito l'uscita.
            print("LoP mentre cercavo l'uscita: quando rientro cerco subito l'uscita")
        elif ArenaIniziata and not UscitaArenaFatta and getattr(RwdConf, "ARENA_LIBERA_DOPO_LOP", True):
            # [FIX 131] LoP DENTRO L'ARENA (idea di Battista, scatola nera 19/11 11:33): il conto delle palline può
            # essere sbagliato (una nera presa per argento): rientrato, il robot riguarda tutto e porta ogni pallina
            # che vede nel suo triangolo; se per ARENA_LIBERA_MAX_S non trova niente, cerca l'uscita
            ArenaLibera = True
            ArenaCompleta = False
            print("LoP dentro l'arena: quando rientro faccio la RICERCA LIBERA (argento e nere, ognuna al suo posto)")
        elif UscitaArenaFatta and getattr(RwdConf, "LOP_RIFAI_ARENA", True):
            # [FIX 133] LoP POCO FUORI DALL'ARENA. Prova del prof del 19/11 nel simulatore (prova_nera_scambiata.py
            # inganno_lop): il robot viene rimesso al checkpoint PRIMA dell'arena, rivede l'ingresso, ma "l'arena è già
            # fatta" (FIX 66): dietrofront, linea sbagliata, altra LoP. Ora per LOP_RIFAI_ARENA_S l'ingresso vale di nuovo:
            # se lo ritrova rientra e fa la ricerca LIBERA (rimette a posto le palline); se no l'arena resta fatta.
            UscitaArenaFatta = False
            ArenaLibera = True
            ArenaCompleta = False
            ArenaDaRifareFino = time.time() + getattr(RwdConf, "LOP_RIFAI_ARENA_S", 60.0)
            print(f"LoP dopo l'arena: se entro {getattr(RwdConf, 'LOP_RIFAI_ARENA_S', 60.0):.0f} s rivedo l'ingresso, "
                  f"rifaccio l'arena (ricerca libera)")
        return
    Arg = 0
    Nera = 0
    ArenaCompleta = False
    ArenaDaRifareFino = 0.0  # [FIX 133]
    ArenaIniziata = False   # [FIX 131]
    ArenaLibera = False     # [FIX 131]
    FestaFatta = False      # [FIX 32]
    UscitaArenaFatta = False    # [FIX 66]
    print("NUOVA RUN: contatori azzerati")


RiferimentoGriglia = None   # [FIX 62] direzione delle piastrelle (gradi del giroscopio alla partenza)
UscitaArenaFatta = False    # [FIX 66] True quando il robot è uscito dall'arena (non deve più rientrarci)
StoricoRotta = []           # [FIX 62] (istante, direzione) degli ultimi 2 s di seguilinea
FestaFatta = False
RottaArena = None       # [FIX 34] direzione con cui il robot è entrato nell'arena (le pareti sono
                        # perpendicolari a questa direzione: serve per uscire dritti dalla porta)


def SpostamentoPorta(classe, rotta, rotta_porta):
    # [FIX 35] Quanti cm è spostato il centro del robot rispetto al centro della porta
    # (positivo = porta a destra). Si guardano i due stipiti nell'immagine: dall'angolo di
    # ciascuno e dalla larghezza vera della porta si ricava sia la distanza dal muro sia lo
    # spostamento laterale. Non serve sapere quanto è lontana la porta.
    # Se uno stipite esce dall'immagine il robot ruota di 20 gradi da quel lato e riguarda;
    # se la porta non si vede ruota verso dove l'aveva vista arrivando, poi arretra un po'.
    # Restituisce (spostamento in cm oppure None, secondi di retromarcia in più)
    indietro = 0.0
    girato_verso_porta = False
    ultimo_giro = 0
    k = math.tan(math.radians(112 * RwdConf.GradiPerPixelArena)) / 112    # pixel -> tangente
    for tentativo in range(6):
        time.sleep(0.15)
        ImmArena = WebCam.CamAr.capture_array()
        array = cv2.resize(ImmArena, (224, 224), interpolation=cv2.INTER_AREA)
        trovato, _, cx, _, _, _ = WebCam.CercaPortaTri(array, classe)
        _, _, hd = Rwd.GetGyro()
        psi = angle_difference(hd, rotta)              # quanto sono ruotato rispetto alla perpendicolare
        if trovato and WebCam.UltimoBox is not None:
            x1, _, x2, _ = WebCam.UltimoBox
            print(f"Porta vista da x={x1} a x={x2}, robot ruotato di {psi:.0f} gradi")
            if x1 > 3 and x2 < 220 and x2 - x1 > 10:   # entrambi gli stipiti dentro l'immagine
                t1 = math.tan(math.radians(psi) + math.atan((x1 - 112) * k))
                t2 = math.tan(math.radians(psi) + math.atan((x2 - 112) * k))
                if t2 - t1 > 0.05:
                    dist = RwdConf.LarghezzaPorta / (t2 - t1)      # distanza camera-muro
                    spost = dist * (t1 + t2) / 2 + RwdConf.DistanzaCameraArena * math.sin(math.radians(psi))
                    return spost, indietro
            elif abs(psi) < 45 and not (x1 <= 3 and x2 >= 220):   # tagliato da un lato solo
                giro = 20 if x2 >= 220 else -20                     # guardo verso lo stipite tagliato
                if ultimo_giro == -giro:
                    # ho appena guardato dall'altra parte: la porta è più larga dell'inquadratura,
                    # sono troppo vicino. Torno perpendicolare e arretro.
                    Rwd.Gira(angle_difference(rotta, hd), VelArena)
                    Rwd.Stop()
                    ultimo_giro = 0
                else:
                    Rwd.Gira(giro, VelArena)
                    Rwd.Stop()
                    ultimo_giro = giro
                    continue
        else:
            print("Porta non trovata dalla camera")
            if not girato_verso_porta:
                girato_verso_porta = True
                scarto = max(-40, min(40, angle_difference(rotta_porta, rotta)))   # dove l'avevo vista
                if abs(scarto) > 10:
                    Rwd.Gira(angle_difference((rotta + scarto) % 360, hd), VelArena)
                    Rwd.Stop()
                    continue
        if tentativo < 5:
            Rwd.Sterzo(-VelArena, 0)
            time.sleep(0.3)
            Rwd.Stop()
            indietro += 0.3
    return None, indietro


def CentraSullaPorta(rotta, classe, rotta_porta):
    # [FIX 35] Prima il robot arrivava alla porta spostato di lato di 8-10 cm (anche 30 se
    # arrivava in diagonale) e lo spigolo dell'apertura gli prendeva la fiancata.
    # Ora: misura lo spostamento con la camera, trasla di lato (gira di 90 gradi, avanza,
    # torna perpendicolare) e RIMISURA, fino a 3 volte, finché è centrato entro TolleranzaPorta.
    # Per traslare usa il laser frontale (che dopo la svolta guarda la parete laterale) se la
    # lettura è credibile, altrimenti il tempo con VelocitaArenaCmS: la rimisura corregge l'errore.
    # Restituisce i secondi di retromarcia in più fatti per vedere la porta.
    indietro = 0.0
    for giro in range(3):
        spost, indietro_mis = SpostamentoPorta(classe, rotta, rotta_porta)
        indietro += indietro_mis
        if spost is None or abs(spost) <= RwdConf.TolleranzaPorta:
            print("Centratura porta:", "porta non misurabile, salto la correzione" if spost is None else f"centrato ({spost:.1f} cm)")
            break
        print(f"Centratura porta: spostato di {spost:.1f} cm, mi sposto di lato")
        lato = 1 if spost > 0 else -1
        rotta_lato = (rotta + 90 * lato) % 360
        _, _, hd = Rwd.GetGyro()
        Rwd.Gira(angle_difference(rotta_lato, hd), VelArena)
        Rwd.Stop()
        time.sleep(0.2)
        _, f0, _ = Rwd.Distanze()
        if abs(spost) + 15 < f0 < RwdConf.LaserMaxAffidabile:     # davanti c'è la parete, lontana il giusto
            for _ in range(RwdConf.PassiMaxPorta):
                _, f, _ = Rwd.Distanze()
                if f <= f0 - abs(spost) or 0 < f < 12:
                    break
                Rwd.Dritto(int(VelArena * 0.7), 0.1, heading_ref=rotta_lato)
        else:                                       # lettura non credibile (palline, triangolo, troppo lontano)
            Rwd.Dritto(int(VelArena * 0.7), abs(spost) / RwdConf.VelocitaArenaCmS, heading_ref=rotta_lato)
        Rwd.Stop()
        _, _, hd = Rwd.GetGyro()
        Rwd.Gira(angle_difference(rotta, hd), VelArena)
        Rwd.Stop()
        time.sleep(0.2)
    _, _, hd = Rwd.GetGyro()
    Rwd.Gira(angle_difference(rotta, hd), VelArena)    # di nuovo perpendicolare (potrei aver ruotato per guardare)
    Rwd.Stop()
    return indietro


def LaserVeri():
    # [FIX 48] Come Rwd.Distanze(), ma uno 0 (laser fuori portata: non vede niente entro 1,2 m) diventa
    # LASER_LONTANO. Prima, guardando fuori dalla porta d'uscita, il laser frontale mandava 0 e il codice
    # lo prendeva per "muro a meno di 35 cm": partiva la ricerca della porta lungo la parete (video del 15/10).
    # Se Arduino non risponde da più di 0,3 s gli 0 sono finti e restano 0.
    # [FIX 173] NIENTE DECISIONI CON I LASER A ZERO. Scatola nera 10/12 12:09:58 (V64, Nano ESP32), 462,35 s: il robot è sulla
    # striscia nera dell'uscita; a 462,63 l'Arduino tace per 0,8 s (la Nano ESP32 si riavvia) e a 463,31 SquadraSullUscita /
    # CercaApertura leggono d=[0,0,0] e decidono "davanti c'è muro a 0 cm, non la porta": 66 s a cercare la porta di lato e
    # 4 "non avanzo" sugli stipiti, fuori solo a 579 s. Ora, se l'Arduino tace (o è appena ripartito), si aspetta che
    # mandi di nuovo dati veri da ARDUINO_DATI_VERI_DOPO_S (0,5 s), al massimo ARDUINO_ATTESA_MAX_S (3 s); i motori sono
    # già fermi (senza dati lo switch vale "spento"). Passato il tempo massimo restano gli 0 di prima.
    if (getattr(RwdConf, "LASER_ASPETTA_ARDUINO", True) and hasattr(Rwd, "DatiArduinoVeri")
            and not Rwd.DatiArduinoVeri()):
        t0 = time.time()
        attesa_max = getattr(RwdConf, "ARDUINO_ATTESA_MAX_S", 3.0)
        # [FIX 189] (FIX 179 del robot a ruote, V71) ARDUINO SCOLLEGATO (porta USB sparita): niente "0 = muro" dopo 3 s. Foto della cabina 11/12 09:12 (V70):
        # la Nano ESP32 si è staccata (Errno 5) e per 15 s il robot ha ripetuto "aspettato 3.0 s (ancora zitto)", poi ha
        # deciso "davanti c'è muro a 0 cm". Senza porta i motori sono fermi (switch "spento") e non c'è niente da decidere:
        # si aspetta che l'Arduino torni, al massimo ARDUINO_ASSENTE_MAX_S (60 s), scrivendolo ogni 10 s.
        avviso = t0
        conta_da = t0                                 # da quando si contano i 3 s (si riparte quando la porta torna)
        while not Rwd.DatiArduinoVeri():
            assente = getattr(Rwd, "arduino", True) is None and getattr(RwdConf, "LASER_ASPETTA_ARDUINO_ASSENTE", True)
            if assente:
                conta_da = time.time()
            if time.time() - t0 >= getattr(RwdConf, "ARDUINO_ASSENTE_MAX_S", 60.0) or (
                    not assente and time.time() - conta_da >= attesa_max):
                break
            if assente and time.time() - avviso >= 10:
                avviso = time.time()
                print(f"Laser: Arduino scollegato (porta USB sparita) da {time.time() - t0:.0f} s: aspetto che torni")
            time.sleep(0.05)
        if time.time() - t0 >= 0.2:
            print(f"Laser: l'Arduino taceva, aspettato {time.time() - t0:.1f} s "
                  f"({'dati di nuovo veri' if Rwd.DatiArduinoVeri() else 'ancora zitto: laser NON validi'})")
    d = Rwd.Distanze()
    if time.time() - getattr(Rwd, "_last_packet_time", 0) > 0.3:
        return d
    return tuple(RwdConf.LASER_LONTANO if v == 0 else v for v in d)


def AvvicinatiAllaPorta(rotta_porta):
    # [FIX 48] PRIMA IL PAVIMENTO, POI I LASER. Arrivato alla porta il robot avanza piano verso di essa
    # (al massimo AvvicinamentoPorta cm) guardando sotto il muso con la camera linea:
    #   striscia NERA    -> è l'uscita: torna dove era partito e restituisce "uscita"
    #   striscia ARGENTO -> è l'ingresso: torna dove era partito e restituisce "ingresso"
    #   muro davanti o nessuna striscia -> torna dove era partito, restituisce None
    # Torna sempre indietro perché poi EsciDallaPorta si CENTRA sulla porta prima di uscire: uscendo
    # subito appena vista la striscia, se il robot non era centrato prendeva lo stipite (simulatore).
    # Prima il robot, arrivato davanti alla porta, tornava subito indietro di 1 s allontanandosi
    # proprio dalla striscia nera, e si affidava ai laser.
    _, _, hd = Rwd.GetGyro()
    Rwd.Gira(angle_difference(rotta_porta, hd), VelArena)
    Rwd.Stop()
    VelP = int(VelArena * 0.7)                       # VelocitaArenaCmS è misurata a questa velocità
    durata = RwdConf.AvvicinamentoPorta / RwdConf.VelocitaArenaCmS
    print("Avanzo verso la porta guardando il pavimento")
    t0 = time.time()
    while time.time() - t0 < durata:
        cosa, angolo = GuardaPavimento(apertura_davanti=True)
        if cosa == "nero":
            fatto = time.time() - t0
            Rwd.Stop()
            print("Striscia NERA: questa porta è l'USCITA. Torno indietro e mi centro prima di uscire")
            Rwd.Dritto(-VelP, fatto, heading_ref=rotta_porta)
            Rwd.Stop()
            return "uscita"
        if cosa == "argento":
            fatto = time.time() - t0
            Rwd.Stop()
            print("Striscia ARGENTO sotto il muso: questa è l'INGRESSO, torno indietro")
            PorteScartate.append(rotta_porta)
            Rwd.Dritto(-VelP, fatto + 0.2, heading_ref=rotta_porta)
            Rwd.Stop()
            return "ingresso"
        _, dFr, _ = LaserVeri()
        if dFr < 8:
            print("Davanti c'è il muro: non sono dentro l'apertura")
            break
        Rwd.Dritto(VelP, 0.1, heading_ref=rotta_porta)
    fatto = time.time() - t0
    Rwd.Stop()
    print("Nessuna striscia sotto il muso: torno indietro e uso i laser")
    Rwd.Dritto(-VelP, fatto, heading_ref=rotta_porta)
    Rwd.Stop()
    return None


def EsciDallaPorta(rotta_porta, classe=0):
    # [FIX 34] USCITA DALLA PORTA con giroscopio e laser, senza manovre a tempo.
    # Prima, arrivato davanti alla porta, il robot faceva archi a tempo (indietro, Gira(7),
    # Sterzo(±60) per 1,3 s): se arrivava in diagonale o spostato di lato, finiva contro la parete.
    # 1) direzione perpendicolare al muro della porta (multiplo di 90° rispetto all'ingresso)
    if RottaArena is not None:
        k = round(angle_difference(rotta_porta, RottaArena) / 90.0)
        rotta = (RottaArena + 90 * k) % 360
    else:
        rotta = rotta_porta
    print(f"Uscita: porta verso {rotta_porta:.0f} gradi, esco perpendicolare a {rotta:.0f} gradi")
    # [FIX 48] 0) prima guardo il pavimento avvicinandomi alla porta: se c'è la striscia nera esco subito
    esito = AvvicinatiAllaPorta(rotta_porta)
    if esito == "ingresso":
        return "ingresso"
    confermata = esito == "uscita"     # striscia nera vista: la porta è davanti, i laser non servono
    Rwd.Sterzo(-VelArena, 0)            # [FIX 35] mi allontano: spazio per girare e porta tutta nell'immagine
    time.sleep(RwdConf.TempoIndietroPorta)
    Rwd.Stop()
    _, _, hd = Rwd.GetGyro()
    Rwd.Gira(angle_difference(rotta, hd), VelArena)
    Rwd.Stop()
    time.sleep(0.2)
    indietro = CentraSullaPorta(rotta, classe, rotta_porta)  # [FIX 35]
    dSx, dFr, dDx = LaserVeri()     # [FIX 48] prima Rwd.Distanze(): lo 0 "fuori portata" sembrava un muro
    # 2) se davanti c'è il muro la porta è di lato: scorro lungo la parete
    #    [FIX 48] solo se la striscia nera non ha già confermato che l'uscita è proprio davanti
    if not confermata and dFr < RwdConf.DistanzaLiberoPorta:
        lato = 1 if angle_difference(rotta_porta, rotta) > 0 else -1
        print("Muro davanti: scorro lungo la parete verso", "destra" if lato > 0 else "sinistra")
        Rwd.Gira(90 * lato, VelArena)
        Rwd.Stop()
        rotta_lungo = (rotta + 90 * lato) % 360
        trovata = False
        for _ in range(RwdConf.PassiMaxPorta):
            Rwd.Dritto(int(VelArena * 0.7), 0.1, heading_ref=rotta_lungo)
            cosa, angolo = GuardaPavimento(apertura_davanti=False)   # [FIX 48] anche qui guardo il pavimento
            if cosa == "nero":
                EsciSullaStriscia(angolo)
                return True
            dSx, dFr2, dDx = LaserVeri()             # [FIX 48] laterale a 0 = guarda dentro l'apertura
            laterale = dSx if lato > 0 else dDx      # la parete ora è dal lato opposto alla svolta
            if laterale > RwdConf.DistanzaLiberoPorta:
                trovata = True                       # il laser laterale guarda dentro l'apertura
                break
            if 0 < dFr2 < 12:
                break                                # angolo della stanza: la porta non è di qua
        if not trovata:
            Rwd.Stop()
            return False
        Rwd.Dritto(int(VelArena * 0.7), RwdConf.TempoCentroPorta, heading_ref=rotta_lungo)   # mi centro
        Rwd.Stop()
        _, _, hd = Rwd.GetGyro()
        Rwd.Gira(angle_difference(rotta, hd), VelArena)
        Rwd.Stop()
    # 3) esco dritto
    print("Esco dalla porta")
    # [FIX 46] esco guardando il pavimento: se passo sull'argento era l'ingresso e torno dentro
    esito_u = EsciControllando(rotta, RwdConf.TempoUscitaPorta + RwdConf.TempoIndietroPorta + indietro)
    if esito_u == "ingresso":
        return "ingresso"
    return esito_u != "bloccato"                       # [FIX 84] bloccato contro lo stipite: non sono uscito


PorteScartate = []      # [FIX 38] rotte (gradi) in cui il robot ha riconosciuto l'INGRESSO


def ControllaApertura():
    # [FIX 38] Con il muso dentro un'apertura del muro guarda il pavimento con la camera linea:
    # striscia ARGENTO = ingresso, striscia NERA = uscita, altrimenti None.
    img = Immagine
    if img is None:
        return None
    img = img.copy()
    cls, conf, _, _ = WebCam.VerificaVerde(img)
    if cls == "In":
        return "ingresso"
    if WebCam.StrisciaNera(img) is not None:
        return "uscita"
    return None


def ProvaApertura(rotta):
    # [FIX 38] Il robot è girato verso un'apertura: avanza piano finché la camera linea vede una striscia.
    # Restituisce (esito, passi fatti): esito = "uscita", "ingresso", "muro" o None.
    esito, passi = None, 0
    for passi in range(1, RwdConf.PassiAperturaMax + 1):
        esito = ControllaApertura()
        if esito:
            break
        _, dFr, _ = Rwd.Distanze()
        if 0 < dFr < 8:
            esito = "muro"
            break
        Rwd.Dritto(int(VelArena * 0.5), 0.1, heading_ref=rotta)
    Rwd.Stop()
    return esito, passi


def GuardaPavimento(apertura_davanti=True):
    # [FIX 39] Cosa c'è sotto il muso? "nero" (uscita, restituisce anche l'inclinazione), "argento" (ingresso) o None.
    # La striscia nera si controlla sempre (costa poco); l'argento con YOLO solo se davanti c'è un'apertura.
    img = Immagine
    if img is None:
        return None, None
    img = img.copy()
    angolo = WebCam.StrisciaNera(img)
    if angolo is not None or apertura_davanti:
        if WebCam.VerificaVerde(img)[0] == "In":
            return "argento", None
    if angolo is not None:
        return "nero", angolo
    return None, None


NeroScartatoFino = 0.0      # [FIX 104] fino a quando non considerare la striscia nera (era davanti a un muro)


def ScartaNero(motivo):
    # [FIX 104] la striscia nera appena vista non porta a una porta: per USCITA_NERO_PAUSA_S non la si guarda più,
    # altrimenti il giro dei muri la ritroverebbe subito e ci riproverebbe all'infinito
    global NeroScartatoFino
    NeroScartatoFino = time.time() + getattr(RwdConf, "USCITA_NERO_PAUSA_S", 6.0)
    print("Uscita: " + motivo)


def EsciSullaStriscia(angolo):
    # [FIX 39] Il muso è sulla striscia nera: mi metto perpendicolare alla striscia ed esco dritto.
    print(f"Striscia NERA sotto il muso (inclinata di {angolo:.0f} gradi): è l'USCITA")
    Rwd.Stop()
    Rwd.Gira(max(-80, min(80, angolo)), VelArena)
    Rwd.Stop()
    print("Esco dalla porta")
    _, _, hd = Rwd.GetGyro()
    return EsciControllando(hd, RwdConf.TempoUscitaPorta, nero_gia_visto=True) not in ("ingresso", "bloccato")   # [FIX 46] [FIX 104]


def PerimetroUscita(lato=1, davanti_al_muro=True):
    # [FIX 38] CERCA L'USCITA SEGUENDO I MURI con il laser laterale.
    # Serve quando la camera non distingue l'uscita dall'ingresso, come nell'arena della scuola dove
    # sono sullo stesso muro, separati da un pezzo di parete (video dell'8/10).
    # Il robot tiene il muro a DistanzaMuro cm; agli angoli (o davanti a un triangolo) gira di 90 gradi;
    # quando il laser laterale vede un'apertura si ferma a metà, si gira e controlla la striscia:
    # NERA = esce, ARGENTO = è l'ingresso, torna sul muro e prosegue.
    VelP = int(VelArena * 0.7)
    print("Giro dei muri: lato", "sinistro" if lato > 0 else "destro", "verso il muro")
    # 1) mi metto perpendicolare al muro più vicino a dove guardo (le pareti sono a multipli di 90 gradi
    #    rispetto alla direzione con cui sono entrato nell'arena) e ci vado vicino
    _, _, hd = Rwd.GetGyro()
    if RottaArena is not None:
        rotta = (RottaArena + 90 * round(angle_difference(hd, RottaArena) / 90.0)) % 360
    else:
        rotta = hd
    Rwd.Sterzo(-VelArena, 0)                         # un po' di spazio per girare
    time.sleep(0.4)
    Rwd.Stop()
    _, _, hd = Rwd.GetGyro()
    Rwd.Gira(angle_difference(rotta, hd), VelArena)
    Rwd.Stop()
    for _ in range(80):                              # avanti fino al muro (max 8 s)
        _, dFr, _ = LaserVeri()                      # [FIX 48]
        if 0 < dFr < RwdConf.DistanzaMuro + 8:
            break
        cosa, angolo = GuardaPavimento(apertura_davanti=dFr > RwdConf.DistanzaLiberoPorta)   # [FIX 39]
        if cosa == "nero":
            EsciSullaStriscia(angolo)
            return True
        if cosa == "argento":
            print("Davanti c'è l'ingresso: non ci passo")
            Rwd.Sterzo(-VelArena, 0)
            time.sleep(0.6)
            Rwd.Stop()
            break
        Rwd.Dritto(VelP, 0.1, heading_ref=rotta)
    Rwd.Stop()
    # 2) giro di 90 gradi: il muro resta di fianco
    _, _, hd = Rwd.GetGyro()
    rotta = (rotta + 90 * lato) % 360                # lato=+1: giro a destra e il muro resta a SINISTRA
    Rwd.Gira(angle_difference(rotta, hd), VelArena)
    Rwd.Stop()
    passi_fuori = 0
    passo = 0
    passi_meta = max(1, int(round(RwdConf.LarghezzaPorta / 2 / (RwdConf.VelocitaArenaCmS * 0.1))))
    t0 = time.time()
    while time.time() - t0 < RwdConf.TempoMaxPerimetro:
        sensori = Rwd.GetSensori()
        _, SwSf = sensori['switch']
        if not SwSf:
            Rwd.Stop()
            return False
        dSx, dFr, dDx = LaserVeri()       # [FIX 48] prima sensori['distanze']: un'apertura (laser a 0) non veniva vista
        muro = dSx if lato > 0 else dDx
        # la camera linea guarda il pavimento sotto il muso: se passo sopra la striscia NERA sono all'uscita
        # (succede quando l'uscita è proprio in fondo al muro che sto seguendo)
        passo += 1
        cosa, angolo = GuardaPavimento(apertura_davanti=(passo % 2 == 0 and dFr > RwdConf.DistanzaLiberoPorta))
        if cosa == "nero":
            EsciSullaStriscia(angolo)
            return True
        argento = cosa == "argento"
        if argento:
            print("Striscia ARGENTO davanti: è l'ingresso, non ci passo")
            PorteScartate.append(rotta)
            Rwd.Sterzo(-VelP, 0)
            time.sleep(0.6)
            Rwd.Stop()
        if argento or 0 < dFr < RwdConf.DistanzaAngolo:   # angolo, triangolo o ingresso davanti: giro dalla parte opposta al muro
            Rwd.Stop()
            rotta = (rotta + 90 * lato) % 360
            _, _, hd = Rwd.GetGyro()
            Rwd.Gira(angle_difference(rotta, hd), VelArena)
            Rwd.Stop()
            passi_fuori = 0
            continue
        if muro > RwdConf.DistanzaLiberoPorta:        # il laser laterale guarda dentro un'apertura
            passi_fuori += 1
            if passi_fuori < passi_meta:
                Rwd.Dritto(VelP, 0.1, heading_ref=rotta)
                continue
            Rwd.Stop()
            verso_muro = (rotta - 90 * lato) % 360
            _, _, hd = Rwd.GetGyro()
            Rwd.Gira(angle_difference(verso_muro, hd), VelArena)
            Rwd.Stop()
            time.sleep(0.2)
            esito, passi = ProvaApertura(verso_muro)
            print("Apertura nel muro:", {"uscita": "striscia NERA, è l'USCITA", "ingresso": "striscia ARGENTO, è l'ingresso",
                                         "muro": "era un ostacolo"}.get(esito, "nessuna striscia"))
            if esito == "uscita":
                print("Esco dalla porta")
                EsciControllando(verso_muro, RwdConf.TempoUscitaPorta, nero_gia_visto=True)   # [FIX 46]
                return True
            if esito == "ingresso":
                PorteScartate.append(verso_muro)
            Rwd.Sterzo(-VelP, 0)                      # torno sul percorso lungo il muro
            time.sleep(passi * 0.1 + 0.2)
            Rwd.Stop()
            _, _, hd = Rwd.GetGyro()
            Rwd.Gira(angle_difference(rotta, hd), VelArena)
            Rwd.Stop()
            for _ in range(30):                       # supero l'apertura finché il laser rivede il muro
                Rwd.Dritto(VelP, 0.1, heading_ref=rotta)
                d = LaserVeri()                       # [FIX 48]
                m = d[0] if lato > 0 else d[2]
                if 0 < m < RwdConf.DistanzaLiberoPorta or 0 < d[1] < RwdConf.DistanzaAngolo:
                    break
            passi_fuori = 0
            continue
        passi_fuori = 0
        if muro == 0:                                 # lettura non valida (Arduino muto): vado dritto
            Rwd.Dritto(VelP, 0.1, heading_ref=rotta)
            continue
        corr = max(-15.0, min(15.0, (muro - RwdConf.DistanzaMuro) * 1.5))
        Rwd.Dritto(VelP, 0.1, heading_ref=(rotta - lato * corr) % 360)   # mi avvicino o mi allontano dal muro
    Rwd.Stop()
    return False


def Festeggia():
    # [FIX 32] FESTEGGIAMENTO ALL'ARRIVO: gioco di luci, braccio che si alza, pinza 3 volte.
    # Le ruote restano ferme: il robot non si muove dalla linea rossa.
    print("FESTA! Percorso completato")
    Rwd.Stop()
    L1 = Rwd.linee['Luce1']
    L2 = Rwd.linee['Luce2']        # relè attivi bassi: value = 0 -> LED acceso
    # 1) i due LED si alternano
    for _ in range(RwdConf.FESTA_LAMPEGGI):
        L1.value, L2.value = 0, 1
        time.sleep(RwdConf.FESTA_TEMPO_LED)
        L1.value, L2.value = 1, 0
        time.sleep(RwdConf.FESTA_TEMPO_LED)
    # 2) il braccio si alza piano, con entrambi i LED accesi
    L1.value, L2.value = 0, 0
    Rwd.Braccio(RwdConf.FESTA_BRACCIO_BASSO)
    time.sleep(0.4)
    passo = -2 if RwdConf.FESTA_BRACCIO_ALTO < RwdConf.FESTA_BRACCIO_BASSO else 2
    for angolo in range(RwdConf.FESTA_BRACCIO_BASSO, RwdConf.FESTA_BRACCIO_ALTO + passo, passo):
        Rwd.Braccio(angolo)
        time.sleep(0.02)
    # 3) la pinza si apre e si chiude, i LED lampeggiano a tempo
    for _ in range(RwdConf.FESTA_PINZA_VOLTE):
        Rwd.Pinza(RwdConf.FESTA_PINZA_APERTA)
        L1.value, L2.value = 0, 1
        time.sleep(0.35)
        Rwd.Pinza(RwdConf.FESTA_PINZA_CHIUSA)
        L1.value, L2.value = 1, 0
        time.sleep(0.35)
    # 4) fine: LED accesi un secondo, poi spenti
    L1.value, L2.value = 0, 0
    time.sleep(1.0)
    L1.value, L2.value = 1, 1
    print("Festa finita")


def RossoNellaCamera(img):
    # [FIX 127] quanti pixel ROSSI vede la camera della linea (immagine rimpicciolita a 112 x 112)
    if img is None:
        return 0
    if img.shape[2] == 4:
        img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
    hsv = cv2.cvtColor(cv2.resize(img, (112, 112), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2HSV)
    s_min = getattr(RwdConf, "ROSSO_S_MIN", 100)
    v_min = getattr(RwdConf, "ROSSO_V_MIN", 60)
    m = cv2.inRange(hsv, (0, s_min, v_min), (10, 255, 255)) | cv2.inRange(hsv, (170, s_min, v_min), (180, 255, 255))
    return int(cv2.countNonZero(m))


def SullaLineaRossa():
    # [FIX 127] ARRIVO SOPRA LA LINEA ROSSA. Il prof (16/11): il regolamento vuole il robot fermo SULLA linea rossa, non
    # davanti. Scatole nere 16/11 V50 785 s, V51 391 s, V52 324 s: il robot si fermava appena YOLO vedeva il rosso
    # (la camera guarda 12 cm e più davanti alle ruote: il rosso restava davanti al robot, YOLO "Ro" ancora a robot fermo)
    # e faceva subito la festa. Ora: avanza piano finché il rosso esce dall'immagine (è passato sotto il muso), poi ancora
    # ARRIVO_OLTRE_S, così la striscia è sotto il robot; poi si ferma.
    vel = int(getattr(RwdConf, "ARRIVO_VEL", 30))
    soglia = getattr(RwdConf, "ARRIVO_ROSSO_PIXEL", 40)
    t0 = time.time()
    senza = 0
    massimo = 0
    Rwd.Sterzo(vel, 0)
    while time.time() - t0 < getattr(RwdConf, "ARRIVO_MAX_S", 4.0):
        if not Rwd.GetSwitch()['sw_sof']:
            Rwd.Stop()
            return False
        time.sleep(0.05)
        n = RossoNellaCamera(Immagine)
        massimo = max(massimo, n)
        senza = senza + 1 if n < soglia else 0
        if senza >= 3:                     # 3 fotogrammi di fila senza rosso: la striscia è sotto il robot
            break
    else:
        print(f"Linea rossa: dopo {getattr(RwdConf, 'ARRIVO_MAX_S', 4.0):.0f} s la vedo ancora, mi fermo qui")
    time.sleep(getattr(RwdConf, "ARRIVO_OLTRE_S", 0.6))
    Rwd.Stop()
    print(f"Sopra la linea rossa dopo {time.time() - t0:.1f} s (rosso nella camera: fino a {massimo} pixel, ora {RossoNellaCamera(Immagine)})")
    return True


def FermoSullaRossa():
    # [FIX 127] fermo del tutto per ARRIVO_FERMO_S (10 s): ruote ferme, niente braccio e niente luci; poi la festa
    secondi = getattr(RwdConf, "ARRIVO_FERMO_S", 10.0)
    print(f"Fermo sulla linea rossa per {secondi:.0f} s, poi la festa")
    t0 = time.time()
    while time.time() - t0 < secondi:
        Rwd.Stop()
        if not Rwd.GetSwitch()['sw_sof']:
            return False
        time.sleep(0.2)
    return True


def GiraVersoMemoria(TipoAzione):
    # [FIX 21] Se abbiamo già visto questo elemento, giriamo verso l'angolo
    # memorizzato. angle_difference evita giri inutili (es. 350° invece di -10°).
    if TipoAzione in PosMem:
        _, _, AngCor = Rwd.GetSensori()['imu']
        Rwd.Gira(angle_difference(PosMem[TipoAzione], AngCor), VelArena)


def MemorizzaPosizione(tipo):
    # [FIX 21] Salva l'angolo della prima volta che vediamo questa classe
    if tipo is not None and tipo not in PosMem:
        _, _, AngCor = Rwd.GetSensori()['imu']
        PosMem[tipo] = AngCor
        log("Memorizzata classe", tipo, "a", AngCor, "gradi")


def Cattura():
    global Immagine
    while True:
        Immagine = WebCam.CamSL.capture_array()   
        Imma=Immagine
        time.sleep(0.04)
        '''
        array = cv2.resize(Imma, (224, 224), interpolation=cv2.INTER_AREA)
        ora = datetime.now()
        if True:
            if array is not None:
                #i+=1
                #cv2.imshow("Foto Scattata", array)
                cv2.imwrite(f"/home/pi/OneDrive/FotoAzione/FotoA{datetime.now()}.jpg", array)
                #print(f"foto{datetime.now()}.jpg salvata")
                time.sleep(0.15)
        '''
def FotogrammaNuovo(n=2, tmax=0.5):
    # [FIX 44] Aspetta n fotogrammi NUOVI della camera linea (scattati dopo questo momento).
    # Dopo una rotazione il fotogramma in memoria può essere stato scattato mentre il robot girava ancora.
    vecchio = Immagine
    visti = 0
    t0 = time.time()
    while visti < n and time.time() - t0 < tmax:
        if Immagine is not vecchio:
            visti += 1
            vecchio = Immagine
        time.sleep(0.01)
    return Immagine


VideoThred = threading.Thread(target=Cattura, daemon=True)
VideoThred.start()

print("Avviata CAM Seguilinea")

############## SEGUILINEA   ###############
Kp=RwdConf.Kp
Ki=RwdConf.Ki
Kd=RwdConf.Kd

Vel=RwdConf.Vel
VelCross=RwdConf.VelCrs
Alfa = RwdConf.Alfa
VelArena=RwdConf.VelArena
VelSl=Vel
def compute_tilt(pitch, roll):
    return math.sqrt(pitch*pitch + roll*roll)


# [FIX 165] COL CUOPPO (robot coi cingoli) le funzioni della pinza fanno la cosa corrispondente col cuoppo:
#   AbbassaPinza = cuoppo giù sulla pallina, AlzaPinza / CaricaPalla = cuoppo su (la pallina resta tra gli elastici),
#   ApriPinza / ChiudiPinza = niente (gli elastici fanno da soli), SvuotaPinza = cuoppo girato all'indietro (scarico).
# Così il resto del programma (arena, triangoli, festa) resta quello del robot a ruote.
def AbbassaPinza():
    if getattr(RwdConf, "CUOPPO", True):
        Rwd.MuoviCuoppo(RwdConf.CUOPPO_GIU)
        return
    VelAz=0.03       # Per rallentare  AUMENTA per accellerare diminuisci
    pas=2
    Start=40    #20
    End=178
    for i in range(Start,End+pas,pas):
        Rwd.Braccio(i)
        time.sleep(VelAz)
  
def AlzaPinza():
    if getattr(RwdConf, "CUOPPO", True):
        Rwd.MuoviCuoppo(RwdConf.CUOPPO_SU)
        return
    VelAz=0.03      # Per rallentare  AUMENTA per accellerare diminuisci
    pas=-2
    Start=178
    End=40  #20
    for i in range(Start,End+pas,pas):
        Rwd.Braccio(i)
        time.sleep(VelAz)
  
        
def CaricaPalla():
    if getattr(RwdConf, "CUOPPO", True):
        Rwd.MuoviCuoppo(RwdConf.CUOPPO_SU)
        return
    VelAz=0.05      # Per rallentare  AUMENTA per accellerare diminuisci
    pas=-5
    Start=170
    End=40  #20
    for i in range(Start,End+pas,pas):
        if i== 60:
            Rwd.Pinza(120)
            time.sleep(0.1)
            Rwd.Pinza(98)
            time.sleep(0.1)
            Rwd.Pinza(120)
            time.sleep(0.1)
            Rwd.Pinza(98)            
        Rwd.Braccio(i)
        time.sleep(VelAz)


def ApriPinza():
    if getattr(RwdConf, "CUOPPO", True):
        return
    VelAz=0.05      # Per rallentare  AUMENTA per accellerare diminuisci
    pas=2
    Start=98 #95
    End=160
    for i in range(Start,End+pas,pas):
        Rwd.Pinza(i)
        time.sleep(VelAz)

    
def ChiudiPinza():
    if getattr(RwdConf, "CUOPPO", True):
        return
    VelAz=0.05      # Per rallentare  AUMENTA per accellerare diminuisci
    pas=-2
    Start=160
    End=98 #95 
    
    for i in range(Start,End+pas,pas):
        Rwd.Pinza(i)
        time.sleep(VelAz)

def ScaricaCuoppo():
    # [FIX 165] il cuoppo si gira ALL'INDIETRO: la pallina esce dagli elastici. Qualche scossa per aiutarla, poi su.
    Rwd.MuoviCuoppo(RwdConf.CUOPPO_SCARICO)
    time.sleep(0.3)
    for _ in range(int(getattr(RwdConf, "CUOPPO_SCUOTI", 2))):
        Rwd.Cuoppo(RwdConf.CUOPPO_SCARICO + (8 if RwdConf.CUOPPO_SCARICO < RwdConf.CUOPPO_SU else -8))
        time.sleep(0.12)
        Rwd.Cuoppo(RwdConf.CUOPPO_SCARICO)
        time.sleep(0.12)
    time.sleep(0.3)
    esito = Rwd.PallinaNelCuoppo(attesa=0.5) if getattr(RwdConf, "CUOPPO_LASER", True) else None
    if esito is True:
        Monitor.evento(f"Scarico: la pallina è ancora nel cuoppo (laser {Rwd.LaserCuoppo()} cm): scuoto ancora", "arena")
        for _ in range(3):
            Rwd.Cuoppo(RwdConf.CUOPPO_SU)
            time.sleep(0.25)
            Rwd.Cuoppo(RwdConf.CUOPPO_SCARICO)
            time.sleep(0.35)
        esito = Rwd.PallinaNelCuoppo(attesa=0.5) if getattr(RwdConf, "CUOPPO_LASER", True) else None
    if esito is not True:
        Monitor.evento("Pallina scaricata: il cuoppo è vuoto", "arena")      # [FIX 170] qui suona "salvata"
    Rwd.MuoviCuoppo(RwdConf.CUOPPO_SU)


def PrendiConCuoppo():
    # [FIX 165] PRESA COL CUOPPO (al posto di: pinza giù, avanti, chiudi, su). La pallina è davanti, vicina e centrata.
    # 1) un poco indietro: il cuoppo scendendo non deve spingere via la pallina;
    # 2) cuoppo a metà (davanti alla pallina) e avanti piano: la pallina finisce sotto il cuoppo;
    # 3) cuoppo giù: gli elastici si allargano e la pallina entra; ancora un poco avanti per infilarla bene;
    # 4) cuoppo su: la pallina resta tra gli elastici. Se c'è, lo dice il laser dentro il cuoppo (FIX 164).
    Monitor.evento("Presa col cuoppo", "arena")
    if getattr(RwdConf, "PRESA_COL_LASER", True):
        # [FIX 168] PRESA GUIDATA DAL LASER ANTERIORE. Simulatore coi cingoli (Simulatore_Cingoli_V1, arena e scuola,
        # semi 1-2): 16 prese su 16 a vuoto. Il robot era centrato (meno di 2 cm di lato) ma quando il cuoppo
        # scendeva la pallina era 17,5-18,6 cm davanti al centro, 5-6 cm oltre il cuoppo: l'avvicinamento è quello
        # della pinza del robot a ruote (prendeva fino a 21 cm) e gli spostamenti a tempo non bastano. Il laser
        # anteriore coi cingoli è a circa 4 cm d'altezza e VEDE la pallina (leggeva 6-8 cm): ci si avvicina piano col
        # cuoppo alzato finché legge PRESA_LASER_CM (la pallina è sotto il cuoppo), poi il cuoppo scende.
        d = AvvicinatiColLaser()
        Monitor.evento(f"Pallina davanti a {d} cm (laser anteriore): abbasso il cuoppo", "arena")
        Rwd.MuoviCuoppo(RwdConf.CUOPPO_GIU)
        time.sleep(0.3)
        spingi = getattr(RwdConf, "PRESA_LASER_SPINGI_S", 0.0)
        if spingi > 0:
            Rwd.Sterzo(int(VelArena * 0.5), 0)
            time.sleep(spingi)
            Rwd.Stop()
        time.sleep(0.2)
        Rwd.MuoviCuoppo(RwdConf.CUOPPO_SU)
        time.sleep(0.3)
        return
    if RwdConf.PRESA_INDIETRO_S > 0:
        Rwd.Sterzo(-VelArena, 0)
        time.sleep(RwdConf.PRESA_INDIETRO_S)
        Rwd.Stop()
    Rwd.MuoviCuoppo(RwdConf.PRESA_META)
    time.sleep(0.2)
    Rwd.Sterzo(int(VelArena * 0.6), 0)
    time.sleep(RwdConf.PRESA_AVANTI_S)
    Rwd.Stop()
    Rwd.MuoviCuoppo(RwdConf.CUOPPO_GIU)
    time.sleep(0.3)
    if RwdConf.PRESA_SPINGI_S > 0:
        Rwd.Sterzo(int(VelArena * 0.5), 0)
        time.sleep(RwdConf.PRESA_SPINGI_S)
        Rwd.Stop()
    time.sleep(0.2)
    Rwd.MuoviCuoppo(RwdConf.CUOPPO_SU)
    time.sleep(0.3)


def AvvicinatiColLaser():
    # [FIX 168] avanti piano (stessa rotta, niente rotazioni sul posto) finché il laser anteriore legge PRESA_LASER_CM;
    # se la pallina è già più vicina, un poco indietro. Mediana delle ultime 3 letture (una lettura sbagliata non
    # ferma il robot). Al massimo PRESA_LASER_MAX_S secondi. Restituisce l'ultima distanza letta (cm).
    obiettivo = getattr(RwdConf, "PRESA_LASER_CM", 1.5)
    vel = max(1, int(VelArena * getattr(RwdConf, "PRESA_LASER_VEL", 0.4)))
    _, _, rotta = Rwd.GetGyro()
    t0 = time.time()
    ultime, dm = [], None
    while time.time() - t0 < getattr(RwdConf, "PRESA_LASER_MAX_S", 3.0):
        d = Rwd.Distanze()[1]
        ultime = (ultime + [d if d > 0 else RwdConf.LASER_LONTANO])[-3:]
        dm = sorted(ultime)[len(ultime) // 2]
        if len(ultime) < 3:
            time.sleep(0.05)
            continue
        if dm < obiettivo - 1.0:
            Rwd.Dritto(-vel, 0.05, heading_ref=rotta, ruota=False)      # troppo vicina: un poco indietro
        elif dm <= obiettivo:
            break
        else:
            Rwd.Dritto(vel, 0.05, heading_ref=rotta, ruota=False)
    Rwd.Stop()
    return dm


def PallinaPresa():
    # [FIX 165] la pallina è nel cuoppo? Col laser del cuoppo (CUOPPO_LASER) o con lo switch 1 come il robot a ruote.
    if getattr(RwdConf, "CUOPPO", True) and getattr(RwdConf, "CUOPPO_LASER", True):
        esito = Rwd.PallinaNelCuoppo(attesa=1.0)
        if esito is None:
            # laser muto o letture incerte: meglio provare a scaricare (perdo qualche secondo) che riprendere per sempre
            Monitor.evento(f"Laser del cuoppo incerto ({Rwd.LaserCuoppo()} cm): la considero presa", "arena")
            return True
        return esito
    sensori = Rwd.GetSensori()
    return sensori['switch'][0]


def MostraLaSchiena():
    # [FIX 165] SCARICO DI SCHIENA: il cuoppo si gira all'indietro e la pallina esce DIETRO il robot. Accostato al
    # triangolo col muso (AccostaTriangolo), il robot si gira di SCARICO_GIRA_GRADI e ci va in retromarcia. Dietro non
    # ci sono laser: retromarcia a tempo, fermandosi prima se il robot non si muove più (laser davanti e rotta fermi).
    Monitor.evento("Scarico di schiena: mi giro e vado indietro verso il triangolo", "arena")
    GiraInArena(getattr(RwdConf, "SCARICO_GIRA_GRADI", 180))
    Rwd.Stop()
    _, _, rotta = Rwd.GetGyro()
    t0 = time.time()
    storia = []
    while time.time() - t0 < getattr(RwdConf, "SCARICO_RETRO_S", 0.8):
        Rwd.Dritto(-int(VelArena * 0.5), 0.1, heading_ref=rotta, ruota=False)
        _, dFr, _ = LaserVeri()
        storia = (storia + [dFr])[-5:]
        if time.time() - t0 > 0.4 and len(storia) == 5 and max(storia) - min(storia) < 1:
            Monitor.evento("Retromarcia allo scarico: non mi muovo più, sono contro il bordo", "arena")
            break
    Rwd.Stop()


def SvuotaPinza():
    if getattr(RwdConf, "CUOPPO", True):
        ScaricaCuoppo()
        return
    VelAz=0.03       # Per rallentare  AUMENTA per accellerare diminuisci
    pas=2
    Start=40
    End=116
    for i in range(Start,End+pas,pas):
        Rwd.Braccio(i)
        time.sleep(VelAz)  
    ApriPinza()
    time.sleep(2)
    Rwd.Braccio(120)
    time.sleep(0.05)
    Rwd.Braccio(116)
    time.sleep(0.05)
    Rwd.Braccio(120)
    time.sleep(0.05)    
    Rwd.Braccio(116)
    time.sleep(0.05)    
    pas2=-2
    Start2=116
    End2=40  
    for i in range(Start2,End2+pas,pas2):
        Rwd.Braccio(i)
        time.sleep(VelAz)    
    Rwd.Braccio(End2)


def AvanzaSullIncrocio(tempo_riserva, massimo_s=None):
    # [FIX 41] PORTA IL CENTRO DELLE RUOTE SOPRA L'INCROCIO prima di girare.
    # Il robot gira attorno al centro delle ruote, che è 11,5 cm dietro il muso. Prima avanzava per un
    # tempo fisso e nel video del 12/10 iniziava a girare circa 11 cm prima dell'incrocio: dopo la
    # svolta la linea nuova restava di lato e il seguilinea lo riportava sulla linea vecchia.
    # Ora guarda la linea trasversale scorrere nell'immagine: da come si sposta calcola la velocità vera
    # e, quando la linea passa sotto il muso, avanza ancora di DistanzaMusoRuote cm.
    # Se la linea trasversale non si vede, avanza per il tempo di prima (tempo_riserva).
    _, _, h0 = Rwd.GetGyro()
    t0 = time.time()
    Rwd.Sterzo(VelCross, 0)
    oss = []
    while time.time() - t0 < 1.5:
        becc = Rwd.GetSensori()['imu'][0] if getattr(RwdConf, "VERDE_SALITA_AVANZA", True) else 0.0   # [FIX 118]
        cm = WebCam.DistanzaLineaTrasversale(Immagine, becc)
        if cm is None:
            break
        if not oss or oss[-1][1] != cm:
            oss.append((time.time(), cm))
        time.sleep(0.03)
    v = None
    if len(oss) >= 2 and oss[-1][0] - oss[0][0] > 0.1 and oss[0][1] - oss[-1][1] > 1.0:
        v = (oss[0][1] - oss[-1][1]) / (oss[-1][0] - oss[0][0])          # cm/s
    if v and 3 < v < 60:
        resto = (RwdConf.DistanzaMusoRuote + max(0.0, oss[-1][1])) / v - (time.time() - oss[-1][0])
        if massimo_s is not None:                    # [FIX 135] in cima alla rampa: mai oltre massimo_s in tutto
            resto = min(resto, massimo_s - (time.time() - t0))
        time.sleep(max(0.0, min(1.5, resto)))
        print(f"Incrocio: velocità {v:.0f} cm/s, ruote sopra l'incrocio")
    else:
        time.sleep(max(0.0, tempo_riserva - (time.time() - t0)))
    return h0


def CompletaSvolta(verso, h0=None):
    # [FIX 41] FINISCE LA SVOLTA: dopo la svolta di base (SVOLTA_BASE gradi) il robot continua a ruotare
    # PIANO sul posto finché la linea nuova è davanti al muso. Non usa tanti Gira(10): con angoli così
    # piccoli Gira supera il bersaglio (nel simulatore 25-30 gradi per ogni "10").
    # Non gira mai oltre SVOLTA_MAX gradi dalla direzione di partenza; se non trova la linea si mette
    # a 90 gradi esatti col giroscopio e lascia fare al seguilinea.
    t0 = time.time()
    while time.time() - t0 < 3.0:
        if WebCam.LineaAlCentro(Immagine):
            Rwd.Stop()
            if h0 is not None:
                _, _, hd = Rwd.GetGyro()
                print(f"Svolta completata: linea davanti dopo {abs(angle_difference(hd, h0)):.0f} gradi")
            return True
        if h0 is not None:
            _, _, hd = Rwd.GetGyro()
            if abs(angle_difference(hd, h0)) >= RwdConf.SVOLTA_MAX:
                break
        Rwd.Sterzo(RwdConf.VelCrs, 100 * verso)    # rotazione lenta sul posto
        time.sleep(0.04)
    Rwd.Stop()
    if h0 is not None:
        _, _, hd = Rwd.GetGyro()
        Rwd.Gira(angle_difference((h0 + 90 * verso) % 360, hd), VelCross)
        Rwd.Stop()
    print("Svolta: linea non trovata davanti, mi metto a 90 gradi e continua il seguilinea")
    return False


def SvoltaInDiscesa(verso):
    if RaddrizzaSulleRuote(conferma=False, attendi=0.3):   # [FIX 129] col muso a -60 non è una discesa: prima su 4 ruote
        return
    # [FIX 118] usata anche per il verde IN SALITA (beccheggio sopra +10). Scatola nera 16/11 V50, 282 e 348 s: alla
    # rotonda in cima alla rampa (beccheggio +17/+21) il robot faceva "VADO DRITTO POI GIRO": 1,3 s avanti alla cieca
    # e svolta di 37-42 gradi; a 282 s è finito fuori dalla pista (la camera vedeva il pavimento), a 348 s è uscito
    # dalla rotonda dal ramo sbagliato. Qui invece si avanza guardando la linea trasversale (ruote sopra l'incrocio).
    # [FIX 115] SVOLTA AL VERDE IN DISCESA (beccheggio sotto -10). Scatola nera 13/11 V48 (75, 92, 108, 125 s): in fondo
    # alla discesa, all'incrocio a + coi due verdi, il robot arretrava 0,6 s ("INDIETRO DRITTO POI GIRO"), avanzava 0,5 s
    # e girava di 37 gradi: girava circa 10 cm PRIMA dell'incrocio, la camera vedeva ancora la linea DRITTA e il
    # seguilinea riprendeva quella (4 volte su 4, poi LoP). In piano la stessa svolta riusciva (200 e 297 s).
    # Ora niente retromarcia: AvanzaSullIncrocio porta le ruote sopra l'incrocio guardando la linea trasversale
    # scorrere nella camera (come le svolte "nuove", FIX 41), poi Gira(SVOLTA_BASE) e CompletaSvolta finisce la curva
    # finché la linea nuova è davanti (mai oltre SVOLTA_MAX; se non la trova si mette a 90 gradi).
    # Se la linea trasversale non è ancora nell'immagine, avanza piano finché compare (al massimo 1 s): nel simulatore
    # 2 prove su 6 partivano senza vederla e AvanzaSullIncrocio avanzava solo 0,5 s (ruote 14 cm prima dell'incrocio).
    # [FIX 121] VELOCITA' MINIMA. Scatola nera 16/11 V51 12:00, 74 e 106 s: in discesa leggera (-13/-16 gradi) la velocità
    # degli incroci era 14 (47 x 0,3): i servo non ce la facevano, il laser davanti restava fermo a 24 cm e il robot era
    # fermo sull'incrocio (due LoP). Ora durante questa svolta almeno VERDE_PENDENZA_VEL_MIN.
    global VelCross
    vel_prima = VelCross
    VelCross = max(VelCross, int(getattr(RwdConf, "VERDE_PENDENZA_VEL_MIN", 22)))
    try:
        MemorizzaSvolta(verso)
        becc = Rwd.GetSensori()['imu'][0]
        salita_finita = False
        if becc > getattr(RwdConf, "VERDE_SALITA_GRADI", 10) and getattr(RwdConf, "VERDE_SALITA_FINISCI", True):
            # [FIX 135] ROTONDA IN CIMA ALLA RAMPA, ANCORA. Scatole nere 23/11 V56: 5 volte su 5 (10:30 a 76, 109, 143 s;
            # 10:58 a 39 e 99 s) il verde è visto ("Verde in salita") quando il robot ha ancora le ruote sulla rampa
            # (beccheggio +19/+21): la camera è 12 cm davanti. Avanzava 1,5-2,6 s a velocità 22, ma in salita quasi non si
            # muove: alla svolta il beccheggio era ancora +19/+24, ha girato SULLA RAMPA (rollio -24), è scivolato indietro
            # e giù: LoP ogni volta. Ora prima FINISCE LA SALITA (velocità VERDE_SALITA_VEL, finché il beccheggio scende
            # sotto VERDE_SALITA_PIANO_GRADI), poi cerca l'incrocio sul piano come sempre.
            print(f"Verde in salita: prima finisco la salita (beccheggio {becc:+d}), poi cerco l'incrocio")
            t1 = time.time()
            piano_da = None
            b = becc
            Rwd.Sterzo(int(getattr(RwdConf, "VERDE_SALITA_VEL", 34)), 0)
            while time.time() - t1 < getattr(RwdConf, "VERDE_SALITA_MAX_S", 4.0):
                time.sleep(0.03)
                b = Rwd.GetSensori()['imu'][0]
                if b < getattr(RwdConf, "VERDE_SALITA_PIANO_GRADI", 8):
                    piano_da = piano_da or time.time()
                    if time.time() - piano_da > 0.2:
                        break
                else:
                    piano_da = None
            Rwd.Sterzo(VelCross, 0)
            salita_finita = b < getattr(RwdConf, "VERDE_SALITA_PIANO_GRADI", 8)
            print(f"Salita finita dopo {time.time() - t1:.1f} s (beccheggio {b:+d}): ancora un poco e giro")
        if salita_finita:
            # [FIX 135] in cima alla rampa le ruote sono a pochi cm dall'incrocio (simulatore: 6,5 cm prima del cerchio
            # della rotonda, 12 cm prima del centro di un incrocio a +). Si misura la linea trasversale come sempre, ma
            # alla rotonda la misura sbaglia (vede l'arco: nel simulatore 15 cm oltre), quindi al massimo
            # VERDE_SALITA_DOPO_MAX_S; se non si misura, VERDE_SALITA_DOPO_S (sul robot vero circa 10 cm/s).
            h0 = AvanzaSullIncrocio(getattr(RwdConf, "VERDE_SALITA_DOPO_S", 0.6),
                                    getattr(RwdConf, "VERDE_SALITA_DOPO_MAX_S", 1.0))
            Rwd.Gira(RwdConf.SVOLTA_BASE * verso, VelCross)
            CompletaSvolta(verso, h0)
            AvviaPausaVerdi()
            return
        t0 = time.time()
        Rwd.Sterzo(VelCross, 0)
        while WebCam.DistanzaLineaTrasversale(Immagine) is None and time.time() - t0 < 1.0:
            time.sleep(0.03)
        # [FIX 124] ROTONDA IN CIMA ALLA RAMPA. Scatola nera 16/11 V52 12:37, 50 e 82 s: davanti alla rotonda non c'è una
        # linea trasversale dritta (il calcolo prendeva il bordo alto del cerchio o lo scotch della rampa), la velocità non
        # si misurava e il robot avanzava solo i 0,5 s di riserva (circa 5 cm): girava 15 cm prima del cerchio e prendeva la
        # curva sotto la rampa. Ora, se non si misura, avanza VERDE_PENDENZA_RISERVA_S (1,5 s: circa 15 cm a velocità 22,
        # cioè 10 cm/s misurati sul robot vero a 112,7 s). Sugli incroci a + e a T la misura riesce e non cambia niente.
        h0 = AvanzaSullIncrocio(float(getattr(RwdConf, "VERDE_PENDENZA_RISERVA_S", 1.5)))
        Rwd.Gira(RwdConf.SVOLTA_BASE * verso, VelCross)
        CompletaSvolta(verso, h0)
        AvviaPausaVerdi()
    finally:
        VelCross = vel_prima


TaraturaLineaDaRifare = False   # [FIX 120] la taratura all'avvio del programma è venuta male: si rifà allo switch
ArenaEntrata = False        # [FIX 117] True solo quando il seguilinea è finito perché il robot è ENTRATO nell'arena
ArenaIniziata = False       # [FIX 131] il robot ha già cominciato a cercare le palline in questa gara
ArenaLibera = False         # [FIX 131] ricerca LIBERA: prende argento e nere, ognuna nel suo triangolo
ArenaDaRifareFino = 0.0     # [FIX 133] dopo una LoP poco fuori dall'arena: fino a quando l'ingresso vale di nuovo


def SwitchConfermatoSpento():
    # [FIX 117] Lo switch è spento DAVVERO? Scatola nera 16/11 V50, 227 s: appena riacceso lo switch (l'Arduino
    # riprendeva a parlare dopo 4 minuti di silenzio) il seguilinea ha letto "spento" per un attimo, si è fermato e
    # il programma è passato all'ARENA in mezzo alla pista. Ora si fermano subito i motori e si aspetta fino a
    # SWITCH_CONFERMA_S: se lo switch torna acceso era solo un disturbo e il seguilinea continua.
    Rwd.Stop()
    t0 = time.time()
    while time.time() - t0 < getattr(RwdConf, "SWITCH_CONFERMA_S", 0.5):
        time.sleep(0.05)
        if Rwd.GetSensori()['switch'][1]:
            print(f"Switch spento solo per {time.time() - t0:.2f} s: era un disturbo, continuo")
            return False
    return True


FineSvoltaVerde = 0.0       # [FIX 92] quando è finita l'ultima svolta al verde (destra o sinistra)
SvoltaAttesa = None         # [FIX 71] (istante, direzione attesa dopo l'ultima svolta a 90 gradi a un incrocio)
                            # [FIX 101] + verso della svolta (+1 destra, -1 sinistra)
IngressoLato = 0            # [FIX 101] da che parte spostarsi davanti alla porta: +1 destra, -1 sinistra, 0 non si sa
UltimaAltalena = 0.0        # [FIX 102] istante dell'ultima altalena riconosciuta
VerdeInSalita = [None]      # [FIX 138] (verso, istante) del verde visto mentre il robot era ancora in salita
SalitaDa = [None]           # [FIX 138] da quando il robot sta salendo
PianoVisto = [0]            # [FIX 138] letture di fila in piano dopo la salita
PianoDa = [None]            # [FIX 143] da quando il robot è di nuovo in piano
StoriaOscilla = []          # [FIX 141] (istante, rotta, segno della sterzata forte) nel seguilinea
OscillaPausaFino = [0.0]    # [FIX 141] dopo un'uscita dall'oscillazione, per un po' non si ricontrolla


def ControllaFineSalita(becc):
    # [FIX 138] FINE DELLA SALITA LUNGA: MI FERMO E GUARDO (idea del prof, 23/11). Scatole nere 23/11 V57 (12:25, 12:35,
    # 12:45): alla rotonda in cima alla salita il verde viene visto quando il robot è ancora sulla rampa, spesso di
    # traverso (12:35: rotta 45 gradi, rollio 8-10); il FIX 135 finiva la salita andando DRITTO e il robot usciva dalla
    # linea fino al bordo della piastrella alta (laser davanti e destro 432 e 494 cm: vuoto). Ora in salita il verde si
    # ricorda e si continua a seguire la linea; appena il robot è di nuovo in piano (dopo almeno FINE_SALITA_MIN_S di
    # salita) si ferma FINE_SALITA_PAUSA_S, riguarda la camera e decide da fermo.
    if not getattr(RwdConf, "FINE_SALITA_GUARDA", True):
        return False
    ora = time.time()
    if ora - UltimaAltalena < 6.0:                      # l'altalena ha la sua procedura
        SalitaDa[0] = None
        return False
    if becc > getattr(RwdConf, "FINE_SALITA_INIZIO_GRADI", 12):
        if SalitaDa[0] is None:
            SalitaDa[0] = ora
        PianoVisto[0] = 0
        return False
    if becc < -5:
        SalitaDa[0] = None
        PianoDa[0] = None
        return False
    if SalitaDa[0] is None:
        return False
    if becc > getattr(RwdConf, "FINE_SALITA_PIANO_GRADI", 8):
        PianoVisto[0] = 0
        PianoDa[0] = None
        return False
    PianoVisto[0] += 1
    if PianoVisto[0] < getattr(RwdConf, "FINE_SALITA_LETTURE", 1):    # letture di fila in piano
        return False
    PianoDa[0] = None
    durata = ora - SalitaDa[0]
    SalitaDa[0] = None
    PianoVisto[0] = 0
    if durata < getattr(RwdConf, "FINE_SALITA_MIN_S", 2.0):
        return False
    pausa = getattr(RwdConf, "FINE_SALITA_PAUSA_S", 1.5)
    Rwd.Stop()
    print(f"Fine della salita (durata {durata:.0f} s): mi fermo {pausa:.1f} s e guardo")
    # [FIX 143] NON IN CIMA ALL'ALTALENA. Scatola nera 24/11 11:05 (V58), 21, 64 e 97 s: sull'altalena il beccheggio passa da
    # +23 a -60 e attraversa lo zero: "Fine della salita: mi fermo e guardo" proprio sul perno, 1,5 s fermo sulla tavola.
    # Ora se durante la sosta il beccheggio scende sotto -FINE_SALITA_ALTALENA_GRADI (la tavola si abbassa) la sosta finisce
    # subito e ci pensa la procedura dell'altalena (ControllaAltalena, colpetti se resta sul muso).
    t_p = time.time()
    while time.time() - t_p < pausa:
        time.sleep(0.05)
        if getattr(RwdConf, "FINE_SALITA_NO_ALTALENA", True) and \
                Rwd.GetSensori()['imu'][0] < -getattr(RwdConf, "FINE_SALITA_ALTALENA_GRADI", 10):
            print("Era l'altalena (la tavola si abbassa): niente sosta, ci pensa la procedura dell'altalena")
            VerdeInSalita[0] = None
            return False
    FotogrammaNuovo()
    Incr, _, _, _ = WebCam.VerificaVerde(Immagine)
    ricordo = VerdeInSalita[0]
    VerdeInSalita[0] = None
    if ricordo is not None and ora - ricordo[1] > getattr(RwdConf, "VERDE_SALITA_RICORDO_S", 10.0):
        ricordo = None
    nomi = {1: "DESTRA", -1: "SINISTRA"}
    if Incr in ("Sx", "Dx"):
        print(f"In piano vedo il verde a {nomi[1 if Incr == 'Dx' else -1]}: lo prendo da qui")
        return True                                     # ci pensa il seguilinea, in piano
    if ricordo is not None:
        verso = ricordo[0]
        print(f"Il verde visto in salita (a {nomi[verso]}) è sotto il robot: avanzo sull'incrocio e giro a {nomi[verso]}")
        MemorizzaSvolta(verso)
        Rwd.Sterzo(VelCross, 0)
        h0 = AvanzaSullIncrocio(getattr(RwdConf, "VERDE_SALITA_DOPO_S", 0.6),
                                getattr(RwdConf, "VERDE_SALITA_DOPO_MAX_S", 1.0))
        Rwd.Gira(RwdConf.SVOLTA_BASE * verso, VelCross)
        CompletaSvolta(verso, h0)
        AvviaPausaVerdi()
        return True
    print("Fine della salita: nessun verde, continuo a seguire la linea")
    return True


def ControllaOscillazione(segno):
    # [FIX 141] DESTRA-SINISTRA SENZA FINE. Scatola nera 23/11 12:25 (V57), 176-187 s, piastrella col quadrato (foto del
    # prof): nell'angolo del quadrato la camera vede il nero nelle bande di destra e di sinistra, il seguilinea alterna
    # "BOOOOOSter DX" e "Destro-Sinistro" (sterzo +100 / -145) e la rotta resta tra 5 e 30 gradi per 11 s, poi LoP.
    # Se per OSCILLA_FINESTRA_S le sterzate forti cambiano verso almeno OSCILLA_CAMBI volte e la rotta non cambia di
    # più di OSCILLA_GRADI, il robot si ferma, guarda se c'è un verde e, se no, passa l'angolo girando dalla parte
    # della spinta (finché la linea è davanti) e avanza un poco.
    if not getattr(RwdConf, "OSCILLA_CONTROLLO", True):
        return False
    ora = time.time()
    _, _, hd = Rwd.GetGyro()
    StoriaOscilla.append((ora, hd, segno))
    finestra = getattr(RwdConf, "OSCILLA_FINESTRA_S", 6.0)
    while StoriaOscilla and ora - StoriaOscilla[0][0] > finestra:
        StoriaOscilla.pop(0)
    if ora < OscillaPausaFino[0] or len(StoriaOscilla) < 8 or ora - StoriaOscilla[0][0] < 0.8 * finestra:
        return False
    segni = [(1 if x[2] > 0 else -1) for x in StoriaOscilla if x[2]]
    cambi = sum(1 for a, b in zip(segni, segni[1:]) if a != b)
    spinte_n = sum(1 for x in StoriaOscilla if abs(x[2]) == 2)          # quante "BOOOOOSter" nella finestra
    h0 = StoriaOscilla[0][1]
    giro = max(abs(angle_difference(x[1], h0)) for x in StoriaOscilla)
    # [FIX 180] V33, seme 2014, 30–44 s. Spinte a sinistra senza avanzare.
    # Recupero adattato dalla V64 locale. Una curva che sta girando va lasciata finire.
    if (getattr(RwdConf, "CURVA_RECUPERO", False) and abs(segno) == 2
            and giro <= getattr(RwdConf, "CURVA_STALLO_GRADI", 16)
            and not any(x[2] == -segno for x in StoriaOscilla)
            and spinte_n >= getattr(RwdConf, "CURVA_QUOTA_SPINTE", 0.30) * len(StoriaOscilla)):
        StoriaOscilla.clear()
        OscillaPausaFino[0] = ora + getattr(RwdConf, "OSCILLA_PAUSA_S", 8.0)
        Rwd.Stop()
        verso = 1 if segno > 0 else -1
        rotta = (hd + verso * getattr(RwdConf, "CURVA_RICENTRA_GRADI", 12)) % 360
        print("Curva: spinta ripetuta senza rotazione, ricentro la linea")
        esito = Rwd.RuotaVerso(rotta, VelCross, tolleranza=3, timeout=1.5)
        Rwd.Stop()
        if (esito is True and not SwitchSpento("il recupero della curva")
                and Rwd.FrontaleFiltrato() >= 15):
            Rwd.Dritto(VelSl, getattr(RwdConf, "CURVA_AVANZA_S", 0.65), heading_ref=rotta, ruota=False)
            Rwd.Stop()
        FotogrammaNuovo()
        return True
    if (cambi < getattr(RwdConf, "OSCILLA_CAMBI", 10) or giro > getattr(RwdConf, "OSCILLA_GRADI", 40)
            or spinte_n < getattr(RwdConf, "OSCILLA_SPINTE", 3)):
        return False
    StoriaOscilla.clear()
    OscillaPausaFino[0] = ora + getattr(RwdConf, "OSCILLA_PAUSA_S", 8.0)
    spinte = [x for x in segni if x]
    verso = spinte[-1] if spinte else 1
    nomi = {1: "DESTRA", -1: "SINISTRA"}
    Rwd.Stop()
    print(f"Da {finestra:.0f} s sterzo a destra e a sinistra ({cambi} volte) senza girare: mi fermo e guardo")
    time.sleep(0.3)
    FotogrammaNuovo()
    Incr, _, _, _ = WebCam.VerificaVerde(Immagine)
    if Incr in ("Sx", "Dx"):
        print(f"Vedo un verde a {nomi[1 if Incr == 'Dx' else -1]}: lo prendo")
        return True
    print(f"Nessun verde: passo l'angolo girando a {nomi[verso]} finché la linea è davanti")
    _, _, h1 = Rwd.GetGyro()
    Rwd.Gira(getattr(RwdConf, "OSCILLA_GIRA_GRADI", 30) * verso, VelCross)
    CompletaSvolta(verso, h1)
    Rwd.Sterzo(VelSl, 0)
    time.sleep(getattr(RwdConf, "OSCILLA_AVANTI_S", 0.5))
    Rwd.Stop()
    return True


def AvviaPausaVerdi():
    # [FIX 80] Svolta al verde finita: finché l'incrocio della svolta è ancora nella camera (al massimo
    # VERDE_PAUSA_S secondi) lo stesso incrocio non si rivaluta (scatola nera 29/10: finendo la curva il robot
    # lo ha rivisto di traverso e ha fatto un dietrofront sbagliato). Vedi VerificaVerde in ViennaClsWebCam.
    global FineSvoltaVerde
    WebCam.PausaVerdi[0] = time.time() + getattr(RwdConf, "VERDE_PAUSA_S", 0.0)
    WebCam.PausaSenzaVerde[0] = 0
    FineSvoltaVerde = time.time()                   # [FIX 92]


def ConfermaDietrofront():
    # [FIX 79] DIETROFRONT SOLO SE SICURO. Un dietrofront sbagliato fa ripercorrere la pista al contrario (e
    # spesso costa la LoP). Prima di farlo il robot si ferma, prende un fotogramma NUOVO e lo ricontrolla:
    # YOLO deve dire di nuovo "Fr" e i colori non devono dire il contrario. Se no, niente dietrofront: il
    # seguilinea continua e il prossimo fotogramma decide (se è un verde solo, gira da quella parte).
    if not getattr(RwdConf, "DIETRO_CONFERMA", False):
        return True
    Rwd.Stop()
    time.sleep(0.25)
    img = FotogrammaNuovo()
    if img is None:
        return True
    roll_ora = Rwd.GetGyro()[0]
    cls, conf, _, _ = WebCam.VerificaVerde(MascheraAlta(img) if roll_ora > 15 else img)
    geo, perche = WebCam.UltimoControlloVerde[0]
    if cls == "Fr":
        print(f"Dietrofront confermato da fermo (YOLO {conf:.2f}; colori: {geo or 'non giudicano'}, {perche})")
        return True
    print(f"Dietrofront ANNULLATO: da fermo non è un doppio verde (ora: {cls}; colori: {geo or 'non giudicano'}, {perche})")
    return False


def MemorizzaSvolta(verso):
    # [FIX 71] All'incrocio con verde il robot gira solo di 42 gradi (svolte "vecchie") e il seguilinea finisce
    # la curva. Se subito dopo c'è l'ingresso dell'arena, la striscia argento arriva a metà curva: per sapere
    # in che direzione entrare ci si ricorda la direzione PRIMA della svolta + 90 gradi.
    global SvoltaAttesa
    _, _, hd = Rwd.GetGyro()
    SvoltaAttesa = (time.time(), (hd + 90 * verso) % 360, verso)    # [FIX 101] anche il verso della svolta


def CrosDx():           #Esegue incrocio a Destra
    #Funzione incrocio Destro
    #Rwd.Sterzo(Vel,65)
    
    MemorizzaSvolta(1)   # [FIX 71] per entrare dritti se subito dopo c'è l'arena
    if RwdConf.SVOLTE == "vecchie":
        # [FIX 52] svolta del codice originale della squadra: avanti a tempo, poi Gira(42); il seguilinea
        # finisce la curva
        Rwd.Sterzo(VelCross,0)
        time.sleep(0.45)
        time.sleep(0.1)
        Rwd.Gira(42,VelCross)
    else:
        h0 = AvanzaSullIncrocio(0.55)   # [FIX 41] svolta "nuova"
        Rwd.Gira(RwdConf.SVOLTA_BASE * (1), VelCross)
        CompletaSvolta(1, h0)
    #Rwd.Sterzo(VelCross,100)
    #time.sleep(0.9)
    #Rwd.Stop()
    Rwd.Sterzo(-VelCross,0)
    time.sleep(0.15)
    #Rwd.Stop()
    AvviaPausaVerdi()      # [FIX 80]

def CrosSx():           #Esegue incrocio a Sinistra
    #Funzione Incrocio Sinistro
    #Rwd.Sterzo(Vel,-65)
    
    MemorizzaSvolta(-1)   # [FIX 71] per entrare dritti se subito dopo c'è l'arena
    if RwdConf.SVOLTE == "vecchie":
        # [FIX 52] svolta del codice originale della squadra: avanti a tempo, poi Gira(-35); il seguilinea
        # finisce la curva
        Rwd.Sterzo(VelCross,0)
        time.sleep(0.45)
        time.sleep(0.1)
        Rwd.Gira(-35,VelCross)
    else:
        h0 = AvanzaSullIncrocio(0.55)   # [FIX 41] svolta "nuova"
        Rwd.Gira(RwdConf.SVOLTA_BASE * (-1), VelCross)
        CompletaSvolta(-1, h0)
    #Rwd.Sterzo(VelCross,0)
    #time.sleep(0.9)
    #Rwd.Stop()
    Rwd.Sterzo(-VelCross,0)
    time.sleep(0.15)
    #Rwd.Stop()
    AvviaPausaVerdi()      # [FIX 80]

def CrosDxIncl():           #Esegue incrocio a Destra
    #Funzione incrocio Destro
    #Rwd.Sterzo(Vel,65)
    
    MemorizzaSvolta(1)   # [FIX 71] per entrare dritti se subito dopo c'è l'arena
    if RwdConf.SVOLTE == "vecchie":
        # [FIX 52] svolta del codice originale della squadra: avanti a tempo, poi Gira(42); il seguilinea
        # finisce la curva
        Rwd.Sterzo(VelCross,0)
        time.sleep(0.40)
        time.sleep(0.1)
        Rwd.Gira(42,VelCross)
    else:
        h0 = AvanzaSullIncrocio(0.5)   # [FIX 41] svolta "nuova"
        Rwd.Gira(RwdConf.SVOLTA_BASE * (1), VelCross)
        CompletaSvolta(1, h0)
    #Rwd.Sterzo(VelCross,100)
    #time.sleep(0.9)
    #Rwd.Stop()
    #Rwd.Sterzo(-VelCross,0)
    #time.sleep(0.15)
    #Rwd.Stop()
    AvviaPausaVerdi()      # [FIX 80]
    


def CrosSxIncl():           #Esegue incrocio a Sinistra
    #Funzione Incrocio Sinistro
    #Rwd.Sterzo(Vel,-65)
    
    MemorizzaSvolta(-1)   # [FIX 71] per entrare dritti se subito dopo c'è l'arena
    if RwdConf.SVOLTE == "vecchie":
        # [FIX 52] svolta del codice originale della squadra: avanti a tempo, poi Gira(-37); il seguilinea
        # finisce la curva
        Rwd.Sterzo(VelCross,0)
        time.sleep(0.40)
        time.sleep(0.1)
        Rwd.Gira(-37,VelCross)
    else:
        h0 = AvanzaSullIncrocio(0.5)   # [FIX 41] svolta "nuova"
        Rwd.Gira(RwdConf.SVOLTA_BASE * (-1), VelCross)
        CompletaSvolta(-1, h0)
    #Rwd.Sterzo(VelCross,0)
    #time.sleep(0.9)
    #Rwd.Stop()
    #Rwd.Sterzo(-VelCross,0)
    #time.sleep(0.15)
    #Rwd.Stop()
    AvviaPausaVerdi()      # [FIX 80]

def CrosFF():           #Esegue Dietrofront
    #Funzione Dietro Front
    #Rwd.Stop()    
    time.sleep(0.1)
    Rwd.Sterzo(VelCross,0) 
    time.sleep(0.6)
    Rwd.Gira(170,VelCross)
    # [FIX 80] dopo il dietrofront NIENTE pausa dei verdi: il robot può arrivare subito all'incrocio di prima
    #time.sleep(0.5)
    #Rwd.Sterzo(-VelCross,0)
    #time.sleep(0.2) 
    #Rwd.Stop() 

def CrosFFIncl(Verso=1):           #Esegue Dietrofront
    #Funzione Dietro Front
    #Rwd.Stop()    
    #time.sleep(0.1)
    Rwd.Sterzo(VelCross,0) 
    time.sleep(0.6)
    # [FIX 44] prima Gira(±100) + 0,5 s di rotazione "nascosta" (Gira non fermava i motori): circa 140 gradi.
    # Ora Gira si ferma da sola: dietrofront vero come in CrosFF.
    if Verso==1:
        Rwd.Gira(170,VelCross)
    else:
        Rwd.Gira(-170,VelCross)
    # [FIX 80] dopo il dietrofront NIENTE pausa dei verdi (vedi CrosFF)
    #Rwd.Sterzo(-VelCross,0)
    #time.sleep(0.2) 
    #Rwd.Stop() 


def BoosterDx():
    print('BOOOOOSter DX')
    Rwd.Sterzo(VelCross,100)
    #Rwd.Sterzo(-VelCross,0)
    #time.sleep(0.1)
    #Rwd.Gira(35,VelCross)
    #Rwd.Sterzo(Vel,100)
    #time.sleep(0.3)

def BoosterSx():
    print('BOOOOOSter SX')
    Rwd.Sterzo(VelCross,-100)
    #Rwd.Sterzo(-VelCross,0)
    #time.sleep(0.1)
    #Rwd.Gira(-35,VelCross)
    #Rwd.Sterzo(Vel,-100)
    #time.sleep(0.3)


def LineaDavanti(Verso, PixMask=120):
    # [FIX 28] La camera vede la linea? Usata DURANTE gli spostamenti attorno all'ostacolo.
    # Prima la linea veniva cercata solo a fine rotazione: se era più lontana di quanto
    # inquadra la camera, il robot ci passava sopra senza accorgersene.
    Crop = Immagine.copy()
    if Verso == 1:
        Crop[:, 0:PixMask] = 255
    else:
        Crop[:, WebCam.RisX-PixMask:] = 255
    Incr_Ril, _, _, _ = WebCam.VerificaVerde(Crop)
    return Incr_Ril == "Ln"


UltimaRotazioneOk = True    # [FIX 90] l'ultima RuotaOstacolo è arrivata (più o meno) alla direzione voluta?
UltimoStaccoParete = -99.0  # [FIX 90] quando il robot si è staccato l'ultima volta da una parete
LatoBordo = [None, -99.0]   # [FIX 148] da che lato (Verso) l'ultimo ostacolo aveva il bordo della pista, e quando
StacchiDiFila = 0           # [FIX 90] stacchi dalla parete uno dopo l'altro (ognuno gira di più)


def RuotaOstacolo(rotta, gradi):
    # [FIX 73] Giro intorno all'ostacolo: dalla direzione VOLUTA del lato precedente (non da quella letta adesso)
    # alla nuova, ad anello chiuso col giroscopio. Restituisce la nuova direzione da tenere.
    # [FIX 90] e si ricorda se ci è arrivato: se resta a più di OST_ROTAZIONE_TOLL gradi la rotazione era bloccata
    # (scatola nera 03/11 V30, secondo 81: girando verso la parete a destra fa 25 gradi in 4 s invece di 90)
    global UltimaRotazioneOk
    nuova = (rotta + gradi) % 360
    Rwd.Stop()
    esito = Rwd.RuotaVerso(nuova, VelCross, tolleranza=3, timeout=4.0)
    Rwd.Stop()
    _, _, hd = Rwd.GetGyro()
    UltimaRotazioneOk = esito is True or abs(angle_difference(nuova, hd)) <= RwdConf.OST_ROTAZIONE_TOLL
    return nuova


def BordoPista():
    # [FIX 148] La camera linea guarda oltre il BORDO DELLA PISTA? Sulla pista il pavimento è bianco (più della metà
    # dell'immagine anche con la linea nera); oltre il bordo la camera vede il pavimento della stanza, lontano e scuro:
    # quasi niente bianco. Restituisce la frazione di bianco se è sotto OST_BORDO_BIANCO_MIN, altrimenti None.
    if not getattr(RwdConf, "OST_BORDO", True):
        return None
    try:
        hsv = cv2.cvtColor(_Bgr(Immagine), cv2.COLOR_BGR2HSV)
        bianco = float(((hsv[..., 1] < 70) & (hsv[..., 2] > getattr(RwdConf, "OST_BORDO_V", 110))).mean())
    except Exception:
        return None
    return bianco if bianco < getattr(RwdConf, "OST_BORDO_BIANCO_MIN", 0.25) else None


def Spinge():
    # [FIX 90] il robot ha qualcosa a pochi cm davanti (laser frontale filtrato, FIX 87): se avanza, spinge
    d = Rwd.FrontaleFiltrato()
    return 0 < d <= RwdConf.OST_SPINTA_CM


def AvantiOst(durata, rotta, bordo=None):
    # [FIX 90] Come Rwd.Dritto(VelSl, durata) ma a passi di 0,1 s: se davanti c'è qualcosa a pochi cm si ferma,
    # arretra un poco e risponde False. Scatola nera 03/11 (V30), secondi 90-95: aggirando l'"ostacolo" il robot
    # ha spinto contro la parete per 5 s con il laser frontale a 4 cm e il muso che saliva (beccheggio 7).
    # [FIX 148] bordo (dizionario, solo sul primo lato dell'ostacolo): a ogni passo guarda se la camera vede il bordo della
    # pista (2 volte di fila); se sì si ferma, scrive in bordo["visto"] la frazione di bianco e in bordo["t"] quanto è
    # avanzato, e risponde False. Senza bordo (None) tutto come prima.
    t0 = time.time()
    while time.time() - t0 < durata - 1e-3:
        if not Rwd.GetSwitch()['sw_sof']:          # switch spento: Dritto esce subito, qui girerebbe a vuoto
            Rwd.Stop()
            return False
        if bordo is not None:
            b = BordoPista()
            bordo["di_fila"] = bordo["di_fila"] + 1 if b is not None else 0
            if bordo["di_fila"] >= 2:
                Rwd.Stop()
                bordo["visto"], bordo["t"] = b, time.time() - t0
                return False
        if Spinge():
            Rwd.Stop()
            print(f"Ostacolo: spingo contro qualcosa davanti ({Rwd.FrontaleFiltrato()} cm): mi fermo e arretro")
            Rwd.Sterzo(-VelCross, 0)
            time.sleep(RwdConf.OST_SPINTA_ARRETRA_S)
            Rwd.Stop()
            return False
        t_passo = time.time()
        Rwd.Dritto(VelSl, min(0.1, durata - (time.time() - t0)), heading_ref=rotta)
        # Dritto si raddrizza ruotando sul posto (FIX 64): se un passo da 0,1 s è durato più di 0,6 s e il robot è
        # ancora storto, la rotazione è bloccata (un fianco contro la parete). Prima ci riprovava per 40 s.
        _, _, hd = Rwd.GetGyro()
        if time.time() - t_passo > 0.6 and abs(angle_difference(rotta, hd)) > 20:
            Rwd.Stop()
            print(f"Ostacolo: non riesco a raddrizzarmi (storto di {abs(angle_difference(rotta, hd)):.0f} gradi, tocco qualcosa): arretro")
            Rwd.Sterzo(-VelCross, 0)
            time.sleep(RwdConf.OST_SPINTA_ARRETRA_S)
            Rwd.Stop()
            return False
    return True


def TornaIndietroOst(rotta0, avanti_s=0.0):
    # [FIX 90] da questo lato non si passa: arretro, torno nella direzione di partenza e lo dico a chi mi ha chiamato
    # [FIX 148] avanti_s: quanto il robot era già avanzato sul primo lato (a VelSl): torna indietro di altrettanto, così
    # riparte da davanti all'ostacolo (prima arretrava sempre di OST_SPINTA_ARRETRA_S)
    Rwd.Stop()
    if avanti_s > 0:
        Rwd.Sterzo(-VelSl, 0)
        t_fine = time.time() + avanti_s
        while time.time() < t_fine and Rwd.GetSwitch()['sw_sof']:
            time.sleep(0.05)
        Rwd.Stop()
    Rwd.Sterzo(-VelCross, 0)
    time.sleep(RwdConf.OST_SPINTA_ARRETRA_S)
    Rwd.Stop()
    Rwd.RuotaVerso(rotta0, VelCross, tolleranza=3, timeout=4.0)
    Rwd.Stop()
    return "bloccato"


def StaccaDallaParete(sx, dx):
    # [FIX 90] arretra e si gira dalla parte opposta alla parete. Se si ritrova contro la parete entro
    # OST_STACCO_RIPROVA_S secondi, la volta dopo gira di più (20, 40, 60 gradi): prima, sulla linea che finisce
    # contro la parete, il robot ci tornava contro e spingeva per un minuto (simulatore V30, pista della scuola).
    global UltimoStaccoParete, StacchiDiFila
    if time.time() - UltimoStaccoParete > 2 * RwdConf.OST_STACCO_RIPROVA_S:
        StacchiDiFila = 0
    StacchiDiFila += 1
    gradi = min(60, RwdConf.OST_STACCO_GRADI * StacchiDiFila)
    UltimoStaccoParete = time.time()
    lato = "DESTRA" if dx <= sx else "SINISTRA"
    print(f"Mi stacco dalla parete a {lato}: arretro e giro di {gradi} gradi verso {'sinistra' if lato == 'DESTRA' else 'destra'}")
    Rwd.Stop()
    Rwd.Sterzo(-VelCross, 0)
    time.sleep(RwdConf.OST_SPINTA_ARRETRA_S)
    Rwd.Stop()
    Rwd.Gira(-gradi if lato == "DESTRA" else gradi, VelCross)
    Rwd.Stop()


def ScegliLatoOstacolo():
    # [FIX 90] OSTACOLO PIÙ FURBO. Prima il robot girava SEMPRE intorno all'ostacolo passando a destra, anche con
    # una parete proprio lì (la pista della scuola ha le pareti ai bordi). Scatola nera 03/11 (V30), secondi 81-129:
    # sul semicerchio vicino al bordo il robot tocca la parete a destra, la prende per un ostacolo, prova a girare
    # a destra (bloccato), spinge per 5 s, e ci mette 48 s a ripartire.
    # Ora guarda i laser laterali:
    #  - se una parete è a meno di OST_PARETE_CM di lato, il "qualcosa davanti" è quasi sempre la parete stessa:
    #    il robot arretra, si gira di OST_STACCO_GRADI dalla parte libera e torna a seguire la linea (None);
    #    se entro OST_STACCO_RIPROVA_S secondi è di nuovo lì, è un ostacolo vero e lo aggira;
    #  - lo aggira passando dal lato più libero (a destra come prima, a sinistra se a destra c'è poco spazio).
    # Restituisce il Verso per OstAutDet (-1 = passa a destra, 1 = passa a sinistra) oppure None.
    global UltimoStaccoParete
    sx, _, dx = LaserVeri()
    vicino = min(sx, dx)
    if 0 < vicino < RwdConf.OST_PARETE_CM and time.time() - UltimoStaccoParete > RwdConf.OST_STACCO_RIPROVA_S:
        lato = "DESTRA" if dx <= sx else "SINISTRA"
        print(f"Parete a {lato} a {vicino} cm e qualcosa davanti: è la parete, non un ostacolo")
        StaccaDallaParete(sx, dx)
        return None
    # [FIX 148] il bordo della pista visto l'ultima volta (entro OST_BORDO_RICORDA_S, per esempio dopo una LoP vicino
    # all'ostacolo): si parte subito dall'altro lato
    if LatoBordo[0] is not None and time.time() - LatoBordo[1] < getattr(RwdConf, "OST_BORDO_RICORDA_S", 120):
        verso = -LatoBordo[0]
        print(f"Ostacolo: l'ultima volta a {'sinistra' if LatoBordo[0] == 1 else 'destra'} c'era il bordo della pista: "
              f"lo aggiro a {'SINISTRA' if verso == 1 else 'DESTRA'}")
        return verso
    # [FIX 148] lato preferito scelto dalla squadra (per la pista di oggi): "destra", "sinistra" o "auto" (i laser)
    pref = str(getattr(RwdConf, "OST_LATO_PREFERITO", "auto")).lower()
    if pref in ("destra", "sinistra"):
        verso = 1 if pref == "sinistra" else -1
        print(f"Ostacolo: lato preferito dalla squadra: lo aggiro a {pref.upper()} (se non passo, provo dall'altro)")
        return verso
    if dx < RwdConf.OST_LATO_LIBERO_CM and sx > dx:
        print(f"Ostacolo: a destra poco spazio ({dx} cm, a sinistra {sx} cm): lo aggiro a SINISTRA")
        return 1
    return -1


def SeguiContornoOstacolo(Verso, rotta0, rotta):
    # [FIX 157] GIRO STRETTO INTORNO ALL'OSTACOLO COL LASER LATERALE. Scatola nera 04/12 10:16 (V64): tre aggiramenti da
    # 16,6, 23 e 22,5 s; il prof: "quando aggira l'ostacolo fa un giro troppo largo, sfruttiamo meglio i sensori laser".
    # Il programma di prima faceva un rettangolo: lato, poi altri 0,9 s, rotazione di 90 gradi, lato, altri 0,3 + 0,6 s,
    # rotazione di 80 gradi...; i laser dicevano solo "c'è / non c'è più", e 2 volte su 3 una rotazione si bloccava
    # contro l'ostacolo ("non riesco a raddrizzarmi, storto di 65 gradi").
    # Ora, girato di 90 gradi (l'ostacolo è dal lato del laser laterale: a destra se aggira a sinistra), il robot avanza
    # tenendo l'ostacolo a OST_CONTORNO_CM col laser di quel lato, correggendo lo sterzo di continuo come seguendo un muro;
    # quando il laser lo perde (è passato uno spigolo) curva verso l'ostacolo finché lo rivede. Così ci gira intorno
    # stretto. Si ferma quando la camera vede la linea dopo aver girato di almeno OST_CONTORNO_LINEA_GRADI intorno
    # all'ostacolo (prima di allora la linea vista è quella da cui è partito).
    # Restituisce "linea", "tempo" (OST_CONTORNO_MAX_S finiti), "bloccato" (da questo lato non passa: si prova
    # dall'altro, FIX 90) o "interrotto" (switch spento).
    dist = getattr(RwdConf, "OST_CONTORNO_CM", 9)
    kp = getattr(RwdConf, "OST_CONTORNO_KP", 6.0)
    s_max = getattr(RwdConf, "OST_CONTORNO_STERZO_MAX", 45)
    perso = dist + getattr(RwdConf, "OST_CONTORNO_PERSO_CM", 15)
    vel = VelSl
    t0 = time.time()
    _, _, h_prec = Rwd.GetGyro()
    girato = 0.0                                      # gradi girati intorno all'ostacolo (verso di lui), da adesso
    bordo_di_fila = 0
    t_perso = None                                    # da quando il laser laterale non vede più l'ostacolo
    storia = []                                       # (istante, rotta, laser): per accorgersi di essere incastrato
    print(f"Ostacolo: lo seguo col laser {'destro' if Verso == 1 else 'sinistro'} a {dist} cm")
    while time.time() - t0 < getattr(RwdConf, "OST_CONTORNO_MAX_S", 20):
        if not Rwd.GetSwitch()['sw_sof']:
            Rwd.Stop()
            return "interrotto"
        sx, fr, dx = LaserVeri()
        lat = dx if Verso == 1 else sx
        _, _, hd = Rwd.GetGyro()
        girato += angle_difference(hd, h_prec) * Verso   # verso l'ostacolo = positivo (a destra se aggiro a sinistra)
        h_prec = hd
        fatto = time.time() - t0
        # il bordo della pista (FIX 148) si controlla per tutto il giro: girando intorno all'ostacolo dalla parte del
        # bordo il robot ci passa accanto (simulatore, bordo a 16 cm: caduto controllando solo all'inizio)
        b = BordoPista()
        bordo_di_fila = bordo_di_fila + 1 if b is not None else 0
        if bordo_di_fila >= 2:
            LatoBordo[0], LatoBordo[1] = Verso, time.time()
            print(f"Ostacolo: BORDO DELLA PISTA a {'sinistra' if Verso == 1 else 'destra'} (pavimento bianco solo "
                  f"{b * 100:.0f}%): torno indietro e lo aggiro dall'altro lato")
            Rwd.Stop()
            Rwd.Sterzo(-VelCross, 0)                      # prima via dal bordo, poi indietro fino alla partenza
            time.sleep(RwdConf.OST_SPINTA_ARRETRA_S)
            Rwd.Stop()
            return TornaIndietroOst(rotta0, 0.0)
        # incastrato: rotta e laser fermi da OST_CONTORNO_FERMO_S (uno spigolo del robot contro uno spigolo
        # dell'ostacolo, che il laser davanti, stretto, non vede: simulatore rcj2026, 12 s fermo)
        storia.append((time.time(), hd, sx, fr, dx))
        while storia and time.time() - storia[0][0] > getattr(RwdConf, "OST_CONTORNO_FERMO_S", 2.0) + 0.5:
            storia.pop(0)
        vecchi = [x for x in storia if time.time() - x[0] >= getattr(RwdConf, "OST_CONTORNO_FERMO_S", 2.0)]
        if vecchi and abs(angle_difference(hd, vecchi[-1][1])) < 3 and \
                all(abs(min(a, 150) - min(b, 150)) < 2 for a, b in zip(vecchi[-1][2:], (sx, fr, dx))):
            print("Ostacolo: sono fermo (tocco uno spigolo): arretro e mi stacco")
            Rwd.Stop()
            Rwd.Sterzo(-VelCross, 0)
            time.sleep(RwdConf.OST_SPINTA_ARRETRA_S)
            Rwd.Stop()
            Rwd.Gira(-30 * Verso, VelCross)
            Rwd.Stop()
            _, _, h_prec = Rwd.GetGyro()
            girato -= 30
            storia.clear()
            t_perso = None
            continue
        if Spinge():
            Rwd.Stop()
            if girato < 30:
                print(f"Ostacolo: spingo contro qualcosa davanti ({Rwd.FrontaleFiltrato()} cm) sul primo lato")
                return TornaIndietroOst(rotta0, fatto)
            # davanti c'è l'ostacolo (uno spigolo): arretro un poco e mi stacco girando dall'altra parte
            print(f"Ostacolo: davanti a {Rwd.FrontaleFiltrato()} cm mentre lo seguo: mi stacco")
            Rwd.Sterzo(-VelCross, 0)
            time.sleep(RwdConf.OST_SPINTA_ARRETRA_S)
            Rwd.Stop()
            Rwd.Gira(-25 * Verso, VelCross)
            _, _, h_prec = Rwd.GetGyro()
            girato -= 25
            continue
        if girato >= getattr(RwdConf, "OST_CONTORNO_LINEA_GRADI", 80) and fr >= perso and LineaDavanti(Verso):
            Rwd.Stop()
            print(f"Ostacolo: linea ritrovata dopo {fatto:.1f} s, girato di {girato:.0f} gradi intorno")
            return "linea"
        if lat < perso:
            t_perso = None
            err = lat - dist                              # > 0: troppo lontano (giro verso l'ostacolo); < 0: troppo vicino
            if abs(err) > getattr(RwdConf, "OST_CONTORNO_TOLL_CM", 3):
                # correzione con una piccola rotazione sul posto (col giroscopio): sul robot vero sotto circa 40 di
                # sterzo le ruote non girano, e nel simulatore una curva dolce sposta poco: la rotazione è precisa
                Rwd.Stop()
                Rwd.Gira(Verso * max(-s_max, min(s_max, kp * err)), VelCross)
                Rwd.Stop()
                _, _, hd = Rwd.GetGyro()
                girato += angle_difference(hd, h_prec) * Verso
                h_prec = hd
            sterzo = 0
            Rwd.Dritto(vel, getattr(RwdConf, "OST_CONTORNO_PASSO_S", 0.25), ruota=False)
            continue
        else:
            # perso: il laser ha passato uno spigolo. Ancora un poco dritto (il muso deve superare lo spigolo), poi una
            # curva stretta verso l'ostacolo (la ruota interna quasi ferma) finché il laser lo rivede
            if t_perso is None:
                t_perso = time.time()
            if time.time() - t_perso < getattr(RwdConf, "OST_CONTORNO_DRITTO_S", 0.3):
                sterzo = 0
            else:
                # ruoto sul posto verso l'ostacolo a piccoli passi finché il laser laterale lo rivede (lo spigolo):
                # una curva in movimento dipende dalle ruote e dal pavimento, la rotazione col giroscopio no
                Rwd.Stop()
                ruotato = 0
                while ruotato < getattr(RwdConf, "OST_CONTORNO_RUOTA_MAX", 100) and Rwd.GetSwitch()['sw_sof']:
                    passo = getattr(RwdConf, "OST_CONTORNO_PASSO_GRADI", 15)
                    _, _, h_a = Rwd.GetGyro()
                    Rwd.RuotaVerso((h_a + Verso * passo) % 360, VelCross, tolleranza=3, timeout=1.5)
                    Rwd.Stop()
                    _, _, h_b = Rwd.GetGyro()
                    if abs(angle_difference(h_b, h_a)) < passo / 3:
                        # la rotazione non va: uno spigolo tocca l'ostacolo (simulatore rcj2026: 12 s fermo qui)
                        print("Ostacolo: non riesco a girarmi verso l'ostacolo (tocco uno spigolo): arretro e mi stacco")
                        Rwd.Sterzo(-VelCross, 0)
                        time.sleep(RwdConf.OST_SPINTA_ARRETRA_S)
                        Rwd.Stop()
                        Rwd.RuotaVerso((h_b - Verso * 20) % 360, VelCross, tolleranza=3, timeout=1.5)
                        Rwd.Stop()
                        break
                    ruotato += passo
                    time.sleep(0.05)
                    sx, fr, dx = LaserVeri()
                    if (dx if Verso == 1 else sx) < perso:
                        break
                    if fr < perso:
                        # l'ostacolo è DAVANTI: non avevo passato uno spigolo, mi ero solo allontanato (simulatore,
                        # rcj2026: arrivando di sbieco il laser laterale lo perde prima di essergli accanto). Torno a
                        # metà rotazione e avanzo: il laser laterale lo ritrova
                        Rwd.Gira(-Verso * min(ruotato, 45), VelCross)
                        Rwd.Stop()
                        break
                _, _, hd = Rwd.GetGyro()
                girato += angle_difference(hd, h_prec) * Verso
                h_prec = hd
                t_perso = time.time()                    # se non lo rivedo: un altro poco dritto e riprovo
                if girato >= getattr(RwdConf, "OST_CONTORNO_LINEA_GRADI", 80) and LaserVeri()[1] >= perso \
                        and LineaDavanti(Verso):
                    print(f"Ostacolo: linea ritrovata dopo {time.time() - t0:.1f} s, girato di {girato:.0f} gradi intorno")
                    return "linea"
                continue
        Rwd.Sterzo(vel, Verso * sterzo)
        time.sleep(0.05)
    Rwd.Stop()
    print(f"Ostacolo: dopo {getattr(RwdConf, 'OST_CONTORNO_MAX_S', 20)} s intorno all'ostacolo non vedo la linea")
    return "tempo"


def AggiraOstacolo():
    # [FIX 90] sceglie il lato; se da quel lato non passa (non riesce a girarsi o spinge contro qualcosa) prova
    # dall'altro; se non passa da nessuno dei due torna a seguire la linea invece di spingere
    global UltimoStaccoParete
    verso = ScegliLatoOstacolo()
    if verso is None:
        return
    if OstAutDet(verso) != "bloccato":
        return
    print(f"Ostacolo: passando a {'sinistra' if verso == 1 else 'destra'} non passo, provo dall'altro lato")
    if OstAutDet(-verso) != "bloccato":
        return
    print("Ostacolo: non riesco ad aggirarlo da nessun lato, torno a seguire la linea")
    UltimoStaccoParete = time.time()


def OstAutDet(Verso=1): # Verso assume valori -1 e 1 e definisce il lato di agiramento dell'ostacolo
    global Immagine
    global VelCross
    global VelSl
    PixMask=120
    PASSI_MAX = 40      # [FIX 27] 40 passi da 0,1-0,2 s: un ciclo non può durare più di 4-8 s
                        # (prima, se il laser non vedeva mai l'ostacolo, il robot spingeva per sempre)
    DisTarg=10         # distanza desiderata dall'oggetto (cm)
    TrovLinea=False
    Rwd.Stop()
    Rwd.Sterzo(VelCross,0)
    time.sleep(0.1)
    Rwd.Stop()
    ##########################INIZIO OSTACOLO PRIMO GIRO
    # [FIX 73] LATI DELL'OSTACOLO A SQUADRA CON LE PIASTRELLE. Prima ogni giro era "Gira di 87/85/80 gradi da
    # dove sono": se il robot arrivava all'ostacolo un po' storto (uscendo da una curva) tutto il giro era
    # storto e il lato lungo finiva addosso all'ostacolo (simulatore V27: laser laterale a 3 cm, poi il robot
    # incastrato girandosi per rientrare). Ora la direzione di partenza si aggancia al lato delle piastrelle
    # più vicino (RiferimentoGriglia, entro 25 gradi) e ogni giro va a una direzione ASSOLUTA, con la
    # rotazione ad anello chiuso (FIX 72).
    _, _, rotta = Rwd.GetGyro()
    if RiferimentoGriglia is not None:
        dg = angle_difference(rotta, RiferimentoGriglia)
        griglia = (RiferimentoGriglia + 90 * round(dg / 90.0)) % 360
        if abs(angle_difference(rotta, griglia)) <= 25:
            rotta = griglia
    rotta0 = rotta                                  # [FIX 90] direzione di partenza (per tornare indietro)
    rotta = RuotaOstacolo(rotta, -90 * Verso)
    if not UltimaRotazioneOk:                       # [FIX 90] da questo lato non riesco nemmeno a girarmi
        print("Ostacolo: non riesco a girarmi da questo lato (tocco qualcosa)")
        return TornaIndietroOst(rotta0)
    if getattr(RwdConf, "OST_SEGUI_CONTORNO", False):
        # [FIX 157] intorno all'ostacolo seguendone il contorno col laser laterale (prima: un rettangolo a tempo)
        esito = SeguiContornoOstacolo(Verso, rotta0, rotta)
        if esito == "bloccato":
            return "bloccato"
        if esito == "interrotto":
            Rwd.Stop()
            print("Ostacolo interrotto: switch spento")
            return
        _, _, rotta = Rwd.GetGyro()
        if esito == "linea":
            print("Trovata Linea e mi posiziono")
            AvantiOst(getattr(RwdConf, "OST_CONTORNO_AVANTI_S", 0.3), rotta)
            Rwd.Gira(-40 * Verso, VelCross)
        else:
            print("Ostacolo: girato intorno senza ritrovare la linea, la cerca il seguilinea")
        print("FINE OSTACOLO")
        return
    sensori = Rwd.GetSensori()
    _,SwSf=sensori['switch']
    if Verso==1:
        _,_,DisTarg=LaserVeri()   # [FIX 54] 0 = lontano, non vicino
    else: 
       DisTarg,_,_=LaserVeri()   # [FIX 54]
    if DisTarg < 10:
        DisTarg=10
    if DisTarg > 25:                # [FIX 54] il laser non vedeva bene l'ostacolo: valore normale
        DisTarg=15
    Dis=DisTarg
    print("Distanza Targhet", Dis)
    Passi=0
    PassiCiclo = 0   # [FIX 27] ogni ciclo dura al massimo PASSI_MAX passi
    t_lato = 0.0                                    # [FIX 148] secondi di avanzamento sul primo lato
    bordo_di_fila = 0
    while Dis < DisTarg+10 and not TrovLinea and SwSf and PassiCiclo < PASSI_MAX:
        sensori = Rwd.GetSensori()
        _,SwSf=sensori['switch']        
        Passi+=1
        if Spinge():                                # [FIX 90] il primo lato è chiuso davanti: provo dall'altro
            print(f"Ostacolo: spingo contro qualcosa davanti ({Rwd.FrontaleFiltrato()} cm) sul primo lato")
            return TornaIndietroOst(rotta0, t_lato)
        # [FIX 148] BORDO DELLA PISTA sul primo lato (il prof, 26/11: "da un lato il robot può cadere dalla pista"):
        # la camera linea non vede più il pavimento bianco per 2 controlli di fila -> torno indietro e provo dall'altro
        b = BordoPista()
        bordo_di_fila = bordo_di_fila + 1 if b is not None else 0
        if bordo_di_fila >= 2:
            LatoBordo[0], LatoBordo[1] = Verso, time.time()
            print(f"Ostacolo: BORDO DELLA PISTA a {'sinistra' if Verso == 1 else 'destra'} (pavimento bianco solo "
                  f"{b * 100:.0f}%): torno indietro e lo aggiro dall'altro lato")
            return TornaIndietroOst(rotta0, t_lato)
        Rwd.Dritto(VelSl,0.2,heading_ref=rotta)
        t_lato += 0.2
        PassiCiclo += 1
        # --- 1. Lettura laser lato ostacolo 
        sensori = Rwd.GetSensori()
        if Verso==1:
            _,_,Dis=LaserVeri()   # [FIX 54] 
        else: 
            Dis,_,_=LaserVeri()   # [FIX 54]

    # Passato primo lato vado poco avanti e giro 90 gradi 
    # [FIX 27] 0,9 s invece di 0,5 s: quando il laser laterale supera il bordo dell'ostacolo
    # metà robot è ancora accanto al blocco. Con 0,5 s lo spigolo anteriore lo toccava
    # (margine di 0-5 cm, provato nel simulatore). Regolate questo tempo sul robot vero.
    # [FIX 148] anche questo pezzo va verso il bordo: AvantiOst controlla la camera a ogni passo
    bordo = {"di_fila": bordo_di_fila, "t": 0.0} if getattr(RwdConf, "OST_BORDO", True) else None
    AvantiOst(0.9, rotta, bordo)                    # [FIX 90] si ferma se spinge
    if bordo is not None and bordo.get("visto") is not None:
        LatoBordo[0], LatoBordo[1] = Verso, time.time()
        print(f"Ostacolo: BORDO DELLA PISTA a {'sinistra' if Verso == 1 else 'destra'} (pavimento bianco solo "
              f"{bordo['visto'] * 100:.0f}%): torno indietro e lo aggiro dall'altro lato")
        return TornaIndietroOst(rotta0, t_lato + bordo["t"])
    Rwd.Stop()
    ##########################INIZIO OSTACOLO SECONDO GIRO
    rotta = RuotaOstacolo(rotta, 90 * Verso)          # [FIX 73]
    print("INIZIO LATO LUNGO")
    if Verso==1:
        Crop = Immagine.copy()
        Crop[:, 0:PixMask] = 255
    else: 
        Crop = Immagine.copy()
        Crop[:, WebCam.RisX-PixMask:] = 255 
    Incr_Ril, confid, Centro_x, Img= WebCam.VerificaVerde(Crop)
    #TrovLinea=Incr_Ril=="Ln"        
    cv2.imshow('Linea', Crop)
    key = cv2.waitKey(1) & 0xFF
    time.sleep(0.2)
    # Vado avanti fino ad incontrare con il laser l'ostacolo
    if not TrovLinea and SwSf:
        PassiCiclo = 0   # [FIX 27] ogni ciclo dura al massimo PASSI_MAX passi
        Dis = 999   # [FIX 54] prima Dis=25 (o il valore del ciclo prima): se DisTarg era 15 la condizione
                    # 25 > 25 era falsa, il ciclo non partiva e il robot girava contro l'ostacolo
        while Dis > DisTarg+10 and not TrovLinea and SwSf and PassiCiclo < PASSI_MAX:
            sensori = Rwd.GetSensori()
            _,SwSf=sensori['switch'] 
            if not AvantiOst(0.1, rotta): break   # [FIX 90] spinge: fine di questo lato
            PassiCiclo += 1
            # --- 1. Lettura laser lato ostacolo 
            sensori = Rwd.GetSensori()
            if Verso==1:
                _,_,Dis=LaserVeri()   # [FIX 54] 
            else: 
                Dis,_,_=LaserVeri()   # [FIX 54]
            
        # Vai fino a superare l'ostacolo con il laser    
        AvantiOst(0.3, rotta)   # [FIX 90]
        Rwd.Stop()
        print("Inizio Ostacolo Dritto")
        time.sleep(0.2)
        PassiCiclo = 0   # [FIX 27] ogni ciclo dura al massimo PASSI_MAX passi
        while Dis < DisTarg+10 and not TrovLinea and SwSf and PassiCiclo < PASSI_MAX:
            sensori = Rwd.GetSensori()
            _,SwSf=sensori['switch'] 
            if not AvantiOst(0.1, rotta): break   # [FIX 90] spinge: fine di questo lato
            PassiCiclo += 1
            # --- 1. Lettura laser lato ostacolo 
            sensori = Rwd.GetSensori()
            if Verso==1:
                _,_,Dis=LaserVeri()   # [FIX 54]
            else: 
                Dis,_,_=LaserVeri()   # [FIX 54]
            # [FIX 54] con LaserVeri qui arriva 0 solo se Arduino non risponde
            if Dis ==0:
                Dis=13

            print("Distanza", Dis) 
            
        # Passato primo lato vado poco avanti e giro 90 gradi 
        AvantiOst(0.6, rotta)   # [FIX 90]
        Rwd.Stop()
        print("Passo Vuoto Giro e Inizio Ostacolo Rientro")
        time.sleep(0.2)
        ##########################INIZIO OSTACOLO TERZO GIRO
        rotta = RuotaOstacolo(rotta, 80 * Verso)      # [FIX 73]
        if Verso==1:
            Crop = Immagine.copy()
            Crop[:, 0:PixMask] = 255
        else: 
            Crop = Immagine.copy()
            Crop[:, WebCam.RisX-PixMask:] = 255 
        Incr_Ril, confid, Centro_x, Img= WebCam.VerificaVerde(Crop)
        TrovLinea=Incr_Ril=="Ln"        
        cv2.imshow('Linea', Crop)
        key = cv2.waitKey(1) & 0xFF
        time.sleep(0.2)
        if not TrovLinea:
            PassiCiclo = 0   # [FIX 27] ogni ciclo dura al massimo PASSI_MAX passi
            Dis = 999   # [FIX 54] prima Dis=25 (o il valore del ciclo prima): se DisTarg era 15 la condizione
                        # 25 > 25 era falsa, il ciclo non partiva e il robot girava contro l'ostacolo
            while Dis > DisTarg+10 and not TrovLinea and SwSf and PassiCiclo < PASSI_MAX:
                sensori = Rwd.GetSensori()
                _,SwSf=sensori['switch'] 
                if not AvantiOst(0.1, rotta): break   # [FIX 90] spinge: fine di questo lato
                PassiCiclo += 1
                TrovLinea = LineaDavanti(Verso)   # [FIX 28] controllo continuo della linea
                # --- 1. Lettura laser lato ostacolo 
                sensori = Rwd.GetSensori()
                if Verso==1:
                    _,_,Dis=LaserVeri()   # [FIX 54] 
                else: 
                    Dis,_,_=LaserVeri()   # [FIX 54]
                
                # [FIX 54] con LaserVeri qui arriva 0 solo se Arduino non risponde
                
                if Dis ==0:
                    Dis=13
                print("Distanza", Dis)
            # Vai fino a superare l'ostacolo con il laser    
            AvantiOst(0.3, rotta)   # [FIX 90]
            Rwd.Stop()
            print("Inizio Ostacolo Dritto")
            time.sleep(0.2)
            PassiCiclo = 0   # [FIX 27] ogni ciclo dura al massimo PASSI_MAX passi
            while Dis < DisTarg+10 and not TrovLinea and SwSf and PassiCiclo < PASSI_MAX:
                sensori = Rwd.GetSensori()
                _,SwSf=sensori['switch'] 
                if not AvantiOst(0.1, rotta): break   # [FIX 90] spinge: fine di questo lato
                PassiCiclo += 1
                TrovLinea = LineaDavanti(Verso)   # [FIX 28] controllo continuo della linea
                # --- 1. Lettura laser lato ostacolo 
                sensori = Rwd.GetSensori()
                if Verso==1:
                    _,_,Dis=LaserVeri()   # [FIX 54]
                else: 
                    Dis,_,_=LaserVeri()   # [FIX 54]
                # [FIX 54] con LaserVeri qui arriva 0 solo se Arduino non risponde
                if Dis ==0:
                    Dis=13
                print("Distanza", Dis) 
            # Passato primo lato vado poco avanti e giro 90 gradi 
            AvantiOst(0.6, rotta)   # [FIX 90]
            Rwd.Stop()
            print("Passo Vuoto Giro e Inizio Ostacolo Rientro")
            time.sleep(0.2)
            ##########################INIZIO OSTACOLO TERZO GIRO
            if not TrovLinea:
                rotta = RuotaOstacolo(rotta, 80 * Verso)      # [FIX 73]
            Rwd.Stop()
            if Verso==1:
                Crop = Immagine.copy()
                Crop[:, 0:PixMask] = 255
            else: 
                Crop = Immagine.copy()
                Crop[:, WebCam.RisX-PixMask:] = 255 
            Incr_Ril, confid, Centro_x, Img= WebCam.VerificaVerde(Crop)
            TrovLinea=Incr_Ril=="Ln"        
            cv2.imshow('Linea', Crop)
            key = cv2.waitKey(1) & 0xFF
            time.sleep(0.2)
    if not Rwd.GetSwitch()['sw_sof']:
        # [FIX 148] 26/11 12:53 (V60): con lo switch spento a metà ostacolo il programma scriveva lo stesso "FINE
        # OSTACOLO" (e la cabina segnava "superato")
        Rwd.Stop()
        print("Ostacolo interrotto: switch spento")
        return
    print("Trovata Linea e mi posiziono")
    
    AvantiOst(0.5, rotta)                           # [FIX 90]
    if Verso==1:
        Rwd.Gira(-40,VelCross)
    else:
        Rwd.Gira(40,VelCross)
    #time.sleep(0.5)
    print("FINE OSTACOLO")

# ===========================================================================================
#   [FIX 46] INGRESSO E USCITA DELL'ARENA
# ===========================================================================================
ArgentoIgnoraFino = 0.0     # [FIX 81] fino a quando l'argento non si ricontrolla (dopo un falso argento)


def InPianoPerArena():
    # [FIX 81] L'ingresso dell'arena è in piano. Scatola nera 29/10, secondo 93,6: il robot iniziava una rampa
    # (beccheggio 15), YOLO ha visto "argento" dove c'era una curva, il controllo "non sono in piano" guardava
    # solo il beccheggio di QUEL momento con soglia 15 (15 non è > 15) ed è passato: il robot è "entrato" e ha
    # avviato l'arena sulla rampa. Ora il robot deve essere IN PIANO (Pendenza(), mediana di mezzo secondo,
    # beccheggio e rollio sotto ARENA_PIANO_GRADI) da almeno ARENA_PIANO_S secondi.
    try:
        p = Rwd.Pendenza()
    except Exception:
        return True, "pendenza non disponibile"
    if p["tipo"] == "sconosciuto":
        return True, p["testo"]
    g = getattr(RwdConf, "ARENA_PIANO_GRADI", 8)
    if p["tipo"] != "piano":
        return False, f"sono su un tratto inclinato: {p['testo']}"
    if abs(p["becc"]) >= g or abs(p["roll"]) >= g:
        return False, f"sta iniziando un tratto inclinato (beccheggio {p['becc']:+.0f}, rollio {p['roll']:+.0f} gradi)"
    if p["piano_da_s"] < getattr(RwdConf, "ARENA_PIANO_S", 1.0):
        return False, f"sono in piano solo da {p['piano_da_s']:.1f} s (inizio o fine di una rampa)"
    return True, p["testo"]


def ScartaArgento(motivo):
    # [FIX 81] falso argento: per ARENA_IGNORA_S secondi il seguilinea non si ferma più a ricontrollarlo
    # (sulla rampa YOLO può continuare a vedere "argento" e il robot si fermerebbe ogni mezzo secondo)
    global ArgentoIgnoraFino, UltimoArgento
    ArgentoIgnoraFino = time.time() + getattr(RwdConf, "ARENA_IGNORA_S", 0.0)
    UltimoArgento = 0.0
    print(f"Ingresso ANNULLATO: {motivo}. Continuo a seguire la linea")


def _Bgr(img):
    # [FIX 147] le camere danno immagini a 4 canali (XRGB8888): per HSV servono 3 canali
    return img[..., :3] if img is not None and img.ndim == 3 and img.shape[2] == 4 else img


def FrazioneColorataAlta(img):
    # [FIX 147] Quanta parte del TERZO ALTO dell'immagine della camera linea è colorata (saturazione > 60 e non buia)?
    # Striscia argento vera: grigia, 0-10% (11 ingressi veri, 12/11-26/11). Scatola di cartone: 40-84%.
    try:
        h = img.shape[0]
        hsv = cv2.cvtColor(_Bgr(img[: max(1, h // 3)]), cv2.COLOR_BGR2HSV)
        sat = getattr(RwdConf, "ARGENTO_OGGETTO_SAT", 60)
        return float(((hsv[..., 1] > sat) & (hsv[..., 2] > 60)).mean())
    except Exception:
        return 0.0


def OggettoSullArgento(img=None):
    # [FIX 147] LA SCATOLA DELL'OSTACOLO PRESA PER L'INGRESSO. Scatole nere 26/11 V60: 12:53 a 118 s e 12:58 a 50,8 s
    # (e V58 24/11 11:05 a 133,8 e 227,7 s): l'ostacolo è una scatola di cartone; a 10-15 cm la camera linea la vede in
    # alto nell'immagine e YOLO dice "In" (argento) 0,93-0,95. Il laser davanti dice "muro a 11 cm", il robot cerca la
    # porta, poi "Sono entrato nell'arena" in mezzo alla pista. Con un ingresso vero e il laser vicino (muro accanto alla
    # porta, 10-20 cm) la parte alta dell'immagine è grigia. Quindi: laser davanti sotto ARGENTO_OGGETTO_CM e più di
    # ARGENTO_OGGETTO_FRAZ dell'alto dell'immagine colorato = c'è un OGGETTO sulla linea, non la porta dell'arena.
    # Restituisce il motivo (testo) oppure None.
    if not getattr(RwdConf, "ARGENTO_OGGETTO", True):
        return None
    fr = Rwd.FrontaleFiltrato()
    if not (0 < fr < getattr(RwdConf, "ARGENTO_OGGETTO_CM", 25)):
        return None
    fraz = FrazioneColorataAlta(Immagine if img is None else img)
    if fraz < getattr(RwdConf, "ARGENTO_OGGETTO_FRAZ", 0.2):
        return None
    return (f"davanti a {fr} cm c'è un oggetto colorato ({fraz * 100:.0f}% dell'immagine in alto): è l'OSTACOLO, "
            f"non la striscia dell'ingresso")


def ScartaArgentoOggetto(motivo):
    # [FIX 147] come ScartaArgento, ma l'argento si ignora più a lungo: il tempo di aggirare l'ostacolo
    global ArgentoIgnoraFino, UltimoArgento
    ArgentoIgnoraFino = time.time() + getattr(RwdConf, "ARGENTO_OGGETTO_IGNORA_S", 15.0)
    UltimoArgento = 0.0
    print(f"Ingresso ANNULLATO: {motivo}. Continuo a seguire la linea")


def ArenaDavanti():
    # [FIX 111] FALSO ARGENTO IN MEZZO ALLA PISTA. Scatola nera 12/11 ore 10:09 (V43), secondi 93-103: il robot perde la
    # linea dopo una svolta, YOLO scambia un bordo scuro per la striscia argento, i controlli dell'ingresso passano
    # (centratura: "striscia non vista") e il robot "entra" a velocità 68: scende da una discesa di 28 gradi, LoP 2.
    # In quel momento il laser davanti misurava 155-166 cm. Nelle 18 scatole nere, in TUTTI i 15 ingressi veri, al
    # momento di entrare il laser davanti misurava al massimo 105 cm: dietro la porta c'è l'arena (90 cm di fondo).
    # Quindi: se davanti è libero oltre ARGENTO_FRONTE_MAX_CM (150: l'arena del regolamento è profonda al massimo
    # 120 cm, se si entra dal lato corto), lì non c'è l'arena e l'ingresso si annulla.
    # In più, se ARGENTO_DOPO_S > 0, niente ingresso nei primi ARGENTO_DOPO_S secondi dalla partenza della run (il
    # cronometro della V43, che non si azzera con le LoP). Spento di base: nelle prove che partono vicino all'arena
    # l'ingresso vero è arrivato anche a 6, 13 e 17 s.
    # Si decide solo con letture VERE del laser (non 0 = "fuori portata"): se il laser non vede niente non si sa cosa c'è
    # davanti e si lascia entrare come prima (nel simulatore il laser arriva solo a 120 cm).
    lim = getattr(RwdConf, "ARGENTO_FRONTE_MAX_CM", 150)
    try:
        Rwd.FrontaleFiltrato()                        # aggiorna la storia del laser davanti
        adesso = time.time()
        finestra = getattr(RwdConf, "ARGENTO_FRONTE_FINESTRA_S", 0.5)
        valide = sorted(d for (t, d) in list(getattr(Rwd, "_storia_fr", [])) if adesso - t <= finestra and d > 0)
    except Exception:
        valide = []
    if lim and len(valide) >= 3:
        fr = valide[len(valide) // 2]
        if fr > lim:
            return False, (f"il laser davanti vede libero fino a {fr:.0f} cm, ma dietro una porta vera c'è l'arena "
                           f"(al massimo {lim} cm)")
    t_min = getattr(RwdConf, "ARGENTO_DOPO_S", 0)
    t0 = getattr(Monitor, "_t_run", None)
    if t_min and t0 is not None and time.time() - t0 < t_min:
        return False, f"sono passati solo {time.time() - t0:.0f} s dalla partenza (l'argento vero non arriva prima di {t_min} s)"
    return True, ""


def IngressoInterrotto(t0, dove):
    # [FIX 188] (FIX 178 del robot a ruote, V71) SWITCH SPENTO DURANTE L'INGRESSO. Foto della cabina 11/12 09:12 (V70): a 6,4 s STOP 5 (switch spento) e
    # l'Arduino si stacca; il programma continua l'ingresso a motori fermi ("Verificata entrata", 5 volte "l'Arduino
    # taceva", "muro a 0 cm") e a 25,6 s "Sono entrato nell'arena" con il robot fermo davanti alla striscia. Dopo la LoP
    # il robot (rimesso sulla linea) avrebbe cercato le palline in mezzo alla pista. Ora, se dall'inizio dell'ingresso
    # lo switch è stato spento per più di SWITCH_CONFERMA_S (o è spento adesso), l'ingresso NON conta: si torna al
    # seguilinea, che ritroverà la striscia argento. Interruttore INGRESSO_LOP_ANNULLA.
    if not getattr(RwdConf, "INGRESSO_LOP_ANNULLA", True):
        return False
    spento = False
    try:
        spento = Monitor.switch_spento_dopo(t0, getattr(RwdConf, "SWITCH_CONFERMA_S", 0.5))
    except Exception:
        pass
    if not spento and not Rwd.GetSwitch()['sw_sof']:
        spento = SwitchConfermatoSpento()
    if spento:
        Rwd.Stop()
        print(f"Ingresso interrotto: switch spento durante {dove}: non conto l'arena, riparto dalla linea")
    return spento


def TrovaIngressoArena(roll=0, entra=True):
    # Chiamata dal seguilinea quando YOLO vede la striscia ARGENTO ("In").
    # Prima di entrare fa 3 controlli, poi entra dritto col giroscopio. Restituisce True se è entrato.
    #   1) da FERMO, con un fotogramma nuovo, YOLO deve vedere di nuovo l'argento (come FIX 33)
    #   2) oltre la striscia la linea nera NON deve continuare (all'ingresso la linea finisce)
    #   3) il robot deve essere in piano (sulle rampe la camera vede male)
    global RottaArena
    t_ingresso = time.time()                          # [FIX 188] (FIX 178 del robot a ruote, V71)
    Rwd.Stop()
    time.sleep(0.3)                                   # fotogramma nuovo a robot fermo
    Crop = MascheraAlta(Immagine) if roll > 15 else Immagine
    cv2.imshow('Linea', Crop)
    Incr_Ril, confid, _, _ = WebCam.VerificaVerde(Crop)
    if Incr_Ril != "In":
        print("Ingresso non confermato (striscia argento non rivista da fermo): continuo a seguire la linea")
        return False
    oggetto = OggettoSullArgento(Crop)                # [FIX 147] la scatola dell'ostacolo non è l'ingresso
    if oggetto:
        ScartaArgentoOggetto(oggetto)
        return False
    if abs(roll) > 15:
        print("Ingresso non confermato: non sono in piano")
        return False
    in_piano, perche = InPianoPerArena()               # [FIX 81]
    if not in_piano:
        ScartaArgento(perche)
        return False
    oltre = WebCam.LineaOltreStriscia(Crop)
    if oltre:
        print("Falso ARGENTO: oltre la striscia la linea nera continua, non è l'ingresso")
        Rwd.Sterzo(VelSl, 0)                          # supero il punto per non rivederlo subito
        time.sleep(0.3)
        return False
    print('IA     Arena                In In In In In: ', confid,
          "(oltre la striscia niente linea)" if oltre is False else "")
    if not entra:
        return True                                   # [FIX 66] solo il controllo, senza entrare
    # [FIX 71] ENTRARE PERPENDICOLARI ALLA STRISCIA. Scatola nera 26/10: subito prima dell'ingresso c'è un
    # incrocio con verde; il robot ha visto l'argento mentre stava ancora girando (direzione 41 invece di 83)
    # ed è entrato di sbieco di 40 gradi. E la direzione d'ingresso diventa RottaArena, cioè la direzione dei
    # muri per tutto il giro dei muri: anche quello partiva storto.
    rotta_ingresso = DirezioneIngresso(Crop)
    _, _, hd_ora = Rwd.GetGyro()
    if abs(angle_difference(rotta_ingresso, hd_ora)) > 3:
        Rwd.Sterzo(-RwdConf.VelCrs, 0)               # un passo indietro per avere spazio per girarsi
        time.sleep(0.3)
        Rwd.Stop()
        Rwd.RuotaVerso(rotta_ingresso, tolleranza=2, timeout=4.0)
        Rwd.Stop()
    if CentraSullIngresso(rotta_ingresso) == "linea":   # [FIX 71] anche di lato, non solo di direzione
        # [FIX 81] scatola nera 29/10: avanzando piano YOLO vedeva solo la linea ("Ln" 1.00) e niente argento,
        # ma il robot entrava lo stesso. Se la striscia non si rivede e la linea continua, non è l'ingresso.
        ScartaArgento("avanzando non rivedo la striscia argento, vedo solo la linea")
        return False
    arena, perche = ArenaDavanti()                    # [FIX 111] davanti deve esserci l'arena, non la pista
    if not arena:
        ScartaArgento(perche)
        return False
    oggetto = OggettoSullArgento()                    # [FIX 147] anche dopo la centratura (la scatola è ancora lì?)
    if oggetto:
        ScartaArgentoOggetto(oggetto)
        return False
    if IngressoInterrotto(t_ingresso, "la centratura sulla striscia"):    # [FIX 188] (FIX 178 del robot a ruote, V71)
        return False
    RottaArena = rotta_ingresso                       # [FIX 34] riferimento per uscire dritti
    print(" Verificata entrata: entro dritto")
    EntraDallaPorta(rotta_ingresso)                 # [FIX 93]
    if IngressoInterrotto(t_ingresso, "il passaggio della porta"):        # [FIX 188] (FIX 178 del robot a ruote, V71)
        return False
    print("Trovata Fine Linea")
    time.sleep(1)
    Rwd.GetOffLed1()
    return True


def EntraDallaPorta(rotta_ingresso):
    # [FIX 93] PASSARE LA PORTA SENZA TOCCARE GLI STIPITI. Scatola nera 05/11 (V33), secondi 17,8-22: entrando il
    # robot si storce di 8 gradi a sinistra (1 -> 353); Dritto lo raddrizzava RUOTANDO SUL POSTO mentre era ancora
    # dentro la porta: il robot gira attorno al centro delle ruote, il retro sinistro (dove c'è il LED) va verso
    # lo stipite (laser sinistro 22 -> 16 cm) e lo tocca: per 1,5 s la rotazione resta bloccata a 351-353 gradi.
    # Ora nella porta si avanza SENZA ruotare sul posto e si raddrizza solo quando tutto il robot è dentro l'arena.
    # [FIX 96] LA LARGHEZZA DEL ROBOT. Scatola nera 05/11 ore 15:12 (V34), secondi 171,7-174: il laser davanti
    # vedeva libero (102 cm, il fondo dell'arena) ma a 172,6 s il robot ha smesso di avanzare (frontale fermo a
    # 93-97 cm per 1,3 s con i motori a 68) e si è girato di 18 gradi a sinistra (146 -> 128) mentre lo sterzo
    # correggeva a destra: il fianco SINISTRO era agganciato allo stipite. Il robot è largo ROBOT_LARGHEZZA_CM
    # e la porta circa 28 cm: restano pochi cm per lato, e un po' di spostamento o di storto bastano a toccare.
    # Ora, mentre attraversa, il robot controlla due cose:
    #  - si gira da solo di più di ENTRATA_STORTO_GRADI (un fianco è trattenuto: girarsi a sinistra vuol dire
    #    fianco sinistro agganciato);
    #  - il laser davanti non si accorcia più (non avanza: è fermo contro lo stipite).
    # Se succede: arretra fuori dalla porta, si rimette dritto, si sposta di ENTRATA_SPOSTA_CM dalla parte
    # opposta al fianco agganciato e riprova (al massimo ENTRATA_TENTATIVI volte).
    arretrato = CercaAperturaDavanti(rotta_ingresso)  # [FIX 101] cm arretrati per avere spazio: si recuperano entrando
    durata = RwdConf.TempoEntrataArena + arretrato / RwdConf.VelocitaArenaCmS
    PassaLaPorta(rotta_ingresso, durata, IngressoLato if IngressoLato else 1, "Ingresso",
                 getattr(RwdConf, "ENTRATA_TENTATIVI", 5), ultimo_spinge=True)        # [FIX 103] stesso giro di prima
    _, _, hd = Rwd.GetGyro()
    if abs(angle_difference(rotta_ingresso, hd)) > 3:
        print(f"Entrato storto di {angle_difference(hd, rotta_ingresso):+.0f} gradi: mi raddrizzo ora che sono dentro")
        Rwd.RuotaVerso(rotta_ingresso, tolleranza=2, timeout=3.0)
        Rwd.Stop()


def PassaLaPorta(rotta, durata, lato0, nome, tentativi, ultimo_spinge=True, extra_ritento=0.0):
    # [FIX 103] I TENTATIVI PER PASSARE UNA PORTA, uguali per l'INGRESSO (FIX 96, 101) e per l'USCITA.
    # Attraversa con AttraversaPorta; se un fianco resta agganciato allo stipite arretra dritto (senza ruotare),
    # si raddrizza e si sposta di lato, poi riprova:
    #  - "mi sono girato da solo": il fianco agganciato è sicuro (girato a sinistra = fianco sinistro): ci si sposta
    #    di ENTRATA_SPOSTA_CM dall'altra parte;
    #  - "non avanzo": non si sa da che parte è lo stipite: si prova a +4, +8 cm dalla parte prevista (lato0: +1 destra,
    #    -1 sinistra), poi a -4, -8 dall'altra.
    # ultimo_spinge=True: l'ultimo tentativo è senza controlli (l'ingresso, come prima). Con False, se nemmeno l'ultimo
    # riesce si torna indietro e si restituisce False (l'uscita: chi chiama riprende il giro dei muri, FIX 84).
    # extra_ritento: secondi in più per ogni nuovo tentativo (arretrando si perde strada; l'ingresso non lo usa).
    # Restituisce True se è passato.
    cm = getattr(RwdConf, "ENTRATA_SPOSTA_CM", 4.0)
    posti = [lato0 * cm, lato0 * 2 * cm, -lato0 * cm, -lato0 * 2 * cm]
    k_posto = 0
    posizione = 0.0                                   # cm a destra rispetto al primo tentativo
    for tentativo in range(1, tentativi + 1):
        ultimo = tentativo == tentativi
        esito, fatto, lato = AttraversaPorta(rotta, durata + (extra_ritento if tentativo > 1 else 0.0),
                                             controlla=not (ultimo and ultimo_spinge),
                                             camera=(nome == "Uscita"))
        Rwd.Stop()
        if esito == "ok":
            return True
        if ultimo:
            print(f"{nome}: {esito} anche al tentativo {tentativo} di {tentativi}: torno indietro")
            Rwd.Sterzo(-RwdConf.VelCrs, 0)
            time.sleep(min(1.5, fatto * 1.3 + 0.3))
            Rwd.Stop()
            return False
        if esito == "mi sono girato da solo":
            meta = posizione + cm * lato              # prova fisica: il fianco agganciato è quello
        else:
            # [FIX 104] scatola nera 06/11 10:48, 65 s: "mi sposto di 0 cm" (il posto era già quello del tentativo
            # prima): si salta ai posti non ancora provati
            while k_posto < len(posti) and abs(posti[k_posto] - posizione) < 1.0:
                k_posto += 1
            if k_posto < len(posti):
                meta = posti[k_posto]
                k_posto += 1
            else:
                meta = posizione + cm * lato
        sposta = meta - posizione
        posizione = meta
        print(f"{nome}: {esito} dopo {fatto:.1f} s (tocco lo stipite): arretro, mi raddrizzo e mi sposto di "
              f"{abs(sposta):.0f} cm a {'destra' if sposta > 0 else 'sinistra'} (tentativo {tentativo} di {tentativi})")
        Rwd.Sterzo(-RwdConf.VelCrs, 0)               # fuori dalla porta, dritto indietro (senza ruotare)
        time.sleep(min(1.5, fatto * 1.3 + 0.3))
        Rwd.Stop()
        Rwd.RuotaVerso(rotta, tolleranza=2, timeout=3.0)
        Rwd.Stop()
        SpostaDiLato(rotta, sposta)
    return True


def AttraversaPorta(rotta, durata, controlla=True, camera=False):
    # [FIX 96] Avanza per "durata" secondi verso "rotta" senza ruotare sul posto. Lo sterzo corregge almeno con
    # ENTRATA_STERZO_MIN (sotto circa 40 i servo a rotazione continua non girano: FIX 64).
    # Restituisce (esito, secondi fatti, lato): esito "ok", "mi sono girato da solo" o "non avanzo";
    # lato = +1 se il fianco agganciato è il SINISTRO (bisogna spostarsi a destra), -1 se è il destro.
    # [FIX 103] camera=True (uscita): anche la striscia NERA ferma nell'immagine vuol dire "non avanzo" (FIX 84)
    t0 = time.time()
    fronte = []                                         # (istante, laser davanti)
    storia_striscia = []
    segno_prec, t_segno = 0, t0                         # [FIX 104] quando lo sterzo ha cambiato verso l'ultima volta
    s_min = getattr(RwdConf, "ENTRATA_STERZO_MIN", 45)
    storto = getattr(RwdConf, "ENTRATA_STORTO_GRADI", 8)
    # [FIX 153] USCITA CORTA: appena la striscia nera è passata sotto la camera e si vede la linea fuori, mi fermo
    corta = camera and getattr(RwdConf, "USCITA_CORTA", True)
    v_cms = RwdConf.VelocitaArenaCmS / 0.7              # VelocitaArenaCmS è misurata a VelArena*0.7; qui si va a VelArena
    striscia_vista, t_via, dopo_cm = False, None, 0.0
    storia_img = []                                     # [FIX 159] (istante, immagine piccola della camera linea)
    while True:
        adesso = time.time()
        fatto = adesso - t0
        if fatto >= durata or not Rwd.GetSwitch()['sw_sof']:
            return "ok", fatto, 0
        if camera and getattr(RwdConf, "USCITA_IMMAGINE_FERMA", True) and fatto > 0.8 and Immagine is not None:
            # [FIX 159] INCASTRATO CONTRO LO STIPITE SENZA ACCORGERSENE. Simulatore (V65, pista gara, seme 1, 259-320 s):
            # arrivato alla porta di sbieco, il robot esce col centro all'altezza dello stipite; uno spigolo si incastra,
            # la camera intanto ha già passato la striscia e vede la linea fuori ("Uscita confermata"), il seguilinea
            # spinge per 60 s. Il controllo "non avanzo" del laser davanti non scatta: davanti, attraverso la porta, il
            # laser non vede niente. Ma se le ruote girano e il robot avanza, l'immagine della camera linea cambia; se per
            # USCITA_IMMAGINE_FERMA_S resta uguale il robot è fermo contro qualcosa: "non avanzo" (si arretra, ci si
            # sposta di lato e si riprova, FIX 96/103).
            piccola = cv2.resize(cv2.cvtColor(_Bgr(Immagine), cv2.COLOR_BGR2GRAY), (44, 26)).astype(float)
            storia_img.append((adesso, piccola))
            while storia_img and adesso - storia_img[0][0] > getattr(RwdConf, "USCITA_IMMAGINE_FERMA_S", 1.2) + 0.3:
                storia_img.pop(0)
            vecchie = [im for t, im in storia_img if adesso - t >= getattr(RwdConf, "USCITA_IMMAGINE_FERMA_S", 1.2)]
            if vecchie and float(abs(piccola - vecchie[-1]).mean()) < getattr(RwdConf, "USCITA_IMMAGINE_FERMA_DIFF", 2.0):
                sx, _, dx = LaserVeri()
                print(f"Uscita: l'immagine della camera linea non cambia da {getattr(RwdConf, 'USCITA_IMMAGINE_FERMA_S', 1.2)} s: "
                      "sono fermo contro lo stipite")
                return "non avanzo", fatto, (1 if sx < dx else -1)
        if corta:
            # [FIX 153] SCATOLE NERE 01/12 (V63). 11:24, 548-570 s: vista la striscia nera dell'uscita, il robot è andato
            # dritto a velocità 68 per 3,1 s (circa 45 cm, la piastrella è di 30), ha cercato la linea lontano dalla
            # porta e ha preso quella di un'altra piastrella; dopo 3 s vedeva l'argento dell'ingresso. 11:35, 478-514 s:
            # stessa cosa con la linea che porta all'ingresso, lì accanto. Il prof: "esce ma avanza molto e attiva il
            # seguilinea quando si trova su una piastrella che non è più quella subito dopo l'uscita". La linea che
            # porta via dall'arena parte proprio dalla striscia d'uscita: appena la striscia è passata sotto la camera
            # (non si vede più) e la camera vede la linea, il seguilinea parte da lì. Se la linea non si vede, al
            # massimo USCITA_DOPO_STRISCIA_CM dopo la striscia ci si ferma e la si cerca intorno.
            img_c = Immagine
            if img_c is not None:
                if WebCam.StrisciaNera(img_c) is not None:
                    striscia_vista, t_via, dopo_cm = True, None, 0.0
                elif striscia_vista:
                    if t_via is not None:
                        dopo_cm += v_cms * (adesso - t_via)
                    t_via = adesso
                    linea = dopo_cm >= getattr(RwdConf, "USCITA_DOPO_STRISCIA_MIN_CM", 3) and \
                        WebCam.CercaBlocchiCol(img_c, "nero", WebCam.AreaSigBk)[0]
                    if linea or dopo_cm >= getattr(RwdConf, "USCITA_DOPO_STRISCIA_CM", 20):
                        print(f"Uscita: la striscia nera è passata sotto la camera da {dopo_cm:.0f} cm, "
                              + ("vedo la linea: parto da qui" if linea else "la linea non si vede: mi fermo e la cerco qui"))
                        return "ok", fatto, 0
        becc, _, hd = Rwd.GetGyro()
        if camera and getattr(RwdConf, "USCITA_DISCESA_FUORI", True) and becc <= -getattr(RwdConf, "USCITA_DISCESA_GRADI", 8) \
                and fatto > 0.3:
            # [FIX 150] USCITO E NON SE NE ACCORGEVA. Scatola nera 26/11 14:57 (V61), 489 s: il robot passa la porta
            # dell'uscita, il muso scende nella discesa fuori dall'arena (beccheggio da 0 a -26), il laser sinistro legge
            # 331-355 cm (fuori dall'arena) e la camera vede la linea a zig-zag della pista. Inclinandosi, il laser davanti
            # passa da 30 a 50 cm e il controllo "non avanzo" lo faceva tornare dentro. Muso giù durante l'uscita = sono
            # fuori, sto scendendo dalla porta.
            print(f"Uscita: il muso scende (beccheggio {becc:+d}): sono fuori dall'arena, sto scendendo dalla porta")
            return "ok", fatto, 0
        err = angle_difference(rotta, hd)
        corr = max(-100.0, min(100.0, 3.0 * err))
        if abs(err) >= 3:
            corr = math.copysign(max(abs(corr), s_min), err)
        segno = (corr > 0) - (corr < 0)
        if segno and segno != segno_prec:
            segno_prec, t_segno = segno, adesso
        Rwd.Sterzo(VelArena, corr)
        sx, fr, dx = LaserVeri()
        fronte.append((adesso, fr))
        if controlla and fatto > 0.5:
            # [FIX 104] scatola nera 06/11 10:48, 54-55 s: lo sterzo minimo (45) ha portato il robot da 355 a 0 gradi,
            # poi per il ritardo dei servo ha continuato fino a 7 anche sterzando al contrario: "mi sono girato da
            # solo" senza nessuno stipite, e il robot si è spostato dalla parte sbagliata. Ora conta solo se lo sterzo
            # spinge già da ENTRATA_RITARDO_STERZO_S nel verso giusto e il robot si allontana lo stesso.
            if abs(err) > storto and adesso - t_segno >= getattr(RwdConf, "ENTRATA_RITARDO_STERZO_S", 0.5):
                return "mi sono girato da solo", fatto, (1 if err > 0 else -1)
            # [FIX 106] FALSI "NON AVANZO" CON LA PORTA APERTA. Scatola nera 09/11 (V40), secondi 136, 143, 149, 158: robot
            # dritto e centrato, laser davanti 101-103 cm (il fondo dell'arena attraverso la porta); dopo 0,6 s "non
            # avanzo (tocco lo stipite)" e retromarcia, 4 volte di fila: 48 s persi. Ma il robot stava entrando: il laser
            # sinistro passava lo stipite (48 -> 64 -> 85 -> 101 cm) e la rotta restava dritta. A circa 1 m il laser
            # davanti balla di +-2 cm da fermo (deviazione standard 2,1 cm, letture da 96 a 106) e in 0,6 s, partendo
            # da fermo, il robot fa solo 3-5 cm: il confronto con 1,5 cm scattava a caso. Nel simulatore non si vedeva
            # (rumore 0,7 cm). Ora, se davanti è lontano (almeno ENTRATA_LONTANO_CM), il controllo comincia dopo
            # ENTRATA_LONTANO_ATTESA_S, confronta con le letture di 1,2-1,5 s prima e vuole almeno ENTRATA_LONTANO_AVANZO_CM:
            # se il robot avanza davvero, in 1,2 s il laser si accorcia di circa 10 cm. Da vicino resta tutto come prima
            # (lì il laser è preciso), e "mi sono girato da solo" (il caso vero del 5/11 alle 15:12) non cambia.
            vicino = [f for (t, f) in fronte if adesso - t <= 0.3]
            lontano = bool(vicino) and sorted(vicino)[len(vicino) // 2] >= getattr(RwdConf, "ENTRATA_LONTANO_CM", 60)
            if lontano:
                if fatto < getattr(RwdConf, "ENTRATA_LONTANO_ATTESA_S", 1.5):
                    prima = []                          # troppo presto: a questa distanza non si capisce ancora
                else:
                    prima = [f for (t, f) in fronte if 1.2 <= adesso - t <= 1.5]
                soglia = getattr(RwdConf, "ENTRATA_LONTANO_AVANZO_CM", 5.0)
            else:
                prima = [f for (t, f) in fronte if 0.6 <= adesso - t <= 0.9]
                soglia = getattr(RwdConf, "ENTRATA_AVANZO_MIN_CM", 1.5)
            ora = vicino
            # [FIX 101] anche con il laser davanti cortissimo (prima solo sopra 3 cm): nel simulatore, contro lo spigolo
            # dello stipite il laser segnava 1 cm e il robot spingeva fino alla fine del tempo senza accorgersene
            if len(prima) >= 2 and len(ora) >= 2:
                f_prima, f_ora = sorted(prima)[len(prima) // 2], sorted(ora)[len(ora) // 2]
                if camera and getattr(RwdConf, "USCITA_DISCESA_FUORI", True) \
                        and f_ora - f_prima > getattr(RwdConf, "USCITA_LASER_APERTO_CM", 10):
                    # [FIX 150] il laser davanti si è ALLUNGATO di molto: davanti non c'è uno stipite che mi blocca
                    # (con lo stipite resterebbe uguale), si è aperto lo spazio fuori dalla porta: continuo
                    pass
                elif f_ora < 150 and f_prima - f_ora < soglia:
                    if IngressoLato:
                        lato = IngressoLato             # [FIX 101] dalla parte opposta all'ultima svolta
                    elif abs(err) >= 2:
                        lato = 1 if err > 0 else -1
                    else:
                        lato = 1 if sx < dx else -1     # il fianco più vicino a qualcosa è quello agganciato
                    return "non avanzo", fatto, lato
            if camera:
                FotogrammaNuovo()
                if StrisciaFerma(storia_striscia):
                    return "non avanzo", fatto, (1 if sx < dx else -1)
        time.sleep(0.03)


def SpostaDiLato(rotta, cm, indietro=False):
    # [FIX 96] Spostamento laterale di "cm" (positivi = a destra) restando rivolto verso "rotta": ruota di 40 gradi,
    # avanza, si raddrizza (come la centratura sull'ingresso, FIX 71). Avanza anche di circa 1,2 x cm.
    # [FIX 101] indietro=True: alla fine arretra di quei 1,2 x cm, così resta alla stessa distanza dal muro.
    if abs(cm) < 0.5:
        return
    lato = 1 if cm > 0 else -1
    via = (rotta + 40 * lato) % 360
    Rwd.RuotaVerso(via, tolleranza=2, timeout=3.0)
    Rwd.Dritto(RwdConf.VelCrs, abs(cm) / math.sin(math.radians(40)) / RwdConf.VelocitaArenaCmS, heading_ref=via)
    Rwd.Stop()
    Rwd.RuotaVerso(rotta, tolleranza=2, timeout=3.0)
    Rwd.Stop()
    if indietro:
        Rwd.Sterzo(-RwdConf.VelCrs, 0)
        time.sleep(abs(cm) / math.tan(math.radians(40)) / RwdConf.VelocitaArenaCmS)
        Rwd.Stop()


def FrontaleDaFermo():
    # [FIX 101] laser davanti a robot fermo: mediana di 5 letture in un quarto di secondo
    letture = []
    for _ in range(5):
        letture.append(LaserVeri()[1])
        time.sleep(0.05)
    return sorted(letture)[2]


def CercaAperturaDavanti(rotta):
    # [FIX 101] PRIMA DI ENTRARE: DAVANTI C'E' LA PORTA O IL MURO? Scatola nera 05/11 ore 16:12: girato verso la porta,
    # il laser davanti misurava 18-20 cm (il muro accanto alla porta: attraverso la porta si vedrebbe il fondo
    # dell'arena, 90 cm e più) e il robot è andato a sbattere 2 volte. Se davanti c'è il muro, il robot si sposta di lato
    # a passi di ENTRATA_CERCA_PASSO_CM, restando alla stessa distanza dal muro, finché il laser vede lontano; poi si
    # sposta ancora di ENTRATA_OLTRE_CM per mettersi verso il centro della porta (il laser "vede lontano" appena il suo
    # fascio supera lo stipite, quando il robot è ancora vicino al bordo). Si cerca prima dalla parte opposta all'ultima
    # svolta (FIX 101), poi dall'altra. Restituisce i cm di cui ha arretrato (da recuperare entrando).
    # [FIX 104] la ricerca vera e propria è in CercaApertura, usata anche per l'uscita.
    global IngressoLato
    arretrato, trovata, verso = CercaApertura(rotta, IngressoLato if IngressoLato else -1,
                                              getattr(RwdConf, "INGRESSO_LIBERO_CM", 40), "Ingresso",
                                              " (dalla parte opposta all'ultima svolta)" if IngressoLato else "")
    if trovata and verso:
        IngressoLato = verso
    return arretrato


def CercaApertura(rotta, lato, libero, nome, perche="", un_lato=False):
    # [FIX 101] [FIX 104] Davanti c'è l'apertura (laser davanti >= libero)? Se no, la cerca spostandosi di lato a passi,
    # prima verso "lato" (+1 destra, -1 sinistra), poi (se un_lato=False) dall'altra parte.
    # Restituisce (cm arretrati, trovata, verso in cui l'ha trovata: 0 se c'era già).
    f = FrontaleDaFermo()
    if f >= libero:
        return 0.0, True, 0
    passo = getattr(RwdConf, "ENTRATA_CERCA_PASSO_CM", 4.0)
    n = getattr(RwdConf, "ENTRATA_CERCA_PASSI", 5)
    print(f"{nome}: davanti c'è muro a {f} cm, non la porta: la cerco spostandomi a {'destra' if lato > 0 else 'sinistra'}"
          + perche)
    arretrato = 0.0
    spazio = getattr(RwdConf, "CERCA_SPAZIO_CM", 22)  # [FIX 104] prima 16: troppo poco, nel simulatore lo spigolo
    if f < spazio:                                     # toccava il muro e il robot restava girato di 35 gradi
        arretrato = spazio - f
        Rwd.Sterzo(-RwdConf.VelCrs, 0)
        time.sleep(arretrato / RwdConf.VelocitaArenaCmS)
        Rwd.Stop()
    posizione = 0.0                                    # cm a destra rispetto a dove ha cominciato
    giri = ((lato, n),) if un_lato else ((lato, n), (-lato, 2 * n))   # dall'altra parte: prima torna indietro, poi cerca
    for verso, passi in giri:
        if verso != lato:
            print(f"{nome}: a {'destra' if lato > 0 else 'sinistra'} niente apertura dopo {n * passo:.0f} cm: "
                  f"torno indietro e provo dall'altra parte")
        for k in range(1, passi + 1):
            if not Rwd.GetSwitch()['sw_sof']:
                return arretrato, False, 0
            SpostaDiLato(rotta, passo * verso, indietro=True)   # a piccoli passi: un passo lungo andrebbe contro il muro
            posizione += passo * verso
            # [FIX 104] il laser vale solo se il robot guarda davvero dritto: girato di 35 gradi (rotazione bloccata
            # contro il muro) vedeva 58 cm in diagonale e credeva di aver trovato l'apertura
            _, _, hd = Rwd.GetGyro()
            if abs(angle_difference(rotta, hd)) > 4:
                Rwd.Sterzo(-RwdConf.VelCrs, 0)
                time.sleep(0.3)
                Rwd.Stop()
                arretrato += 0.3 * RwdConf.VelocitaArenaCmS
                Rwd.RuotaVerso(rotta, tolleranza=2, timeout=3.0)
                Rwd.Stop()
                _, _, hd = Rwd.GetGyro()
                if abs(angle_difference(rotta, hd)) > 4:
                    continue
            f = FrontaleDaFermo()
            if f >= libero:
                oltre = getattr(RwdConf, "ENTRATA_OLTRE_CM", 6.0)
                print(f"{nome}: apertura trovata a {abs(posizione):.0f} cm a {'destra' if posizione > 0 else 'sinistra'} "
                      f"(laser davanti {f} cm): mi sposto ancora di {oltre:.0f} cm verso il centro della porta")
                SpostaDiLato(rotta, oltre * verso, indietro=True)
                return arretrato, True, verso
    if un_lato and posizione:
        for _ in range(int(round(abs(posizione) / passo))):      # torno dove ero, a piccoli passi
            SpostaDiLato(rotta, -passo * lato, indietro=True)
    print(f"{nome}: apertura non trovata col laser" + (", entro come prima" if nome == "Ingresso" else ""))
    return arretrato, False, 0


def TerrenoDaPixel(u, v, W, H):
    # [FIX 71] Punto del pavimento (cm avanti dal centro del robot, cm a destra) visto dal pixel (u, v) della
    # camera linea, con le misure della camera (altezza, inclinazione, campo visivo) in ViennaDataConf.
    tau = math.radians(RwdConf.CAM_LINEA_INCLINAZIONE)
    f = (W / 2) / math.tan(math.radians(RwdConf.CAM_LINEA_HFOV / 2))
    xc, yc = (u - W / 2) / f, (v - H / 2) / f
    giu = math.cos(tau) + yc * math.sin(tau)
    t = RwdConf.CAM_LINEA_ALTEZZA / max(0.05, giu)
    return RwdConf.CAM_LINEA_AVANTI + t * (math.sin(tau) - yc * math.cos(tau)), t * xc


UltimoArgento = 0.0         # [FIX 75] istante in cui YOLO ha visto l'ultima volta la striscia argento
UltimoDietrofront = 0.0     # [FIX 98] istante dell'ultimo dietrofront per un argento dopo l'arena


def ArgentoAllaFineDelNastro():
    # [FIX 156] "INTERRUZIONE" CHE ERA L'INGRESSO. Scatole nere 01/12 (V63): 11:18 a 21 s, 11:19 a 86 s, 11:35 a 82 e
    # 100 s. Il robot arriva all'ingresso dell'arena di sbieco (rotta 58-61, a metà curva): YOLO vede la fine della linea
    # contro la striscia argento presa di traverso e dice "Di" (interruzione, 0,83-0,89); il robot segue il nastro fino
    # alla fine e gira per "attraversare il vuoto" verso l'arena: il prof lo ferma (LoP). Fermo, appena dopo, YOLO vedeva
    # "In" al 100%. Ora a fine nastro, prima di attraversare, si riguarda da fermi: se in 2 fotogrammi su 3 c'è l'argento
    # è l'ingresso (si prova come quando la linea finisce dopo l'argento, FIX 75).
    if not getattr(RwdConf, "GAP_ARGENTO_CONTROLLO", True) or UscitaArenaFatta or time.time() < ArgentoIgnoraFino:
        return False
    global UltimoArgento
    Rwd.Stop()

    def quante():
        n = 0
        for _ in range(3):
            img = FotogrammaNuovo(1)
            if img is not None and WebCam.VerificaVerde(img.copy())[0] == "In":
                n += 1
        return n
    si = quante()
    if si < 2:
        # la fine del nastro è in fondo all'immagine: la striscia (subito dopo) può essere già quasi sotto la camera.
        # Arretro di qualche cm e riguardo; se non è l'argento torno dove ero.
        indietro = getattr(RwdConf, "GAP_ARGENTO_INDIETRO_S", 0.3)
        Rwd.Dritto(-RwdConf.VelCrs, indietro, ruota=False)
        Rwd.Stop()
        si = max(si, quante())
        if si < 2:
            Rwd.Dritto(RwdConf.VelCrs, indietro, ruota=False)
            Rwd.Stop()
    if si >= 2:
        print(f"Ingresso: a fine nastro vedo la striscia ARGENTO ({si} foto su 3): non è un'interruzione, provo l'ingresso")
        UltimoArgento = time.time()
        return True
    return False


def IngressoDopoArgento():
    # [FIX 75] Riprova dell'ingresso: mi giro nella direzione giusta (FIX 71), avanzo piano finché rivedo la
    # striscia (CentraSullIngresso) ed entro. Restituisce True se è entrato.
    global RottaArena, UltimoArgento
    UltimoArgento = 0.0
    t_ingresso = time.time()                          # [FIX 188] (FIX 178 del robot a ruote, V71)
    Rwd.Stop()
    rotta = DirezioneIngresso(None)
    print(f"Linea finita subito dopo l'argento: riprovo l'ingresso verso {rotta:.0f}")
    Rwd.Sterzo(-RwdConf.VelCrs, 0)
    time.sleep(0.3)
    Rwd.Stop()
    Rwd.RuotaVerso(rotta, tolleranza=2, timeout=4.0)
    Rwd.Stop()
    if not InPianoPerArena()[0]:                      # [FIX 81]
        print("Striscia argento non ritrovata: cerco la linea (non sono in piano)")
        return False
    if CentraSullIngresso(rotta) is not True:
        print("Striscia argento non ritrovata: cerco la linea")
        return False
    arena, perche = ArenaDavanti()                    # [FIX 111]
    if not arena:
        ScartaArgento(perche)
        return False
    if IngressoInterrotto(t_ingresso, "la centratura sulla striscia"):    # [FIX 188] (FIX 178 del robot a ruote, V71)
        return False
    RottaArena = rotta
    print(" Verificata entrata: entro dritto")
    EntraDallaPorta(rotta)                          # [FIX 93]
    if IngressoInterrotto(t_ingresso, "il passaggio della porta"):        # [FIX 188] (FIX 178 del robot a ruote, V71)
        return False
    print("Trovata Fine Linea")
    time.sleep(1)
    Rwd.GetOffLed1()
    return True


def CentraSullIngresso(rotta):
    # [FIX 71] Già girato verso l'arena, il robot può essere spostato di lato rispetto alla porta (ha visto
    # l'argento a metà curva): nel simulatore era 11 cm fuori centro e lo stipite lo fermava. La striscia è
    # lunga INGRESSO_STRISCIA_CM e la camera ne vede circa 14 cm: se un'estremità della striscia è dentro
    # l'immagine, il centro della porta è a mezza striscia da quell'estremità. Se serve, il robot si sposta di
    # lato (arretra, ruota di 40 gradi, avanza, si raddrizza).
    # avanzo piano finché la camera rivede la striscia (dopo il passo indietro può essere fuori vista)
    t0 = time.time()
    Incr, box, img = None, None, None
    viste = []                                        # [FIX 81] cosa ha visto YOLO avanzando
    while time.time() - t0 < 1.5:
        img = FotogrammaNuovo()
        if img is None:
            return
        Incr, _, _, _ = WebCam.VerificaVerde(img)
        viste.append(Incr)
        box = WebCam.UltimoBoxLinea[0]
        if Incr == "In" and box is not None:
            break
        Rwd.Dritto(int(RwdConf.VelCrs * 0.7), 0.15, heading_ref=rotta)
        Rwd.Stop()
    if Incr != "In" or box is None:
        if viste and viste.count("Ln") >= max(2, len(viste) - 1):
            print(f"Centratura sull'ingresso: striscia non vista, YOLO vede la linea ({viste.count('Ln')} volte su {len(viste)})")
            return "linea"                            # [FIX 81] la linea continua: non è l'ingresso
        print("Centratura sull'ingresso: striscia non vista")
        return False
    H, W = img.shape[:2]
    u0, u1 = box[0] * W / 224.0, box[2] * W / 224.0
    v = (box[1] + box[3]) / 2 * H / 224.0
    meta = RwdConf.INGRESSO_STRISCIA_CM / 2
    spost = 0.0
    if u0 > 6 and u1 >= W - 6:            # si vede l'estremità SINISTRA: la porta è più a destra
        spost = TerrenoDaPixel(u0, v, W, H)[1] + meta
    elif u1 < W - 6 and u0 <= 6:          # si vede l'estremità DESTRA: la porta è più a sinistra
        spost = TerrenoDaPixel(u1, v, W, H)[1] - meta
    if abs(spost) < RwdConf.INGRESSO_TOLLERANZA_CM:
        print(f"Centratura sull'ingresso: centrato ({spost:+.1f} cm)")
        return True
    print(f"Centratura sull'ingresso: porta {abs(spost):.0f} cm a {'destra' if spost > 0 else 'sinistra'}, mi sposto")
    lato = 1 if spost > 0 else -1
    via = (rotta + 40 * lato) % 360
    Rwd.Dritto(-RwdConf.VelCrs, 0.6, heading_ref=rotta)
    Rwd.Stop()
    Rwd.RuotaVerso(via, tolleranza=2, timeout=3.0)
    Rwd.Dritto(RwdConf.VelCrs, abs(spost) / math.sin(math.radians(40)) / RwdConf.VelocitaArenaCmS, heading_ref=via)
    Rwd.Stop()
    Rwd.RuotaVerso(rotta, tolleranza=2, timeout=3.0)
    Rwd.Stop()
    return True


def DirezioneIngresso(Crop):
    # [FIX 71] In che direzione entrare nell'arena? Perpendicolare alla striscia argento, cioè lungo la linea
    # nera che arriva alla striscia.
    #  1) LINEA: retta sui pixel neri tra il robot e la striscia (sotto il riquadro "In" di YOLO); il suo
    #     angolo rispetto alla verticale dell'immagine si somma alla direzione del robot;
    #  2) GRIGLIA: le piastrelle (e i muri dell'arena) sono a 90 gradi da RiferimentoGriglia, misurato alla
    #     partenza. Se la linea dice quasi la stessa cosa (entro 10 gradi) si fa la media; se la linea non si
    #     vede si usa il lato delle piastrelle più vicino (entro 20 gradi) oppure, se il robot stava girando,
    #     il lato successivo nel verso della svolta (come FIX 62);
    #  3) se non si sa niente: la direzione attuale (come prima).
    import numpy as np
    global IngressoLato
    IngressoLato = 0
    _, _, hd = Rwd.GetGyro()
    # 0) SVOLTA APPENA FATTA: se negli ultimi SVOLTA_INGRESSO_S secondi il robot ha girato a un incrocio,
    #    la direzione giusta è quella prima della svolta + 90 gradi (scatola nera 26/10: prima 353, poi
    #    l'argento visto a 41 gradi a metà curva; giusto era 83)
    if SvoltaAttesa is not None and time.time() - SvoltaAttesa[0] <= RwdConf.SVOLTA_INGRESSO_S:
        attesa = SvoltaAttesa[1]
        if abs(angle_difference(attesa, hd)) <= 70:
            if RiferimentoGriglia is not None:
                # la direzione prima della svolta non è sempre precisa (il robot può arrivare all'incrocio
                # uscendo da una curva): ci si aggancia al lato delle piastrelle più vicino
                dg = angle_difference(attesa, RiferimentoGriglia)
                g = (RiferimentoGriglia + 90 * round(dg / 90.0)) % 360
                # [FIX 96] prima solo entro 25 gradi: nel simulatore (pista della scuola, seme 3) la direzione
                # prima della svolta era sbagliata di 26 gradi, il robot è entrato verso 116 invece di 90, ha
                # preso lo spigolo della porta ed è rimasto incastrato. La porta è in un muro parallelo alle
                # piastrelle: ci si aggancia al lato più vicino fino a INGRESSO_AGGANCIO_GRADI.
                if abs(angle_difference(attesa, g)) <= getattr(RwdConf, "INGRESSO_AGGANCIO_GRADI", 25):
                    attesa = g
            # [FIX 101] DA CHE PARTE E' ARRIVATO IL ROBOT. Scatole nere 05/11: alle 15:52 (svolta a SINISTRA prima
            # dell'argento) il fianco sinistro toccava lo stipite; alle 16:12 (svolta a DESTRA) il robot era spostato a
            # destra della porta (laser davanti a 20 cm: muro, non la porta) ma si spostava a destra lo stesso, perché
            # il lato si deduceva da un errore di direzione di 4 gradi. Il prof: "il sistema si deve regolare in base
            # alla direzione dell'ultima svolta prima dell'argento". Il robot gira quando la camera (12 cm davanti alle
            # ruote) è sull'incrocio: il centro del robot resta indietro, cioè dalla parte da cui arriva. Dopo una
            # svolta a destra è spostato a DESTRA della porta e deve andare a SINISTRA, e viceversa.
            verso = SvoltaAttesa[2] if len(SvoltaAttesa) > 2 else 0
            IngressoLato = -verso
            if verso:
                print(f"Ingresso subito dopo una svolta a {'DESTRA' if verso > 0 else 'SINISTRA'}: entro verso {attesa:.0f} "
                      f"(robot a {hd}); se serve mi sposto a {'sinistra' if verso > 0 else 'destra'}")
            else:
                print(f"Ingresso subito dopo una svolta: entro verso {attesa:.0f} (robot a {hd})")
            return attesa
    linea = None
    box = WebCam.UltimoBoxLinea[0]
    # la retta si cerca sotto la striscia: solo se il riquadro di YOLO è stretto (striscia di traverso);
    # con la striscia di sbieco il riquadro copre quasi tutta l'immagine
    if box is not None and (box[3] - box[1]) > 0.6 * 224:
        box = None
    if box is not None and Crop is not None:
        H = Crop.shape[0]
        y0 = int(min(H - 1, max(0, box[3] * H / 224.0)))
        if H - y0 >= 0.15 * H:
            g = cv2.cvtColor(Crop[y0:, :, :3], cv2.COLOR_BGR2GRAY)
            ys, xs = np.nonzero(g < RwdConf.SOGLIA_NERO)
            if len(xs) >= 150:
                vx, vy, _, _ = cv2.fitLine(np.column_stack([xs, ys]).astype(np.float32), cv2.DIST_L2, 0, 0.01, 0.01).flatten()
                if vy > 0:
                    vx, vy = -vx, -vy
                ang = math.degrees(math.atan2(vx, -vy))
                if abs(ang) <= 70:
                    linea = (hd + ang) % 360
    griglia = None
    if RiferimentoGriglia is not None:
        base = linea if linea is not None else hd
        dg = angle_difference(base, RiferimentoGriglia)
        griglia = (RiferimentoGriglia + 90 * round(dg / 90.0)) % 360
    if linea is not None:
        if griglia is not None and abs(angle_difference(linea, griglia)) <= 10:
            rotta = (linea + angle_difference(griglia, linea) / 2) % 360
            print(f"Ingresso: linea verso {linea:.0f}, piastrelle verso {griglia:.0f}: entro verso {rotta:.0f} (robot a {hd})")
        elif griglia is not None and abs(angle_difference(linea, griglia)) <= getattr(RwdConf, "INGRESSO_AGGANCIO_GRADI", 0):
            # [FIX 96] la retta sui pixel neri può prendere un pezzo di curva: la porta è comunque parallela
            # alle piastrelle, quindi vale il lato delle piastrelle
            rotta = griglia
            print(f"Ingresso: linea verso {linea:.0f} ma piastrelle verso {griglia:.0f}: entro verso {rotta:.0f} (robot a {hd})")
        else:
            rotta = linea
            print(f"Ingresso: la linea va verso {linea:.0f} (robot a {hd}): entro così")
        return rotta
    if griglia is not None:
        giro = 0.0
        if StoricoRotta:
            giro = angle_difference(hd, StoricoRotta[0][1])        # quanto ho girato negli ultimi secondi
        if abs(angle_difference(hd, griglia)) <= 25:
            print(f"Ingresso: linea non misurabile, lato delle piastrelle verso {griglia:.0f} (robot a {hd})")
            return griglia
        if abs(giro) > 20:
            dg = angle_difference(hd, RiferimentoGriglia)
            passo = math.ceil(dg / 90.0) if giro > 0 else math.floor(dg / 90.0)
            avanti = (RiferimentoGriglia + 90 * passo) % 360
            if abs(angle_difference(hd, avanti)) <= 60:
                print(f"Ingresso: stavo girando ({giro:+.0f} gradi): entro verso {avanti:.0f} (robot a {hd})")
                return avanti
    print(f"Ingresso: direzione non misurabile, entro dritto verso {hd}")
    return hd


# ===========================================================================================
#   [FIX 53] USCITA COSTEGGIANDO LE PARETI (metodo della squadra, 22/10)
# ===========================================================================================
# lato = +1: parete a SINISTRA del robot (agli angoli gira a destra); lato = -1: parete a DESTRA.
def RottaParete(hd):
    # Le pareti dell'arena sono a multipli di 90 gradi rispetto alla direzione con cui il robot è entrato.
    base = RottaArena if RottaArena is not None else 0
    return (base + 90 * round(angle_difference(hd, base) / 90.0)) % 360


def GiraA(rotta):
    # Ruota fino alla direzione assoluta "rotta". Se non ci arriva (per esempio uno spigolo del robot
    # tocca un triangolo o la parete) arretra un po' e riprova una volta.
    for tentativo in range(2):
        if getattr(RwdConf, "DRITTO_RUOTA_GRADI", 0):
            # [FIX 64] rotazione ad anello chiuso: arriva entro 3 gradi (prima Gira si fermava a 3 gradi ma
            # il robot continuava a ruotare e nella scatola nera finiva 8-14 gradi oltre, ad ogni angolo).
            # [FIX 65] se la rotazione è bloccata il giroscopio se ne accorge in 0,6 s (prima 4 s di timeout)
            esito = Rwd.RuotaVerso(rotta, VelArena, tolleranza=3, timeout=6.0)
            if esito is True:
                return True
            if esito == "bloccato":
                print("Giroscopio: la rotazione è bloccata, uno spigolo tocca qualcosa. Arretro e riprovo")
            else:
                print("Non riesco a girarmi: arretro e riprovo")
        else:
            _, _, hd = Rwd.GetGyro()
            Rwd.Gira(angle_difference(rotta, hd), VelArena, timeout=4.0)
            Rwd.Stop()
            _, _, hd = Rwd.GetGyro()
            if abs(angle_difference(rotta, hd)) < 15:
                return True
            print("Non riesco a girarmi: arretro e riprovo")
        Rwd.Sterzo(-VelArena, 0)
        time.sleep(0.4)
        Rwd.Stop()
    return False


def ArduinoVivo():
    # Se Arduino non manda dati da più di 0,3 s, laser e giroscopio sono a 0: il robot si ferma e aspetta
    # fino a 3 s invece di guidare alla cieca (scatola nera del 21/10, secondo 443).
    if time.time() - getattr(Rwd, "_last_packet_time", time.time()) < 0.3:
        return True
    Rwd.Stop()
    print("Arduino non risponde: mi fermo e aspetto")
    t0 = time.time()
    while time.time() - t0 < 3.0:
        time.sleep(0.1)
        if time.time() - getattr(Rwd, "_last_packet_time", 0) < 0.3:
            return True
    return False


def ScegliLatoGiro():
    # "Capire che giro fare": si costeggia la parete laterale più vicina.
    dSx, _, dDx = LaserVeri()
    lato = 1 if dSx <= dDx else -1
    print(f"Giro dell'arena: parete a {'SINISTRA' if lato > 0 else 'DESTRA'} (sx {dSx} cm, dx {dDx} cm)")
    return lato


def AvvicinatiAlMuro(lato):
    # Si mette parallelo alle pareti e, se la parete scelta è lontana, ci va vicino e si rigira.
    # Mentre va verso la parete guarda il pavimento: davanti potrebbe esserci proprio un'apertura
    # (nel simulatore il robot puntava dritto sull'uscita, non trovava il muro e usciva dall'arena alla cieca).
    # Restituisce (rotta, uscito).
    _, _, hd = Rwd.GetGyro()
    rotta = RottaParete(hd)
    GiraA(rotta)
    dSx, _, dDx = LaserVeri()
    muro = dSx if lato > 0 else dDx
    if muro > RwdConf.APERTURA_CM:
        verso_muro = (rotta - 90 * lato) % 360
        GiraA(verso_muro)
        t0 = time.time()
        while time.time() - t0 < 8.0:
            cosa, angolo = GuardaPavimento(apertura_davanti=True)
            if cosa == "nero":                # andando verso la parete ho trovato l'uscita
                EsciSullaStriscia(angolo)
                return rotta, True
            if cosa == "argento":             # davanti c'è l'ingresso: mi fermo e torno un po' indietro
                Rwd.Stop()
                print("Andando verso la parete ho trovato l'INGRESSO: torno indietro")
                Rwd.Dritto(-int(VelArena * 0.7), 0.6, heading_ref=verso_muro)
                break
            _, dFr, _ = LaserVeri()
            if dFr <= 10:                     # muso a 10 cm: spazio per girarsi senza toccare (anche i triangoli)
                break
            Rwd.Dritto(int(VelArena * 0.7), 0.1, heading_ref=verso_muro)
        Rwd.Stop()
        GiraA(rotta)
    return rotta, False


def SwitchSpento(dove):
    # [FIX 105] Lo switch è stato spento (LoP o fine prova)? Allora fermo i motori, lo scrivo e rispondo True:
    # chi mi chiama deve uscire subito. Con lo switch spento Rwd.Dritto esce senza muovere il robot (FIX 88),
    # quindi un ciclo "a tempo" fatto solo di Dritto e LaserVeri girerebbe a vuoto.
    if Rwd.GetSwitch()['sw_sof']:
        return False
    Rwd.Stop()
    print(f"Switch spento: interrompo {dove}")
    return True


def ControllaAperturaMuro(rotta, lato):
    # Il laser laterale è appena "caduto" in un'apertura.
    # 1) Continuo finché lo stesso laser rivede la parete: così so quanto è larga l'apertura.
    # 2) Torno indietro di metà del tempo: il robot è davanti al centro dell'apertura (non serve sapere
    #    la velocità, avanti e indietro vanno alla stessa velocità).
    # 3) Mi giro verso l'apertura e guardo: camera LINEA sul pavimento (striscia nera = uscita, argento =
    #    ingresso) e camera ARENA con il modello delle porte. Se non è chiaro, avanzo piano guardando il pavimento.
    # Restituisce "uscita" (ed è già uscito), "ingresso" o None (non era una porta).
    VelP = int(VelArena * 0.7)
    print("Apertura nel muro: la misuro")
    t0 = time.time()
    nell_angolo = False
    while time.time() - t0 < 3.0:
        # [FIX 105] PROGRAMMA PIANTATO CON LO SWITCH SPENTO. Rapporto di Shuri del 5/11 (V37, prova
        # stress_guasti_reali) e simulatore V31 con la V39: LoP a 417,9 s mentre il robot misurava un'apertura
        # nel giro dei muri. Con lo switch spento Dritto esce subito, nessuno aspetta: nel simulatore il tempo
        # non avanzava più e la gara restava ferma per sempre; sul robot vero il ciclo girava a vuoto per 3 s
        # e poi il robot continuava il controllo della porta (rotazioni, foto) come se avesse misurato davvero.
        # Ora con lo switch spento si esce subito, come fa già GiroDeiMuri a ogni passo.
        if SwitchSpento("la misura dell'apertura"):
            return None
        Rwd.Dritto(VelP, 0.1, heading_ref=rotta)
        dSx, dFr, dDx = LaserVeri()
        muro = dSx if lato > 0 else dDx
        if muro <= RwdConf.APERTURA_CM:
            break
        if dFr < RwdConf.ANGOLO_CM:
            nell_angolo = True                         # [FIX 70] l'apertura arriva fino all'angolo
            break
    durata = time.time() - t0
    Rwd.Stop()
    larga = durata * RwdConf.VelocitaArenaCmS        # solo per il messaggio
    if nell_angolo:
        # [FIX 70] PORTA NELL'ANGOLO. Il muro davanti ha fermato la misura: la porta finisce nell'angolo e la
        # misura è più corta del vero. Prima il robot tornava indietro di metà del tempo, si fermava troppo
        # vicino allo stipite e girandosi verso la porta ci restava incastrato (simulatore, pista lunga).
        # Ora avanza fino a PORTA_ANGOLO_CM dal muro davanti: il centro del robot è a circa 15 cm dall'angolo,
        # cioè in mezzo a una porta da 27-30 cm, e c'è ancora spazio per girarsi.
        print(f"L'apertura arriva fino all'angolo: mi metto a {RwdConf.PORTA_ANGOLO_CM} cm dal muro davanti")
        t1 = time.time()
        while time.time() - t1 < 2.0:
            if SwitchSpento("la misura dell'apertura"):      # [FIX 105]
                return None
            _, dFr, _ = LaserVeri()
            if dFr <= RwdConf.PORTA_ANGOLO_CM:
                break
            Rwd.Dritto(int(VelArena * 0.5), 0.1, heading_ref=rotta)
        Rwd.Stop()
    else:
        if durata < 0.5:
            print(f"Apertura troppo stretta (circa {larga:.0f} cm): non è una porta")
            return None
        Rwd.Dritto(-VelP, durata / 2, heading_ref=rotta)   # "torno un po' indietro": centro dell'apertura
        Rwd.Stop()
    verso_porta = (rotta - 90 * lato) % 360
    if SwitchSpento("il controllo dell'apertura"):          # [FIX 105]
        return None
    GiraA(verso_porta)
    # camera arena: attaccata alla porta la vede troppo da vicino, quindi prima mi allontano un po'
    # dalla parete (come proposto dalla squadra), faccio 3 foto (vince la maggioranza) e torno
    Rwd.Dritto(-VelP, RwdConf.INDIETRO_CAMERA_S, heading_ref=verso_porta)
    Rwd.Stop()
    time.sleep(0.3)                                    # immagini nuove a robot fermo
    voti = []
    for _ in range(3):
        tipo, conf = WebCam.TipoPorta(WebCam.CamAr.capture_array())
        if tipo:
            voti.append(tipo)
    tipo_cam = max(set(voti), key=voti.count) if voti else None
    Rwd.Dritto(VelP, RwdConf.INDIETRO_CAMERA_S, heading_ref=verso_porta)
    Rwd.Stop()
    time.sleep(0.3)
    # camera linea: la striscia è proprio davanti al muso, dove la camera arena non arriva
    cosa, angolo = GuardaPavimento(apertura_davanti=True)
    print(f"Apertura larga circa {larga:.0f} cm: camera arena dice {tipo_cam}, pavimento {cosa}")
    if cosa == "nero":
        esito = "uscita"
    elif cosa == "argento":
        esito = "ingresso"
    else:
        esito = tipo_cam
    avanzato = 0.0
    if esito is None:
        # nessuno dei due è sicuro: avanzo piano guardando il pavimento.
        # [FIX 63] max 2,5 s (prima 1 s): a ~7 cm/s in 1 s il robot faceva 7 cm e, se era lontano dal muro,
        # la striscia restava fuori dalla camera (scatola nera 23/10, secondo 356: "pavimento None")
        t1 = time.time()
        while time.time() - t1 < 2.5:
            if SwitchSpento("il controllo dell'apertura"):  # [FIX 105]
                return None
            cosa, angolo = GuardaPavimento(apertura_davanti=True)
            _, dFr, _ = LaserVeri()
            if cosa in ("nero", "argento") or dFr < 6:
                break
            Rwd.Dritto(int(VelArena * 0.5), 0.1, heading_ref=verso_porta)
        avanzato = time.time() - t1
        Rwd.Stop()
        esito = "uscita" if cosa == "nero" else "ingresso" if cosa == "argento" else None
    if esito == "uscita":
        print("E' l'USCITA: esco")
        esito_u = EsciControllando(verso_porta, RwdConf.TempoUscitaPorta, nero_gia_visto=(cosa == "nero"))
        if esito_u in ("uscita", "incerto"):
            return "uscita"
        # "ingresso": uscendo ha visto l'argento (già rientrato); [FIX 84] "bloccato": tornato dentro dallo stipite
        esito = "ingresso" if esito_u == "ingresso" else None
        avanzato = 0.0
    if avanzato > 0:
        Rwd.Dritto(-int(VelArena * 0.5), avanzato, heading_ref=verso_porta)
        Rwd.Stop()
    if esito == "ingresso":
        print("E' l'INGRESSO: riprendo il giro")
        PorteScartate.append(verso_porta)
    else:
        print("Non era una porta: riprendo il giro")
    # mi rigiro nel verso di marcia e supero l'apertura finché il laser rivede la parete
    GiraA(rotta)
    t2 = time.time()
    while time.time() - t2 < 2.5:
        if SwitchSpento("il giro dei muri"):                # [FIX 105]
            return None
        Rwd.Dritto(VelP, 0.1, heading_ref=rotta)
        dSx, dFr, dDx = LaserVeri()
        muro = dSx if lato > 0 else dDx
        if muro <= RwdConf.APERTURA_CM or dFr < RwdConf.ANGOLO_CM:
            break
    Rwd.Stop()
    return esito


_storico_moto = []          # [FIX 55] (istante, immagine arena piccola in grigi, rotta)


def RobotFermo():
    # [FIX 55] Il robot sta davvero avanzando? Con i soli 3 laser non sempre si capisce: se uno spigolo tocca
    # uno stipite che i laser non vedono, le letture restano uguali e il robot spinge per sempre (simulatore,
    # uscita vicino a un angolo). Si confronta l'immagine della camera arena con quella di 1,5 s prima:
    # se è quasi uguale e la rotta non è cambiata, il robot è fermo.
    import numpy as np                     # RwdFoto.py non lo importava in cima
    try:
        img = WebCam.CamAr.capture_array()
        if img.ndim == 3 and img.shape[2] == 4:
            img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
        g = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (32, 24), interpolation=cv2.INTER_AREA).astype(np.int16)
    except Exception:
        return False
    _, _, hd = Rwd.GetGyro()
    _, dFr, _ = LaserVeri()
    t = time.time()
    _storico_moto.append((t, g, hd, dFr))
    while _storico_moto and t - _storico_moto[0][0] > 2.0:
        _storico_moto.pop(0)
    vecchi = [s for s in _storico_moto if t - s[0] >= 1.5]
    if not vecchi:
        return False
    if abs(angle_difference(hd, vecchi[-1][2])) >= 3:
        return False                                   # sto girando: non sono fermo
    # [FIX 63] col nuovo giro dei muri il robot ruota a destra e a sinistra di qualche grado: se negli
    # ultimi 2 s la direzione è cambiata di 3 gradi o più non è incastrato (prima: falso "Non avanzo" e il
    # robot si staccava dal muro passando davanti all'uscita senza vederla, simulatore pista lunga)
    if max(abs(angle_difference(hd, s[2])) for s in _storico_moto) >= 3:
        return False
    recenti = [s[3] for s in _storico_moto]
    if max(recenti) < 120:
        # il laser frontale vede qualcosa: se avanzo la distanza deve diminuire
        return max(recenti) - min(recenti) < 1.5
    # davanti è tutto libero (per esempio una porta): decide l'immagine della camera arena
    diff = float(np.mean(np.abs(g - vecchi[-1][1])))
    return diff < RwdConf.FERMO_SOGLIA


# ===========================================================================================
#   [FIX 63] SEGUIRE IL MURO A DISTANZA COSTANTE
# ===========================================================================================
# Scatola nera del 23/10: nel giro dei muri il robot doveva stare a 5 cm, invece stava a 10-30 cm e si
# allontanava sempre di più lungo ogni parete. Due motivi:
#  1) la correzione era "piega la rotta di al massimo 20 gradi" e poi Dritto(0,1 s): con i servo a rotazione
#     continua una correzione di sterzo sotto ~40 NON fa girare il robot (misurato sui dati: a velocità 47
#     con sterzo tra -50 e +50 il robot gira di 0-5 gradi al secondo). Girava solo grazie a un errore della
#     derivata in Dritto (vedi FIX 64), un colpetto ogni 0,1 s: troppo poco;
#  2) la direzione dei muri veniva solo dalla direzione d'ingresso (RottaArena): se è sbagliata di qualche
#     grado il robot va "parallelo" a un muro che non c'è.
# Ora, a ogni passo:
#  - distanza vera dal muro = lettura del laser laterale x coseno dell'angolo col muro;
#  - errore = distanza - LATO_MURO_CM; angolo voluto verso il muro = PARETE_KP x errore (max 25 gradi);
#  - se il robot è storto più di PARETE_ERR_RUOTA gradi si raddrizza RUOTANDO SUL POSTO (RuotaVerso),
#    poi avanza dritto PARETE_PASSO_S secondi;
#  - [PARETE_STIMA] mentre avanza confronta come cambia davvero la distanza con come dovrebbe cambiare se il
#    muro fosse nella direzione stimata: la differenza dice di quanti gradi è sbagliata la direzione del muro
#    e la corregge un po' alla volta (la correzione vale anche per i muri successivi).

def NuovaParete(rotta, prima=None):
    # Stato del controllo per un tratto di parete. "corr" = correzione (gradi) della direzione dei muri
    # imparata finora: si porta dietro da un muro all'altro.
    return {"rotta": rotta % 360, "corr": prima["corr"] if prima else 0.0,
            "s": 0.0, "t": None, "prec": None, "res": 0.0, "ds": 0.0, "letture": [], "voluta": None}


def AsseParete(st):
    # direzione stimata del muro che sto seguendo
    return (st["rotta"] + st["corr"]) % 360


def SeguiParete(lato, muro, st, davanti=None):
    # Un passo del giro dei muri (circa PARETE_PASSO_S secondi). lato = +1 muro a sinistra, -1 a destra.
    # [FIX 94] davanti = laser frontale filtrato: serve ad anticipare gli angoli e i triangoli
    VelP = int(VelArena * 0.7)
    _, _, hd = Rwd.GetGyro()
    asse = AsseParete(st)
    alfa = -lato * angle_difference(hd, asse)          # gradi: + = muso verso il muro, - = via dal muro
    # mediana delle ultime 3 letture: un riflesso o una lettura storta non fanno sterzare il robot
    st["letture"] = (st["letture"] + [muro])[-3:]
    muro = sorted(st["letture"])[len(st["letture"]) // 2]
    adesso = time.time()
    if st["t"] is not None:
        st["s"] += RwdConf.VelocitaArenaCmS * min(0.5, adesso - st["t"])   # cm percorsi (stima)
    st["t"] = adesso
    dist = muro * math.cos(math.radians(alfa))          # distanza perpendicolare dal muro
    # --- stima della direzione vera del muro
    if getattr(RwdConf, "PARETE_STIMA", False):
        # si usa solo quando il robot sta già seguendo bene il muro (entro 5 cm dalla distanza voluta) e dopo
        # i primi 10 cm del tratto: vicino agli angoli il laser vede spesso il triangolo, non il muro
        vicino = abs(dist - RwdConf.LATO_MURO_CM) < 5 and st["s"] > 10
        # [FIX 94] mentre anticipa un angolo il robot si allontana apposta dal muro e il laser laterale vede spesso il
        # triangolo: niente stima (nel simulatore la "correzione" arrivava a +20 gradi e il robot si incastrava)
        if davanti is not None and 0 < davanti < RwdConf.PARETE_ANTICIPO_CM:
            vicino = False
        if st["prec"] is not None and vicino:
            s0, d0, a0 = st["prec"]
            ds, dd = st["s"] - s0, dist - d0
            if 0 < ds < 5 and abs(dd) < 3:              # niente salti (pallina, apertura)
                # se il muro fosse proprio in direzione "asse", avanzando di ds la distanza cambierebbe
                # di -sin(alfa) x ds. Quello che avanza è l'errore di direzione.
                st["res"] += dd + math.sin(math.radians(a0)) * ds
                st["ds"] += ds
        st["prec"] = (st["s"], dist, alfa) if vicino else None
        if st["ds"] >= 15:
            eps = -math.degrees(st["res"] / st["ds"])   # gradi in più verso il muro, rispetto alla stima
            passo = max(-5.0, min(5.0, 0.5 * lato * eps))   # al massimo 5 gradi alla volta
            lim = RwdConf.PARETE_STIMA_MAX
            st["corr"] = max(-lim, min(lim, st["corr"] + passo))
            if abs(passo) >= 2:
                print(f"Muro: direzione corretta di {passo:+.0f} gradi (totale {st['corr']:+.0f})")
            st["res"], st["ds"] = 0.0, 0.0
            asse = AsseParete(st)
            alfa = -lato * angle_difference(hd, asse)
    # [FIX 94] ANTICIPO DELLE SVOLTE. Quando il laser frontale comincia a leggere poco (angolo, triangolo nell'angolo,
    # pallina contro il muro) il robot comincia ad ALLONTANARSI dal muro mentre avanza: la distanza voluta passa
    # da LATO_MURO_CM a LATO_MURO_CM + PARETE_ANTICIPO_LATO tra PARETE_ANTICIPO_CM e ANGOLO_CM. Così quando gira
    # di 90 gradi all'angolo ha spazio: ruotando sul posto il retro del robot va verso il muro (scatola nera 05/11:
    # "Non avanzo" a 215 e 235 s, rotazioni bloccate a 247 e 250 s). Non serve sapere dove sono i triangoli: il
    # laser frontale vede sia il muro sia il lato lungo del triangolo.
    lato_voluto = RwdConf.LATO_MURO_CM
    if davanti is not None and 0 < davanti < RwdConf.PARETE_ANTICIPO_CM:
        f = min(1.0, (RwdConf.PARETE_ANTICIPO_CM - davanti) / float(RwdConf.PARETE_ANTICIPO_CM - RwdConf.ANGOLO_CM))
        lato_voluto += RwdConf.PARETE_ANTICIPO_LATO * f
        if f >= 0.3 and not st.get("anticipo_detto"):
            print(f"Muro davanti a {davanti} cm: anticipo la svolta, mi stacco dalla parete fino a {lato_voluto:.0f} cm")
            st["anticipo_detto"] = True
    # --- angolo voluto rispetto al muro
    if muro > 60:
        alfa_voluto = 0.0                               # il laser non vede il muro: tengo la direzione
    else:
        errore = dist - lato_voluto
        amax = RwdConf.PARETE_ANGOLO_MAX
        alfa_voluto = max(-amax, min(amax, RwdConf.PARETE_KP * errore))
    voluta = (asse - lato * alfa_voluto) % 360
    # la direzione voluta cambia al massimo di PARETE_VOLUTA_PASSO gradi per passo (prima 8): vicino a superfici
    # storte (il lato lungo di un triangolo) il laser cambia molto appena il robot ruota e il robot "ballava" a
    # destra e a sinistra senza avanzare (simulatore)
    lim = RwdConf.PARETE_VOLUTA_PASSO
    if st["voluta"] is not None:
        voluta = (st["voluta"] + max(-lim, min(lim, angle_difference(voluta, st["voluta"])))) % 360
    st["voluta"] = voluta
    passo = RwdConf.PARETE_PASSO_S
    if abs(angle_difference(voluta, hd)) > RwdConf.PARETE_ERR_RUOTA:
        # [FIX 94] tolleranza più larga e meno tempo: nella scatola nera del 05/11 il robot passava più tempo a
        # ruotare di 2-3 gradi che ad avanzare (46 cm in 15 s lungo una parete)
        esito = Rwd.RuotaVerso(voluta, tolleranza=RwdConf.PARETE_TOLL_RUOTA, timeout=1.0)
        if esito == "bloccato":
            # [FIX 94] uno spigolo tocca (di solito il retro contro il muro): prima riprovava a ruotare per 40 s
            # (simulatore). Arretro un poco senza ruotare e al prossimo passo riprovo.
            print("Muro: rotazione bloccata, arretro un poco")
            Rwd.Dritto(-VelP, 0.4, heading_ref=hd, ruota=False)
            Rwd.Stop()
        st["t"] = time.time()                           # mentre ruota non avanza
        st["prec"] = None                               # e il laser laterale cambia per la rotazione
        passo = max(passo, 0.3)                         # dopo una rotazione avanzo un po' di più
    Rwd.Sterzo(VelP, 0)
    time.sleep(passo)


def GiroDeiMuri(lato, rotta):
    # Costeggia le pareti tenendo il fianco a LATO_MURO_CM. Agli angoli (o davanti a un triangolo) gira di
    # 90 gradi. Quando il laser laterale salta da "parete vicina" a "lontano" controlla l'apertura.
    # Restituisce True se è uscito.
    VelP = int(VelArena * 0.7)
    letture = []               # ultime distanze laterali (per riconoscere il SALTO di un'apertura)
    agganciato = 0             # da quanti passi sto seguendo la parete
    _storico_moto.clear()
    nuovo = getattr(RwdConf, "PARETE_KP", 0) > 0        # [FIX 63] controllo nuovo della distanza
    st = NuovaParete(rotta)
    appena_girato = False      # [FIX 63] subito dopo un angolo: l'apertura potrebbe essere proprio lì
    fermi = 0                  # [FIX 63] quante volte di fila "Non avanzo" sullo stesso muro
    storia_fr = []             # [FIX 140] (istante, laser davanti) degli ultimi secondi
    t0 = time.time()
    while time.time() - t0 < RwdConf.TEMPO_MAX_MURI:
        if not Rwd.GetSensori()['switch'][1]:
            Rwd.Stop()
            return False
        if not ArduinoVivo():
            return False
        dSx, dFr, dDx = LaserVeri()
        muro = dSx if lato > 0 else dDx
        # la striscia nera sotto il muso vale sempre come uscita
        cosa, angolo = GuardaPavimento(apertura_davanti=False)
        if cosa == "nero" and time.time() < NeroScartatoFino:
            cosa = None                                 # [FIX 104] appena scartata (muro davanti)
        if cosa == "nero":
            if nuovo and abs(angolo) < 30:
                lett = st["letture"] or [muro]
                muro_medio = sorted(lett)[len(lett) // 2]
                if EsciDallaPortaDavanti(lato, AsseParete(st), muro_medio):     # [FIX 69]
                    return True
                letture, agganciato = [], 0
                st["prec"], st["t"] = None, None
                continue
            if EsciSullaStriscia(angolo):               # [FIX 104] prima "uscito" anche quando non era uscito
                return True
            letture, agganciato = [], 0
            st["prec"], st["t"] = None, None
            continue
        # [FIX 140] MURO DAVANTI MA NON MI AVVICINO. Scatola nera 23/11 12:45 (V57), 308-368 s: lungo la parete di destra
        # il laser davanti leggeva 23-35 cm, il robot si staccava dal muro (anticipo, FIX 94) e tornava, la rotta oscillava
        # tra 29 e 46 gradi per 60 s: la svolta di 90 gradi parte solo sotto ANGOLO_CM (8 cm) e non ci arrivava mai. Ora se
        # il laser davanti è sotto PARETE_STALLO_CM e in PARETE_STALLO_S non scende di almeno 2 cm, è un angolo: giro.
        storia_fr.append((time.time(), dFr))
        storia_fr[:] = [x for x in storia_fr if time.time() - x[0] <= getattr(RwdConf, "PARETE_STALLO_S", 4.0)]
        if (getattr(RwdConf, "PARETE_ANGOLO_STALLO", True) and dFr >= RwdConf.ANGOLO_CM and len(storia_fr) >= 4
                and storia_fr[-1][0] - storia_fr[0][0] >= 0.75 * getattr(RwdConf, "PARETE_STALLO_S", 4.0)):
            meta = len(storia_fr) // 2
            prima = min(x[1] for x in storia_fr[:meta])
            dopo = min(x[1] for x in storia_fr[meta:])
            if dopo < getattr(RwdConf, "PARETE_STALLO_CM", 35) and prima - dopo < 2:
                print(f"Muro davanti a {dopo} cm e da {getattr(RwdConf, 'PARETE_STALLO_S', 4.0):.0f} s non mi avvicino: "
                      f"è un angolo, giro adesso")
                dFr = 0                                  # come un angolo vero: la svolta qui sotto
                storia_fr.clear()
        # angolo o triangolo davanti: giro di 90 gradi dalla parte opposta alla parete
        if dFr < RwdConf.ANGOLO_CM:
            Rwd.Stop()
            rotta = (rotta + 90 * lato) % 360
            st = NuovaParete(rotta, st)                 # [FIX 63] la correzione imparata resta
            GiraA(AsseParete(st) if nuovo else rotta)
            letture, agganciato = [], 0
            _storico_moto.clear()
            appena_girato = nuovo
            fermi = 0
            continue
        # [FIX 63] PORTA SUBITO DOPO L'ANGOLO. Nell'arena della scuola l'uscita comincia a pochi cm
        # dall'angolo: dopo la svolta il laser laterale guarda già dentro la porta, non c'è nessun "salto"
        # da vicino a lontano e il robot ci passava davanti senza controllarla (simulatore, arena_parete).
        if appena_girato:
            if muro > 50:
                print("Dopo l'angolo il laser laterale vede lontano: forse una porta proprio qui")
                appena_girato = False
                esito = ControllaAperturaMuro(AsseParete(st), lato)
                if esito == "uscita":
                    return True
                letture, agganciato = [], 5
                st["prec"], st["t"] = None, None
                continue
            if muro <= RwdConf.APERTURA_CM:
                appena_girato = False
        # [FIX 65] il pavimento dell'arena è piano: se il giroscopio vede il robot inclinato, sta salendo su
        # qualcosa (una pallina rimasta, il bordo di un triangolo). Arretro un po'.
        pitch, roll, _ = Rwd.GetGyro()
        if nuovo and max(abs(pitch), abs(roll)) > getattr(RwdConf, "PARETE_MAX_INCLINAZIONE", 99):
            Rwd.Stop()
            print(f"Giroscopio: robot inclinato (pitch {pitch}, roll {roll}), sto salendo su qualcosa. Arretro")
            Rwd.Dritto(-VelP, 0.6, heading_ref=AsseParete(st))
            Rwd.Stop()
            letture = []
            continue
        # [FIX 55] non avanzo: uno spigolo tocca qualcosa che i laser non vedono
        if nuovo and dFr < 20 and RobotFermo():
            # [FIX 70] non avanzo e il muro (o un triangolo) è vicino davanti: è un angolo, anche se il laser
            # frontale legge ancora più di ANGOLO_CM (lo spigolo del robot tocca il lato lungo del triangolo
            # prima che il laser lo veda vicino: simulatore, pista lunga). Arretro e giro come in un angolo.
            print("Non avanzo e davanti è vicino: è un angolo, arretro e giro")
            Rwd.Stop()
            Rwd.Dritto(-VelP, 0.5, heading_ref=AsseParete(st))
            Rwd.Stop()
            rotta = (rotta + 90 * lato) % 360
            st = NuovaParete(rotta, st)
            GiraA(AsseParete(st))
            letture, agganciato, fermi = [], 0, 0
            _storico_moto.clear()
            appena_girato = True
            continue
        if RobotFermo() and nuovo and fermi < 2:
            # [FIX 63] prime volte: arretro, mi giro di 20 gradi via dal muro, avanzo un po' e continuo a
            # seguire il muro (prima si staccava e andava dritto fino al muro davanti senza seguire la parete:
            # se l'uscita era lì in mezzo non la vedeva)
            fermi += 1
            Rwd.Stop()
            print("Non avanzo: forse uno spigolo contro uno stipite. Arretro e riprovo un po' più staccato")
            asse = AsseParete(st)
            Rwd.Dritto(-VelP, 0.5, heading_ref=asse)
            Rwd.RuotaVerso((asse + lato * 20) % 360, tolleranza=3, timeout=1.5)
            Rwd.Dritto(VelP, 0.5, heading_ref=(asse + lato * 20) % 360)
            Rwd.Stop()
            _storico_moto.clear()
            st["prec"], st["t"], st["voluta"] = None, None, None
            continue
        if RobotFermo():
            fermi = 0
            Rwd.Stop()
            print("Non avanzo: forse uno spigolo contro uno stipite. Arretro")
            if nuovo:
                rotta_n = rotta                         # [FIX 63] da qui uso la direzione corretta del muro
                rotta = AsseParete(st)
            Rwd.Dritto(-VelP, 0.5, heading_ref=rotta)
            Rwd.Stop()
            _, dFr, _ = LaserVeri()
            if dFr >= 60:
                # davanti è libero: probabilmente c'è un'apertura vicino all'angolo. Mi stacco dalla parete
                # di qualche centimetro e riprovo guardando il pavimento.
                print("Davanti è libero: mi stacco dalla parete e riprovo guardando il pavimento")
                fuori = (rotta + 90 * lato) % 360
                GiraA(fuori)
                Rwd.Dritto(VelP, 0.5, heading_ref=fuori)
                GiraA(rotta)
                t1 = time.time()
                ingresso = False
                while time.time() - t1 < 8.0:              # fino al muro davanti (o alla striscia)
                    cosa, angolo = GuardaPavimento(apertura_davanti=True)
                    if cosa == "nero":
                        EsciSullaStriscia(angolo)
                        return True
                    if cosa == "argento":
                        ingresso = True
                        break
                    _, dFr, _ = LaserVeri()
                    if dFr < RwdConf.ANGOLO_CM:
                        break
                    Rwd.Dritto(VelP, 0.1, heading_ref=rotta)
                Rwd.Stop()
                if ingresso:
                    print("Era l'INGRESSO: torno indietro e continuo il giro")
                    Rwd.Dritto(-VelP, 0.8, heading_ref=rotta)
                    Rwd.Stop()
            # in ogni caso proseguo come dopo un angolo
            if nuovo:
                rotta = (rotta_n + 90 * lato) % 360
                st = NuovaParete(rotta, st)
                GiraA(AsseParete(st))
            else:
                rotta = (rotta + 90 * lato) % 360
                GiraA(rotta)
            letture, agganciato = [], 0
            _storico_moto.clear()
            continue
        # apertura: il laser laterale SALTA da vicino a lontano mentre seguivo la parete
        # [FIX 55] basta che poco prima la parete fosse entro 20 cm (prima servivano 5 passi "agganciato":
        # avvicinandosi in diagonale il robot passava davanti all'uscita senza considerarla)
        if muro > RwdConf.APERTURA_CM and letture and min(letture[-3:]) <= 20 and muro - min(letture[-3:]) > 8:
            esito = ControllaAperturaMuro(AsseParete(st) if nuovo else rotta, lato)
            if esito == "uscita":
                return True
            letture, agganciato = [], 5
            st["prec"], st["t"] = None, None
            continue
        if muro <= RwdConf.APERTURA_CM:
            agganciato += 1
        letture = (letture + [muro])[-5:]
        if nuovo:
            SeguiParete(lato, muro, st, Rwd.FrontaleFiltrato())   # [FIX 63] [FIX 94]
            continue
        # (V24) seguo la parete: se sono lontano correggo verso di lei (al massimo 20 gradi), se troppo vicino mi allontano
        corr = max(-20.0, min(20.0, (muro - RwdConf.LATO_MURO_CM) * 2.0))
        Rwd.Dritto(VelP, 0.1, heading_ref=(rotta - lato * corr) % 360)
    Rwd.Stop()
    print("Giro delle pareti: uscita non trovata nel tempo massimo")
    return False


def EsciDallaPortaDavanti(lato, asse, muro):
    # [FIX 69] Seguendo il muro il robot trova la striscia NERA sotto il muso: l'uscita è nel muro DAVANTI.
    # Nell'arena della scuola l'uscita comincia a pochi cm dall'angolo: tenendo il fianco a 6,5 cm dal muro
    # il robot sfiorava lo spigolo della porta e si incastrava (simulatore, arena_parete). Se invece la porta
    # comincia proprio nell'angolo, staccarsi troppo fa toccare l'altro stipite (simulatore, pista lunga).
    # Prima di uscire mi porto con il fianco a PORTA_LATO_CM dal muro che seguivo (laser laterale "muro"):
    # così il robot (largo 15,6 cm) passa in una porta da 27 cm che comincia tra 0 e circa 8 cm dall'angolo.
    # Se serve mi sposto di lato (arretro, ruoto di 35 gradi, avanzo, mi raddrizzo), poi esco dritto lungo la
    # direzione del muro, non lungo la striscia vista storta dalla camera.
    # Restituisce True se è uscito, False se uscendo ha visto l'argento (era l'ingresso, già rientrato).
    VelP = int(VelArena * 0.7)
    stacco = max(-3.0, min(6.0, getattr(RwdConf, "PORTA_LATO_CM", 9.5) - muro))
    print(f"Striscia NERA davanti mentre seguo il muro: è l'USCITA. Fianco a {muro:.0f} cm dal muro, "
          f"mi sposto di {stacco:+.0f} cm ed esco dritto")
    Rwd.Stop()
    if abs(stacco) >= 1.5:
        Rwd.Dritto(-VelP, 0.6, heading_ref=asse)
        verso = 1 if stacco > 0 else -1               # +1 = verso l'interno dell'arena
        via = (asse + lato * verso * 35) % 360
        Rwd.RuotaVerso(via, tolleranza=2, timeout=2.0)
        Rwd.Dritto(VelP, abs(stacco) / math.sin(math.radians(35)) / RwdConf.VelocitaArenaCmS, heading_ref=via)
    Rwd.RuotaVerso(asse, tolleranza=2, timeout=2.0)
    Rwd.Stop()
    # [FIX 104] LA PORTA COMINCIA PIU' IN LA'. Scatola nera 06/11 ore 10:48 (V38), 238 s: striscia nera davanti mentre
    # seguiva il muro, ma il laser davanti misurava 13-14 cm: era il muro accanto alla porta (la porta comincia a
    # qualche cm dall'angolo). Il robot ha spinto contro il muro per 5 tentativi (laser a 4 cm), poi ha rifatto tutto il
    # giro: uscito solo a 349 s, quasi 2 minuti dopo. Ora, se davanti c'è muro, cerca l'apertura spostandosi a piccoli
    # passi verso l'INTERNO dell'arena (dall'altra parte c'è il muro che seguiva).
    arretrato, trovata, _ = CercaApertura(asse, lato, getattr(RwdConf, "USCITA_LIBERO_CM", 30), "Uscita",
                                          " (verso l'interno dell'arena)", un_lato=True)
    if not trovata:
        ScartaNero("striscia nera ma davanti c'è muro: non è la porta, continuo il giro dei muri")
        return False
    print("Esco dalla porta")
    return EsciControllando(asse, RwdConf.TempoUscitaPorta + 0.6 + arretrato / RwdConf.VelocitaArenaCmS,
                            nero_gia_visto=True) not in ("ingresso", "bloccato")   # [FIX 84]


def ConfermaUscitaVisibile(porte, hd, viste):
    # [FIX 182] V33, seme 2009, 394–441 s. Due immagini da fermo, porta centrale,
    # nessuna sovrapposizione con ingressi o porte scartate. Il pavimento resta decisivo.
    minimo = getattr(RwdConf, "USCITA_CONFERMA_MIN", 0.75)
    limite = getattr(RwdConf, "USCITA_CONFERMA_PX", 60)
    toll = getattr(RwdConf, "USCITA_GUARDA_STESSA_GRADI", 10)

    def candidate(foto, rotta):
        return [(rotta + (cx - 112) * RwdConf.GradiPerPixelArena) % 360
                for cls, conf, cx, _, _ in foto
                if cls == 0 and conf >= minimo and abs(cx - 112) <= limite]

    prime = candidate(porte, hd)
    if not prime or SwitchSpento("la conferma della porta"):
        return None
    time.sleep(0.15)
    _, _, hd2 = Rwd.GetGyro()
    seconde = WebCam.PorteViste(WebCam.CamAr.capture_array())
    viste.extend(((hd2 + (cx - 112) * RwdConf.GradiPerPixelArena) % 360, cls, area)
                 for cls, _, cx, _, area in seconde)
    for r in candidate(seconde, hd2):
        if (any(abs(angle_difference(r, p)) < toll for p in prime)
                and all(abs(angle_difference(r, p)) > toll for p, c, _ in viste if c == 1)
                and all(abs(angle_difference(r, p)) > 12 for p in PorteScartate)):
            return r
    return None


def UscitaConLaCamera():
    # [FIX 155] PRIMA SI GUARDA, POI I MURI. Scatole nere 01/12 (V63): il giro dei muri ha impiegato 73 s (11:24) e 165 s
    # (11:35, senza trovarla: ingresso e uscita sullo stesso muro, divisi da un solo pannello; passato l'ingresso, il
    # robot ha saltato l'uscita lì accanto). Alle 11:35 la camera dell'arena ha trovato una porta in 4 s. Il prof: "non
    # so se proseguire su questa strategia del controllare i bordi e poi guardare con la videocamera".
    # Ora il robot gira sul posto (passi di USCITA_GUARDA_PASSO gradi) e con il modello Exit3 (0 = uscita, 1 = ingresso)
    # si segna in che direzione vede l'USCITA; poi ci va guardando il pavimento: striscia NERA = esce (EsciSullaStriscia),
    # ARGENTO = era l'ingresso, torna indietro. Se non vede l'uscita, o non ci arriva, il giro dei muri come prima.
    # Restituisce True se è uscito.
    if getattr(WebCam, "CameraArenaFerma", [0])[0]:
        print("Uscita: la camera arena è ferma (FIX 158): cerco l'uscita lungo i muri")
        return False
    passo = getattr(RwdConf, "USCITA_GUARDA_PASSO", 30)
    _, _, h0 = Rwd.GetGyro()
    viste = []                                        # (rotta, classe, area)
    for k in range(int(360 / passo)):
        if not Rwd.GetSensori()['switch'][1]:
            return False
        if getattr(WebCam, "CameraArenaFerma", [0])[0]:      # [FIX 158] si è fermata adesso: inutile girare ancora
            print("Uscita: la camera arena è ferma (FIX 158): cerco l'uscita lungo i muri")
            return False
        Rwd.RuotaVerso((h0 + k * passo) % 360, tolleranza=4, timeout=2.0)
        Rwd.Stop()
        time.sleep(0.15)
        _, _, hd = Rwd.GetGyro()
        porte = WebCam.PorteViste(WebCam.CamAr.capture_array())
        for cls, conf, cx, cy, area in porte:
            viste.append(((hd + (cx - 112) * RwdConf.GradiPerPixelArena) % 360, cls, area))
        if getattr(RwdConf, "USCITA_CONFERMA_RAPIDA", False):  # [FIX 182]
            confermata = ConfermaUscitaVisibile(porte, hd, viste)
            if SwitchSpento("la ricerca della porta") or getattr(WebCam, "CameraArenaFerma", [0])[0]:
                return False
            if confermata is not None:
                print(f"Uscita: due immagini concordi verso {confermata:.0f} gradi, verifico il pavimento")
                # Dopo un ingresso scartato la posa è cambiata. Si prosegue lungo i muri.
                return VaiAllUscitaVista(confermata) == "uscito"
    ingressi = [r for r, c, _ in viste if c == 1]
    uscite = [(a, r) for r, c, a in viste if c == 0
              and all(abs(angle_difference(r, ri)) > getattr(RwdConf, "USCITA_GUARDA_STESSA_GRADI", 10) for ri in ingressi)
              and all(abs(angle_difference(r, rs)) > 12 for rs in PorteScartate)]
    if not uscite:
        print(f"Uscita: con la camera non vedo l'uscita ({len(ingressi)} volte l'ingresso): la cerco lungo i muri")
        return False
    uscite.sort(reverse=True)                         # la più grande (la più vicina) per prima
    testo_ing = f", l'ingresso verso {ingressi[0]:.0f}" if ingressi else ""
    provate = []
    for area, rotta in uscite:
        if len(provate) >= getattr(RwdConf, "USCITA_GUARDA_TENTATIVI", 2):
            break
        if any(abs(angle_difference(rotta, r)) < 12 for r in provate + PorteScartate):
            continue                                  # la stessa porta di prima (o un ingresso già riconosciuto)
        provate.append(rotta)
        print(f"Uscita: con la camera vedo l'USCITA verso {rotta:.0f} gradi{testo_ing}: ci vado guardando il pavimento")
        esito = VaiAllUscitaVista(rotta)
        if esito == "argento":
            continue                                  # era l'ingresso: provo l'altra porta vista
        return esito == "uscito"
    print("Uscita: con la camera non ho trovato l'uscita: la cerco lungo i muri")
    return False


def VaiAllUscitaVista(rotta):
    # [FIX 155] Va verso la porta vista dalla camera arena guardando il pavimento con la camera linea.
    # Restituisce "uscito", "argento" (era l'ingresso: tornato indietro) o "no" (muro, tempo finito, switch spento).
    Rwd.RuotaVerso(rotta, tolleranza=3, timeout=3.0)
    Rwd.Stop()
    t0 = t_mira = time.time()
    VelP = int(VelArena * 0.7)
    storia_fr = []                                    # (istante, i tre laser): se non cambiano, sono incastrato
    while time.time() - t0 < getattr(RwdConf, "USCITA_GUARDA_MAX_S", 20):
        if not Rwd.GetSensori()['switch'][1] or getattr(WebCam, "CameraArenaFerma", [0])[0]:   # [FIX 158]
            return "no"
        cosa, angolo = GuardaPavimento(apertura_davanti=True)
        if cosa == "nero" and time.time() >= NeroScartatoFino:
            Rwd.Stop()
            return "uscito" if EsciSullaStriscia(angolo) else "no"
        if cosa == "argento":
            fatto = time.time() - t0
            Rwd.Stop()
            print("Uscita: sotto il muso c'è l'ARGENTO: questa porta è l'INGRESSO, torno indietro")
            PorteScartate.append(rotta)
            Rwd.Dritto(-VelP, min(fatto, 2.0) + 0.3, heading_ref=rotta)
            Rwd.Stop()
            return "argento"
        sx, fr, dx = LaserVeri()
        storia_fr.append((time.time(), (sx, fr, dx)))
        vecchie = [d for t, d in storia_fr if time.time() - t >= 3.0]
        if vecchie and all(abs(min(a, 150) - min(b, 150)) < 3 for a, b in zip(vecchie[-1], (sx, fr, dx))):
            # nel simulatore (rcj2026): fianco contro lo stipite entrando di sbieco nella porta, laser fermi per 19 s
            Rwd.Stop()
            print(f"Uscita: da 3 s i laser restano uguali ({sx:.0f}/{fr:.0f}/{dx:.0f} cm): non avanzo (tocco qualcosa), "
                  "cerco lungo i muri")
            Rwd.Dritto(-VelP, 0.5, heading_ref=rotta)
            Rwd.Stop()
            return "no"
        if fr < 10:
            Rwd.Stop()
            print("Uscita: davanti c'è il muro e nessuna striscia: cerco lungo i muri da qui")
            Rwd.Dritto(-VelP, 0.5, heading_ref=rotta)
            Rwd.Stop()
            return "no"
        if time.time() - t_mira > 0.6:                # ogni tanto ricorreggo la direzione con la camera
            t_mira = time.time()
            _, _, hd = Rwd.GetGyro()
            vicine = [(a, (hd + (cx - 112) * RwdConf.GradiPerPixelArena) % 360)
                      for c, _, cx, _, a in WebCam.PorteViste(WebCam.CamAr.capture_array()) if c == 0]
            vicine = [(a, r) for a, r in vicine if abs(angle_difference(r, rotta)) < 25]
            if vicine:
                rotta = max(vicine)[1]
        Rwd.Dritto(VelP, 0.1, heading_ref=rotta)
    Rwd.Stop()
    print("Uscita: verso l'uscita vista non trovo la striscia nera")
    return "no"


def TrovaUscitaArena():
    # Chiamata dal programma principale dopo le palline. Cerca l'uscita con TrovaUscitaIA (camera
    # dell'arena, poi giro dei muri). In ogni modo in cui esce, ora esce con EsciControllando, che guarda
    # il pavimento a ogni passo: striscia ARGENTO = è l'ingresso, torna dentro e la ricerca continua;
    # striscia NERA = uscita confermata. Fuori controlla di ritrovare la linea nera.
    if getattr(RwdConf, "USCITA_MODO", "camera") == "muri":
        # [FIX 53] metodo della squadra: costeggiare le pareti; se non trova l'uscita, metodo di prima
        Rwd.GetOnLed1()
        Rwd.GetOnLed2()
        lato = ScegliLatoGiro()
        uscito = False
        if getattr(RwdConf, "USCITA_GUARDA_PRIMA", True):
            uscito = UscitaConLaCamera()              # [FIX 155]
        if not uscito and Rwd.GetSensori()['switch'][1]:
            rotta, uscito = AvvicinatiAlMuro(lato)
            if not uscito:
                uscito = GiroDeiMuri(lato, rotta)
        if not uscito and Rwd.GetSensori()['switch'][1]:
            print("Passo alla ricerca dell'uscita con la camera")
            TrovaUscitaIA(0)
        Rwd.GetOffLed1()
        Rwd.GetOffLed2()
    else:
        TrovaUscitaIA(0)
    if not Rwd.GetSensori()['switch'][1]:
        return False
    global UscitaArenaFatta
    UscitaArenaFatta = True                           # [FIX 66]
    if LineaFuori():
        print("Uscita confermata: ritrovata la linea nera fuori dall'arena")
    else:
        print("Uscito, ma la linea non si vede ancora: la cerca il seguilinea")
    return True


def LineaFuori():
    # [FIX 46] Fuori dall'arena c'è la linea nera: una macchia nera grande che NON sia la striscia d'uscita.
    for _ in range(5):
        img = Immagine
        if img is not None:
            if WebCam.StrisciaNera(img) is None:
                trovata, _, _, _ = WebCam.CercaBlocchiCol(img, "nero", WebCam.AreaSigBk)
                if trovata:
                    return True
        time.sleep(0.1)
    return False


def SquadraSullUscita(rotta):
    # [FIX 84] DRITTI E IN MEZZO ALLA PORTA D'USCITA, USANDO LA STRISCIA NERA (non il giroscopio).
    # Shuri, prova "giroscopio disturbato di 15 gradi", secondo 345: girandosi verso la porta il robot si fidava
    # del giroscopio, è arrivato storto di 4-5 gradi e spostato di 9 cm, lo spigolo ha preso lo stipite e per
    # 100 s ha spinto contro la porta ("Alto" ripetuto): LoP nella zona. La striscia nera dell'uscita è lunga
    # quanto la porta e sta proprio sulla soglia: la sua INCLINAZIONE nell'immagine dice di quanto il robot è
    # storto, la sua ESTREMITÀ (se si vede) dice dov'è lo stipite. Come il FIX 71 per l'ingresso.
    # Restituisce la nuova rotta (quella da tenere uscendo).
    img = FotogrammaNuovo()
    geo = WebCam.GeometriaStrisciaNera(img)
    if geo is None:
        return rotta
    angolo = geo[0]
    if angolo is not None and RwdConf.USCITA_SQUADRA_GRADI <= abs(angolo) <= 30:
        print(f"Uscita: la striscia nera è inclinata di {angolo:+.0f} gradi, mi raddrizzo")
        _, _, hd = Rwd.GetGyro()
        Rwd.RuotaVerso((hd + angolo) % 360, tolleranza=1.5, timeout=3.0)
        Rwd.Stop()
        _, _, rotta = Rwd.GetGyro()
        img = FotogrammaNuovo()
        geo = WebCam.GeometriaStrisciaNera(img)
        if geo is None:
            return rotta
    _, (u0, v0), (u1, v1), W, H = geo
    meta = RwdConf.INGRESSO_STRISCIA_CM / 2           # la striscia d'uscita è lunga come quella d'ingresso
    sx_vista = u0 > 0.03 * W
    dx_vista = u1 < 0.97 * W
    if sx_vista and dx_vista:
        spost = (TerrenoDaPixel(u0, v0, W, H)[1] + TerrenoDaPixel(u1, v1, W, H)[1]) / 2
    elif sx_vista:
        spost = TerrenoDaPixel(u0, v0, W, H)[1] + meta  # vedo la fine SINISTRA: la porta è più a destra
    elif dx_vista:
        spost = TerrenoDaPixel(u1, v1, W, H)[1] - meta  # vedo la fine DESTRA: la porta è più a sinistra
    else:
        return rotta                                  # la striscia esce dai due lati: sono in mezzo
    if abs(spost) < RwdConf.USCITA_TOLLERANZA_CM:
        print(f"Uscita: centrato sulla porta ({spost:+.1f} cm)")
        return rotta
    print(f"Uscita: porta {abs(spost):.0f} cm a {'destra' if spost > 0 else 'sinistra'}, mi sposto prima di uscire")
    lato = 1 if spost > 0 else -1
    via = (rotta + 40 * lato) % 360
    Rwd.Dritto(-int(VelArena * 0.7), 0.6, heading_ref=rotta)
    Rwd.Stop()
    Rwd.RuotaVerso(via, tolleranza=2, timeout=3.0)
    Rwd.Dritto(int(VelArena * 0.7), abs(spost) / math.sin(math.radians(40)) / RwdConf.VelocitaArenaCmS, heading_ref=via)
    Rwd.Stop()
    Rwd.RuotaVerso(rotta, tolleranza=1.5, timeout=3.0)
    Rwd.Stop()
    return rotta


def Protetto(fase):
    # [FIX 100] UN ERRORE NEL CODICE NON DEVE FINIRE LA GARA. Scatola nera 05/11 ore 15:52 (V35): un errore
    # (FIX 99) durante l'uscita dall'arena ha fermato tutto il programma e la gara era finita. Ora, se una fase
    # (seguilinea, arena, uscita) va in errore, l'errore si stampa per intero (finisce nella scatola nera), i motori
    # si fermano e il programma passa alla fase successiva invece di chiudersi.
    try:
        return fase()
    except Exception:
        import traceback
        Rwd.Stop()
        print(f"ERRORE NEL CODICE in {fase.__name__}: passo alla fase successiva")
        for riga in traceback.format_exc().rstrip().splitlines():
            print("   " + riga)
        return None


def StrisciaFerma(storia):
    # [FIX 84] Uscendo dalla porta, il robot è incastrato contro lo stipite? Si guarda la striscia NERA dell'uscita
    # con la camera linea: se il robot avanza, in un secondo la striscia scorre verso il basso e sparisce; se resta
    # nello stesso punto dell'immagine per USCITA_FERMO_S secondi, le ruote spingono ma il robot non si muove.
    # (RobotFermo, con la camera arena, dava falsi allarmi appena fuori dalla porta: vede solo bianco.)
    geo = WebCam.GeometriaStrisciaNera(Immagine)
    t = time.time()
    v = None if geo is None else (geo[1][1] + geo[2][1]) / 2
    storia.append((t, v))
    while storia and t - storia[0][0] > RwdConf.USCITA_FERMO_S + 1.0:
        storia.pop(0)
    # [FIX 99] solo i campioni vecchi in cui la striscia si vedeva. Scatola nera 05/11 ore 15:52 (V35), 284 s:
    # uscendo, dopo "tocco lo stipite, riprovo", il campione vecchio era senza striscia (None) e il programma si è
    # fermato con "TypeError: unsupported operand type(s) for -: 'float' and 'NoneType'".
    vecchi = [s for s in storia if t - s[0] >= RwdConf.USCITA_FERMO_S and s[1] is not None]
    if v is None or not vecchi:
        return False
    if any(s[1] is None for s in storia if t - s[0] <= RwdConf.USCITA_FERMO_S):
        return False
    return abs(v - vecchi[-1][1]) < RwdConf.USCITA_FERMO_PX


def EsciDallaPorta(rotta, durata):
    # [FIX 103] USCIRE DALLA PORTA COME SI ENTRA. Scatola nera 06/11 ore 10:15 (V37), secondi 259-267: uscendo verso 91
    # gradi, laser sinistro a 12-13 cm (lo stipite sinistro), il robot si gira da solo a sinistra (91 -> 80: fianco
    # sinistro agganciato) e Dritto lo raddrizza RUOTANDO SUL POSTO dentro la porta (lo stesso errore del FIX 93
    # all'ingresso). Poi "Uscito", ma il seguilinea gira a sinistra e trova "un ostacolo a 8 cm": era il muro.
    # Il controllo del FIX 84 (striscia nera ferma nell'immagine) funziona solo finché la camera vede la striscia: lo
    # stipite lo tocca il fianco, quando la camera (12 cm più avanti) è già oltre.
    # Ora la porta d'uscita si passa con lo stesso sistema dell'ingresso (PassaLaPorta): avanti senza ruotare sul
    # posto, controllo "mi sono girato da solo" / "non avanzo" (laser davanti e striscia nera), arretra, si raddrizza,
    # si sposta di lato e riprova. Da che parte provare prima: lontano dal laser laterale più vicino (lo stipite).
    # Restituisce "uscita", oppure "bloccato" se non è riuscito (si torna al giro dei muri, come nel FIX 84).
    sx, _, dx = LaserVeri()
    lato0 = 1 if sx < dx else -1
    # [FIX 104] prima di spingere: davanti c'è davvero l'apertura? (tutte le uscite vere del 5 e 6/11: laser davanti
    # 44-91 cm; il muro accanto alla porta: 13-14 cm). Se no la cerca di lato, prima dalla parte più libera.
    arretrato, trovata, _ = CercaApertura(rotta, lato0, getattr(RwdConf, "USCITA_LIBERO_CM", 30), "Uscita")
    if not trovata:
        Rwd.Dritto(-int(VelArena * 0.7), 0.6, heading_ref=rotta, ruota=False)
        Rwd.Stop()
        ScartaNero("davanti c'è muro: non è la porta, riprendo il giro dei muri")
        return "bloccato"
    durata += arretrato / RwdConf.VelocitaArenaCmS
    if getattr(RwdConf, "USCITA_CORTA", True):
        # [FIX 153] al massimo USCITA_MAX_CM (a VelArena), anche se la striscia non si capisce: prima 3,1 s = circa 45 cm
        durata = min(durata, getattr(RwdConf, "USCITA_MAX_CM", 35) / (RwdConf.VelocitaArenaCmS / 0.7)
                     + arretrato / RwdConf.VelocitaArenaCmS)
    if PassaLaPorta(rotta, durata, lato0, "Uscita", getattr(RwdConf, "USCITA_TENTATIVI", 5), ultimo_spinge=False,
                    extra_ritento=getattr(RwdConf, "USCITA_EXTRA_RITENTO_S", 0.6)):
        _, _, hd = Rwd.GetGyro()
        if abs(angle_difference(rotta, hd)) > 8:
            print(f"Uscito storto di {angle_difference(hd, rotta):+.0f} gradi: mi raddrizzo ora che sono fuori")
            Rwd.RuotaVerso(rotta, tolleranza=3, timeout=3.0)
            Rwd.Stop()
        return "uscita"
    print("Uscendo sono ancora contro lo stipite: torno dentro e riprendo il giro dei muri")
    Rwd.Dritto(-int(VelArena * 0.7), 1.0, heading_ref=rotta, ruota=False)
    Rwd.Stop()
    return "bloccato"


def EsciControllando(rotta, durata, nero_gia_visto=False):
    # [FIX 46] Esce dritto (col giroscopio) a passi di 0,1 s guardando il pavimento con la camera linea.
    #  - striscia ARGENTO: questa porta è l'INGRESSO. Torna indietro di quanto ha fatto e restituisce "ingresso".
    #  - striscia NERA: è l'uscita, continua. Restituisce "uscita" (o "incerto" se non ha visto nessuna striscia).
    # Il tempo si conta dall'inizio (anche mentre YOLO guarda il pavimento le ruote vanno avanti),
    # così la distanza percorsa è la stessa di prima con un solo Dritto(durata).
    nero = nero_gia_visto
    argento_di_fila = 0
    squadrato = False
    if nero_gia_visto:
        rotta = SquadraSullUscita(rotta)              # [FIX 84] dritto e in mezzo alla porta prima di uscire
        return EsciDallaPorta(rotta, durata)          # [FIX 103]
    sblocchi = 0                                      # [FIX 84] quante volte mi sono già staccato dallo stipite
    storia_striscia = []                              # [FIX 84] dove si vede la striscia nera, istante per istante
    t0 = time.time()
    while time.time() - t0 < durata:
        fermo = StrisciaFerma(storia_striscia)
        if fermo and sblocchi >= 2:
            # [FIX 84] ancora contro lo stipite dopo 2 tentativi: questa uscita non riesce da qui. Prima il robot
            # credeva di essere uscito e il seguilinea spingeva contro la porta fino alla LoP. Ora torna dentro
            # e lo dice: chi lo ha chiamato riprende il giro dei muri e ritenta la porta da un'altra posizione.
            Rwd.Stop()
            print("Uscendo sono ancora contro lo stipite: torno dentro e riprendo il giro dei muri")
            Rwd.Dritto(-int(VelArena * 0.7), 1.0, heading_ref=rotta)
            Rwd.Stop()
            return "bloccato"
        if fermo:
            # [FIX 84] le ruote spingono ma il robot non avanza: uno spigolo è contro lo stipite della porta.
            # Prima il robot restava lì (100 s nella prova di Shuri). Ora arretro, mi rimetto dritto e in mezzo
            # guardando la striscia nera e riprovo (al massimo 2 volte).
            sblocchi += 1
            Rwd.Stop()
            print("Uscendo non avanzo: tocco lo stipite. Arretro, mi rimetto in mezzo alla porta e riprovo")
            Rwd.Dritto(-int(VelArena * 0.7), 0.8, heading_ref=rotta)
            Rwd.Stop()
            rotta = SquadraSullUscita(rotta)
            storia_striscia.clear()
            t0 = time.time()
            continue
        cosa, _ = GuardaPavimento(apertura_davanti=True)
        # [FIX 53] il NERO vince sull'argento: se la striscia nera è già stata vista, un "argento" dopo è un
        # riflesso (scatola nera del 21/10, secondi 448 e 453: luce riflessa sul pavimento presa per argento).
        # E l'argento deve essere visto in 2 fotogrammi di fila.
        argento_di_fila = argento_di_fila + 1 if (cosa == "argento" and not nero) else 0
        if argento_di_fila >= 2:
            fatto = time.time() - t0
            Rwd.Stop()
            print("Striscia ARGENTO sotto il muso: questa è l'INGRESSO, torno dentro")
            PorteScartate.append(rotta)
            Rwd.Dritto(-VelArena, fatto + 0.3, heading_ref=rotta)
            Rwd.Stop()
            return "ingresso"
        if cosa == "nero" and not nero:
            nero = True
            print("Striscia NERA sotto il muso: è l'USCITA")
        if nero and not squadrato:
            # [FIX 84] appena vedo la striscia nera mi raddrizzo e mi centro, PRIMA di arrivare agli stipiti
            squadrato = True
            Rwd.Stop()
            rotta = SquadraSullUscita(rotta)
            return EsciDallaPorta(rotta, durata)      # [FIX 103] la porta si passa come all'ingresso
        Rwd.Dritto(VelArena, 0.1, heading_ref=rotta)
    Rwd.Stop()
    if not nero:
        print("Uscito senza vedere la striscia nera")
    return "uscita" if nero else "incerto"


def AnalizzaIncrocio(img, soglia_nero=110, run_min=18, bordo=5):
    # [FIX 59] Incrocio (o ramo laterale) SENZA verde: da regolamento si va dritti.
    # Si guardano i punti in cui la linea nera tocca il BORDO dell'immagine ("bracci"): una linea,
    # una curva o un angolo ne hanno 2 (da dove arriva e dove va), un incrocio 3 o 4.
    # Braccio d'arrivo = quello sul bordo basso più vicino al centro; braccio dritto = quello opposto.
    # Controlli contro i falsi incroci (angolo acuto con la punta sul bordo, due linee vicine):
    #  - tutti i bracci attaccati allo stesso pezzo di linea;
    #  - il tratto arrivo->dritto è nero quasi tutto (è davvero una linea dritta);
    #  - ogni braccio laterale parte da quel tratto ed è nero fino al bordo, quasi perpendicolare.
    # Risponde (True, angolo in gradi del braccio dritto rispetto alla verticale dell'immagine,
    # y dell'incrocio) oppure (False, 0, 0).
    import numpy as np, math
    import cv2
    g = cv2.cvtColor(img[:, :, :3], cv2.COLOR_BGR2GRAY)
    m = g < soglia_nero
    H, W = m.shape
    if m.sum() < 800:
        return False, 0.0, 0
    alto = m[:bordo, :].any(axis=0)
    destra = m[:, W - bordo:].any(axis=1)
    basso = m[H - bordo:, :].any(axis=0)[::-1]
    sinistra = m[:, :bordo].any(axis=1)[::-1]
    perim = np.concatenate([alto, destra, basso, sinistra])
    coord = ([(x, 0) for x in range(W)] + [(W - 1, y) for y in range(H)] +
             [(x, H - 1) for x in range(W - 1, -1, -1)] + [(0, y) for y in range(H - 1, -1, -1)])
    n = len(perim)
    if perim.all() or not perim.any():
        return False, 0.0, 0
    inizio = int(np.argmin(perim))
    bracci, run = [], []
    for k in range(1, n + 1):
        i = (inizio + k) % n
        if perim[i]:
            run.append(i)
        elif run:
            if len(run) >= run_min:
                bracci.append(coord[run[len(run) // 2]])
            run = []
    if len(bracci) < 3:
        return False, 0.0, 0
    _, etich = cv2.connectedComponents(m.astype(np.uint8))
    def pezzo(b):
        x0, y0 = b
        f = etich[max(0, y0 - bordo):y0 + bordo + 1, max(0, x0 - bordo):x0 + bordo + 1]
        v = f[f > 0]
        return int(np.bincount(v).argmax()) if len(v) else -1
    mg = cv2.dilate(m.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0     # tolleranza di qualche pixel
    def nero(a, b):
        return float(np.mean([mg[int(round(a[1] + (b[1] - a[1]) * t)), int(round(a[0] + (b[0] - a[0]) * t))]
                              for t in np.linspace(0.05, 0.95, 30)]))
    sotto = [i for i, (bx, by) in enumerate(bracci) if by >= H - 1]
    i_in = min(sotto, key=lambda i: abs(bracci[i][0] - W / 2)) if sotto else max(range(len(bracci)), key=lambda i: bracci[i][1])
    P = bracci[i_in]
    dif = lambda a, b: (a - b + 540) % 360 - 180
    ang_da = lambda a, b: math.degrees(math.atan2(b[0] - a[0], -(b[1] - a[1])))
    # braccio dritto: quello che con il braccio d'arrivo forma la linea più nera e più dritta
    migliore = None
    for i_out in range(len(bracci)):
        if i_out == i_in or pezzo(bracci[i_out]) != pezzo(P):
            continue
        Q = bracci[i_out]
        f = nero(P, Q)
        if f < 0.85:
            continue
        lat = []
        for j in range(len(bracci)):
            if j in (i_in, i_out) or pezzo(bracci[j]) != pezzo(P):
                continue
            S = bracci[j]
            vx, vy = Q[0] - P[0], Q[1] - P[1]
            t = ((S[0] - P[0]) * vx + (S[1] - P[1]) * vy) / float(vx * vx + vy * vy)
            if not 0.15 < t < 0.85:
                continue
            J = (P[0] + t * vx, P[1] + t * vy)
            if 55 <= abs(dif(ang_da(J, S), ang_da(P, Q))) <= 125 and nero(J, S) >= 0.85:
                lat.append(J)
        if lat and (migliore is None or f > migliore[0]):
            migliore = (f, i_out, lat)
    if migliore is None:
        return False, 0.0, 0
    _, i_out, lat = migliore
    J = (np.mean([p[0] for p in lat]), np.mean([p[1] for p in lat]))
    return True, dif(ang_da(J, bracci[i_out]), 0), int(J[1])


UltimoIncrocio = 0.0


def IncrocioDritto(img):
    # [FIX 59] Se davanti c'è un incrocio senza verde (YOLO ha detto solo "linea"), il seguilinea a
    # PID seguiva il baricentro del nero: arrivando un po' storti (per esempio dopo un anello o una
    # curva stretta) prendeva il braccio laterale e finiva su una linea fuori sequenza (nel
    # simulatore fino a 3 LoP a gara). Ora il robot si gira verso il braccio OPPOSTO a quello da cui
    # arriva e attraversa l'incrocio dritto col giroscopio. Risponde True se ha attraversato.
    global UltimoIncrocio
    if time.time() - UltimoIncrocio < RwdConf.INCROCIO_PAUSA_S:
        return False
    # [FIX 92] SUBITO DOPO UNA SVOLTA AL VERDE NON SI "RADDRIZZA". Scatola nera 05/11 (V30): con le svolte
    # "vecchie" il robot gira solo di 42 gradi e il seguilinea finisce la curva; mentre è ancora sopra
    # l'incrocio, questa funzione lo prendeva per un incrocio SENZA verde e lo rigirava verso il braccio
    # "dritto", cioè annullava la svolta: 10,7 s (dopo la destra: correzione -31, il robot torna sulla linea
    # lunga invece di scendere), 16,3 s (dopo la sinistra: +28), 23,9 s (+68), 39,9 s (+24), 56,9 s alla
    # rotonda (+73). Per INCROCIO_DOPO_SVOLTA_S secondi dopo una svolta al verde si lascia fare al seguilinea.
    if time.time() - FineSvoltaVerde < getattr(RwdConf, "INCROCIO_DOPO_SVOLTA_S", 0.0):
        return False
    trovato, ang, y_inc = AnalizzaIncrocio(img, RwdConf.SOGLIA_NERO)
    if not trovato or y_inc < 0.35 * img.shape[0]:
        return False
    UltimoIncrocio = time.time()
    print(f"Incrocio senza verde: lo attraverso dritto (correzione {ang:.0f} gradi)")
    Rwd.Stop()
    if abs(ang) > 4:
        Rwd.Gira(ang, VelCross)
        Rwd.Stop()
    _, _, rotta = Rwd.GetGyro()
    Rwd.Dritto(RwdConf.VelCrs, RwdConf.INCROCIO_DRITTO_S, heading_ref=rotta)
    return True


def VedoLinea():
    # [FIX 58] Foto scattata a robot fermo: True se YOLO vede la linea (o un suo elemento: verdi,
    # interruzione, striscia argento o rossa), False se vede solo bianco.
    RaddrizzaSulleRuote(conferma=False, attendi=0.3)   # [FIX 129] anche durante la ricerca della linea
    FotogrammaNuovo()
    Incr, _, _, _ = WebCam.VerificaVerde(Immagine)
    if Incr == "In" and UscitaArenaFatta:
        # [FIX 98] Scatola nera 05/11 ore 15:12, secondo 470: dopo l'altalena il robot ha perso la linea e il
        # ventaglio si è fermato su una striscia ARGENTO ("linea ritrovata girando di -30"), girandosi verso
        # l'arena già fatta. Uscito dall'arena, l'argento non è la linea da seguire.
        return False
    return Incr not in ("No", "Bi")


def GiraVerso(rotta):
    RaddrizzaSulleRuote(conferma=False, attendi=0.3)   # [FIX 129] prima di girare: su quattro ruote
    _, _, hd = Rwd.GetGyro()
    d = angle_difference(rotta, hd)
    if abs(d) > 3:
        Rwd.Gira(d, VelCross)
    Rwd.Stop()


def RecuperaLinea():
    # [FIX 58] Ricerca della linea persa senza mai andare avanti alla cieca.
    # 1) ventaglio sul posto: RECUPERO_ANGOLI rispetto alla direzione di quando l'ha persa;
    # 2) se non la vede: torna dritto, arretra a piccoli passi (al massimo RECUPERO_RETRO_S secondi)
    #    guardando dopo ogni passo: la linea c'era, sulla strada appena fatta la ritrova;
    # 3) se ancora niente, rifà il ventaglio da lì. Risponde True se l'ha ritrovata.
    Rwd.Stop()
    _, _, h0 = Rwd.GetGyro()
    for giro in range(2):
        for a in RwdConf.RECUPERO_ANGOLI:
            GiraVerso((h0 + a) % 360)
            if VedoLinea():
                print(f"Linea ritrovata girando di {a} gradi")
                return True
        GiraVerso(h0)
        if giro == 1:
            break
        t0 = time.time()
        while time.time() - t0 < RwdConf.RECUPERO_RETRO_S:
            Rwd.Sterzo(-VelCross, 0)
            time.sleep(0.15)
            Rwd.Stop()
            if VedoLinea():
                print("Linea ritrovata tornando indietro")
                return True
    print("Linea NON ritrovata")
    return False


def AltalenaNellaStoria(storia, salto, salita_min):
    # [FIX 102] Cerca nello storico (istante, beccheggio, rotta) un muso in SU (almeno salita_min gradi) seguito da un
    # muso in GIU' di almeno "salto" gradi in meno. Restituisce (campione col muso più in alto, campione più in basso)
    # oppure None.
    i_max = None
    for i, c in enumerate(storia):
        if i_max is None or c[1] > storia[i_max][1]:
            i_max = i
            continue
        alto = storia[i_max]
        if alto[1] >= salita_min and alto[1] - c[1] >= salto:
            j = min(range(i, len(storia)), key=lambda k: storia[k][1])      # il punto più basso
            return alto, storia[j]
    return None


def AspettaGiroscopioFermo():
    # [FIX 102] dopo un colpo forte il BNO055 per un attimo dà rotte sballate (scatola nera 05/11 16:12, 423 s:
    # 154 -> 111 -> 74 -> 29 gradi in 0,3 s con il robot inclinato): si aspetta che beccheggio e rotta restino
    # fermi per ALTALENA_STABILE_S (al massimo ALTALENA_ATTESA_MAX_S)
    t0 = time.time()
    stabile = getattr(RwdConf, "ALTALENA_STABILE_S", 0.5)
    letture = []                                      # (istante, beccheggio, rotta) lette qui, ogni 0,05 s
    while time.time() - t0 < getattr(RwdConf, "ALTALENA_ATTESA_MAX_S", 2.5):
        time.sleep(0.05)
        b, _, h = Rwd.GetGyro()
        adesso = time.time()
        letture.append((adesso, b, h))
        if adesso - t0 < stabile:
            continue
        st = [c for c in letture if adesso - c[0] <= stabile]
        if len(st) < 3:
            continue
        hs = [c[2] for c in st]
        giro = max(abs(angle_difference(h, hs[0])) for h in hs)
        bs = [c[1] for c in st]
        # [FIX 104] scatola nera 06/11 10:48, 369-371 s: dopo la caduta il robot resta FERMO sulla tavola abbassata, a
        # -18 gradi: prima si aspettava di tornare in piano (sotto 8 gradi) e si perdevano sempre 2,5 s. Conta che il
        # beccheggio non cambi più (entro 3 gradi), anche se il robot è inclinato.
        if max(bs) - min(bs) <= 3 and giro < 3:
            media = sum(bs) / len(bs)
            print(f"Altalena: giroscopio fermo dopo {time.time() - t0:.1f} s"
                  + (f" (robot inclinato di {media:+.0f} gradi: sono ancora sulla tavola)" if abs(media) >= 8 else ""))
            return True
    print("Altalena: il giroscopio non si è calmato del tutto, vado avanti lo stesso")
    return False


ImpennataDa = [None]       # [FIX 125] da quando il robot sembra in bilico sulle ruote davanti
ImpennataVista = [False]   # [FIX 129] "Muso giù" già scritto per questo episodio


def SuLeRuoteDavanti():
    # [FIX 125] Il robot è in bilico sulle ruote davanti (muso giù, ruote dietro in aria)? Beccheggio sotto -IMPENNATA_GRADI
    # (la tavola dell'altalena arriva al massimo a circa -20) E laser davanti sotto IMPENNATA_LASER_CM (punta il pavimento).
    s = Rwd.GetSensori()
    becc = s['imu'][0]
    dfr = s['distanze'][1]
    # [FIX 129] scatola nera 16/11 13:17 (V53): il comando non è partito. Più tollerante: il laser a 0 (troppo vicino
    # al pavimento, il VL53L1X non misura) vale come "vicino" se il muso è proprio giù; e col muso giù di più di
    # IMPENNATA_SOLO_GIRO_GRADI (50) basta il giroscopio (il laser può vedere lontano, per esempio oltre la tavola).
    laser_vicino = 0 < dfr <= getattr(RwdConf, "IMPENNATA_LASER_CM", 10)
    if getattr(RwdConf, "IMPENNATA_TOLLERANTE", True):
        laser_vicino = laser_vicino or (dfr == 0 and becc <= -45) \
            or becc <= -getattr(RwdConf, "IMPENNATA_SOLO_GIRO_GRADI", 50)
    if becc <= -getattr(RwdConf, "IMPENNATA_GRADI", 35) and becc != 0:
        if not ImpennataVista[0]:
            ImpennataVista[0] = True
            # [FIX 129] lo scrive una volta per episodio: così la scatola nera dice sempre cosa hanno letto i sensori
            print(f"Muso giù: beccheggio {becc:+d} gradi, laser davanti {dfr} cm")
    else:
        ImpennataVista[0] = False
    return (becc <= -getattr(RwdConf, "IMPENNATA_GRADI", 35) and laser_vicino), becc, dfr


def RaddrizzaSulleRuote(conferma=True, attendi=0.0):
    # [FIX 125] ROBOT SULLE RUOTE DAVANTI DOPO L'ALTALENA. Scatole nere 16/11 V52 12:37 (297-300 s e 317-319 s), V51 12:00
    # (385-387 s), V50 10:40 (779-781 s): dopo la caduta della tavola il beccheggio va a -60/-75 gradi e il laser davanti
    # legge 4-6 cm (vede il pavimento): il robot resta in bilico sul muso per 2-4 s e intanto prova a girare. Idea del prof:
    # se succede, controllare laser davanti e giroscopio, dare un COLPETTO DI RETROMARCIA alla velocità massima per tornare su
    # quattro ruote, e ricontrollare laser e giroscopio (al massimo IMPENNATA_TENTATIVI volte).
    # conferma=True (nel seguilinea): la situazione deve durare IMPENNATA_CONFERMA_S, così il momento della caduta non conta.
    if not getattr(RwdConf, "IMPENNATA_RADDRIZZA", True):
        return False
    sul_muso, becc, dfr = SuLeRuoteDavanti()
    if not sul_muso:
        ImpennataDa[0] = None
        return False
    if attendi > 0:
        # [FIX 129] robot fermo (prima di girare o di guardare la linea): ricontrolla per "attendi" secondi
        t_fine = time.time() + attendi
        while time.time() < t_fine:
            time.sleep(0.05)
            sul_muso, becc, dfr = SuLeRuoteDavanti()
            if not sul_muso:
                return False
    if conferma:
        if ImpennataDa[0] is None:
            ImpennataDa[0] = time.time()
        if time.time() - ImpennataDa[0] < getattr(RwdConf, "IMPENNATA_CONFERMA_S", 0.4):
            return False
    ImpennataDa[0] = None
    if getattr(RwdConf, "IMPENNATA_ANTERIORI", True) and hasattr(Rwd, "SoloRuoteDavanti"):
        # [FIX 146] Scatola nera 26/11 V59 (run delle 10:47), 22-40 s: dopo l'altalena il robot resta sul muso (-62/-75
        # gradi, laser 4-8 cm) per 18 s e 4 serie di colpetti di 0,2 s con tutte e 4 le ruote non bastano: durante il
        # colpetto il beccheggio sale (-62 -> -53), appena si ferma ricade a -70. Idea del prof: SOLO LE RUOTE DAVANTI
        # (quelle che toccano il pavimento) indietro alla velocità massima per qualche secondo. Si controlla il
        # giroscopio ogni 0,05 s e ci si ferma appena il robot torna giù (al massimo IMPENNATA_ANTERIORI_S).
        for j in range(int(getattr(RwdConf, "IMPENNATA_ANTERIORI_TENTATIVI", 2))):
            if SwitchSpento("la retromarcia con le ruote davanti"):
                return True
            print(f"Sul muso (beccheggio {becc:+d} gradi, laser davanti {dfr} cm): SOLO RUOTE DAVANTI indietro al massimo "
                  f"({j + 1} di {int(getattr(RwdConf, 'IMPENNATA_ANTERIORI_TENTATIVI', 2))})")
            t0 = time.time()
            Rwd.SoloRuoteDavanti(-int(getattr(RwdConf, "IMPENNATA_ANTERIORI_VEL", 100)))
            giu = False
            while time.time() - t0 < getattr(RwdConf, "IMPENNATA_ANTERIORI_S", 2.5):
                time.sleep(0.05)
                if not Rwd.GetSwitch()['sw_sof']:
                    break
                b = Rwd.GetSensori()['imu'][0]
                if b > -getattr(RwdConf, "IMPENNATA_GRADI", 35):
                    giu = True
                    break
            Rwd.Stop()
            time.sleep(getattr(RwdConf, "IMPENNATA_ATTESA_S", 0.5))
            sul_muso, becc, dfr = SuLeRuoteDavanti()
            if not sul_muso:
                print(f"Di nuovo su quattro ruote con le ruote davanti (beccheggio {becc:+d} gradi, laser davanti {dfr} cm) "
                      f"dopo {time.time() - t0:.1f} s")
                return True
            if giu:
                print(f"Ruote davanti: il robot era sceso ma è ricaduto sul muso (beccheggio {becc:+d})")
        print("Ruote davanti: ancora sul muso, provo con i colpetti")
    tentativi = int(getattr(RwdConf, "IMPENNATA_TENTATIVI", 4))
    indietro = int(getattr(RwdConf, "IMPENNATA_INDIETRO_TENTATIVI", 2)) if getattr(RwdConf, "IMPENNATA_PROVA_AVANTI", True) else tentativi
    for i in range(tentativi):
        Rwd.Stop()
        if i < indietro:
            print(f"Sulle ruote davanti (beccheggio {becc:+d} gradi, laser davanti {dfr} cm): colpetto di retromarcia ({i + 1} di {tentativi})")
            Rwd.Sterzo(-int(getattr(RwdConf, "IMPENNATA_VEL", 100)), 0)
            time.sleep(getattr(RwdConf, "IMPENNATA_COLPO_S", 0.2))
        else:
            # [FIX 136] Scatola nera 23/11 10:30 (V56), 586-632 s: dopo l'altalena il robot è quasi in verticale (-70/-77
            # gradi, laser 4-7 cm). 8 colpetti di retromarcia a 100: il beccheggio torna sempre a -75 (2 LoP). Con il muso a
            # terra e la coda in alto, tirare indietro non lo fa ricadere; si è sbloccato solo girando. Dopo
            # IMPENNATA_INDIETRO_TENTATIVI colpetti indietro, prova IN AVANTI: le ruote davanti tirano il robot giù.
            print(f"Sulle ruote davanti (beccheggio {becc:+d} gradi, laser davanti {dfr} cm): colpetto IN AVANTI ({i + 1} di {tentativi})")
            Rwd.Sterzo(int(getattr(RwdConf, "IMPENNATA_VEL", 100)), 0)
            time.sleep(getattr(RwdConf, "IMPENNATA_AVANTI_S", 0.3))
        Rwd.Stop()
        time.sleep(getattr(RwdConf, "IMPENNATA_ATTESA_S", 0.5))
        sul_muso, becc, dfr = SuLeRuoteDavanti()
        if not sul_muso:
            print(f"Di nuovo su quattro ruote (beccheggio {becc:+d} gradi, laser davanti {dfr} cm) dopo {i + 1} colpetti")
            return True
    print(f"Ancora sulle ruote davanti dopo {tentativi} colpetti (beccheggio {becc:+d}, laser {dfr} cm)")
    return True


def ControllaAltalena():
    # [FIX 102] L'ALTALENA. Scatole nere 05/11 (15:12 e 16:12): sull'altalena il robot sale con il muso in alto (+21 gradi
    # per 2 s), poi la tavola cade e in 0,7 s il beccheggio passa da +21 a -49 ("stoppie" sulle ruote davanti); il robot
    # perde la linea, YOLO vede una "discontinuità" e il giroscopio per un attimo dà rotte sballate: alle 16:12 il robot
    # ha attraversato un vuoto che non c'era verso 89 gradi (veniva da 240). Idea del prof: se il beccheggio cambia di
    # colpo di molti gradi, il robot capisce di aver appena superato un'altalena, lo scrive sullo schermo, aspetta che
    # il giroscopio si stabilizzi e ricontrolla la linea. Si riconosce: muso su di almeno ALTALENA_SALITA_MIN gradi
    # seguito, entro ALTALENA_FINESTRA_S, da un calo di almeno ALTALENA_SALTO_GRADI. Poi:
    #  1) fermo, "PROBABILE ALTALENA SUPERATA";
    #  2) attesa del giroscopio fermo; lo storico della rotta (con i valori sballati) si cancella;
    #  3) se la rotta è cambiata di più di 10 gradi rispetto a prima della caduta, si rimette nella direzione di prima
    #     (l'altalena è dritta: la linea continua da quella parte);
    #  4) ricontrolla la linea; se non la vede avanza un poco e riguarda; se ancora niente, la ricerca sicura.
    global UltimaAltalena
    if not getattr(RwdConf, "ALTALENA_ATTIVA", True):
        return False
    if time.time() - UltimaAltalena < getattr(RwdConf, "ALTALENA_PAUSA_S", 4.0):
        return False
    st = Rwd.StoriaBeccheggio(getattr(RwdConf, "ALTALENA_FINESTRA_S", 1.2))
    r = AltalenaNellaStoria(st, getattr(RwdConf, "ALTALENA_SALTO_GRADI", 30), getattr(RwdConf, "ALTALENA_SALITA_MIN", 10))
    if r is None:
        return False
    UltimaAltalena = time.time()
    (t1, b_alto, h_prima), (t2, b_basso, _) = r
    Rwd.Stop()
    print(f"PROBABILE ALTALENA SUPERATA: beccheggio da {b_alto:+d} a {b_basso:+d} gradi in {t2 - t1:.1f} s. "
          f"Mi fermo, aspetto il giroscopio e ricontrollo la linea")
    AspettaGiroscopioFermo()
    if RaddrizzaSulleRuote(conferma=False):           # [FIX 125] prima di girare: su quattro ruote
        AspettaGiroscopioFermo()
    UltimaAltalena = time.time()
    StoricoRotta.clear()
    _, _, hd = Rwd.GetGyro()
    if abs(angle_difference(h_prima, hd)) > 10:
        print(f"Altalena: sono girato di {angle_difference(hd, h_prima):+.0f} gradi rispetto a prima della caduta: "
              f"torno verso {h_prima}")
        GiraVerso(h_prima)
    if VedoLinea():
        print("Altalena: la linea c'è, riparto")
        return True
    Rwd.Dritto(RwdConf.VelCrs, getattr(RwdConf, "ALTALENA_AVANZA_S", 0.4), heading_ref=h_prima)
    Rwd.Stop()
    if VedoLinea():
        print("Altalena: linea ritrovata un poco più avanti, riparto")
        return True
    print("Altalena: linea non vista, la cerco")
    RecuperaLinea()
    return True


def SeguiFinoAlVuoto():
    # [FIX 62] Segue piano il nastro nero fino alla sua fine: sterza verso la parte più LONTANA del nero
    # visibile (la fine del pezzo dritto prima del vuoto: come guardare lontano guidando, il robot si mette
    # in direzione del pezzo dritto) e si ferma quando il nero è quasi sparito, cioè quando la fine del
    # nastro è arrivata sotto il muso. Così arriva al vuoto sopra la linea e allineato.
    # Se il nero sparisce da un LATO dell'immagine il robot è ancora in curva (per esempio a metà di una
    # curva a U): non è la fine del nastro, quindi gira sul posto da quella parte finché lo rivede.
    # [FIX 116] Scatola nera 13/11 V48, 129-136 s, nel tunnel: alla fine del nastro il robot ha preso per nastro le
    # FESSURE tra le piastrelle (righe grigie di pochi pixel) e lo scotch, le ha inseguite e ha fatto 6 rotazioni da
    # 15 gradi: 105 gradi a sinistra, poi ha attraversato il vuoto verso la parete. Ora (interruttore
    # GAP_SEGUI_FILTRO_RIGHE) le righe più sottili di GAP_RIGA_SOTTILE_PX pixel si tolgono dalla maschera del nero
    # (il nastro vero è largo circa 70 pixel), e in tutto il robot non ruota mai più di GAP_SEGUI_MAX_GRADI.
    import numpy as np
    t0 = time.time()
    ultimo_err = 0.0
    rotazioni = 0
    filtro = getattr(RwdConf, "GAP_SEGUI_FILTRO_RIGHE", True)
    max_gradi = getattr(RwdConf, "GAP_SEGUI_MAX_GRADI", 45)
    k = int(getattr(RwdConf, "GAP_RIGA_SOTTILE_PX", 15))
    nucleo = np.ones((k, k), np.uint8)
    _, _, h_inizio = Rwd.GetGyro()
    while time.time() - t0 < RwdConf.GAP_AVVICINA_S + 2.0 * rotazioni:
        if filtro:                                                                      # [FIX 116]
            _, _, hd = Rwd.GetGyro()
            if abs(angle_difference(hd, h_inizio)) >= max_gradi:
                print(f"Fine del nastro: ho già girato di {abs(angle_difference(hd, h_inizio)):.0f} gradi, mi fermo qui")
                break
        g = cv2.cvtColor(Immagine[:, :, :3], cv2.COLOR_BGR2GRAY)
        nero = (g < RwdConf.SOGLIA_NERO).astype(np.uint8)
        if filtro:
            nero = cv2.morphologyEx(nero, cv2.MORPH_OPEN, nucleo)                      # [FIX 116]
        ys, xs = np.nonzero(nero)
        if len(xs) < RwdConf.GAP_NERO_MIN:
            if abs(ultimo_err) > 0.35 and rotazioni < 6:
                rotazioni += 1
                Rwd.Gira(15 if ultimo_err > 0 else -15, VelCross)
                Rwd.Stop()
                FotogrammaNuovo()
                continue
            break
        lontano = ys <= np.percentile(ys, 30)
        ultimo_err = (xs[lontano].mean() - g.shape[1] / 2) / (g.shape[1] / 2)    # -1 sinistra .. +1 destra
        Rwd.Sterzo(int(RwdConf.VelCrs * 0.6), max(-70, min(70, 70 * ultimo_err)))
        time.sleep(0.08)
    Rwd.Stop()


def AttraversaVuoto():
    # [FIX 62] Il robot ha seguito la linea fino alla fine del nastro e ora vede solo bianco: va dritto con
    # la direzione che ha adesso (il PID l'ha appena allineato al pezzo dritto che da regolamento precede
    # ogni interruzione), tenendola col giroscopio, finché ricompare la linea (al massimo GAP_TEMPO_MAX).
    # Risponde True se l'ha ritrovata; se no RecuperaLinea farà la ricerca sicura.
    _, _, rotta = Rwd.GetGyro()
    # Da regolamento prima di un vuoto c'è un pezzo di linea DRITTO, e le piastrelle sono a 90 gradi
    # l'una dall'altra: se la direzione del robot è entro GAP_SCATTO_GRADI da un lato delle piastrelle
    # (dopo una curva a U il PID non fa in tempo ad allinearsi del tutto), si usa quella esatta.
    # Se il robot stava CURVANDO (per esempio a metà di una curva a U) il lato giusto è il prossimo nel
    # verso in cui gira, anche se è più lontano: dopo una U che va verso nord-ovest il pezzo dritto va a
    # ovest, non a nord.
    if RiferimentoGriglia is not None:
        dg = angle_difference(rotta, RiferimentoGriglia)
        griglia = (RiferimentoGriglia + 90 * round(dg / 90.0)) % 360
        velocita_giro = 0.0          # gradi/s nell'ultimo secondo di seguilinea prima dell'interruzione
        giro_totale = 0.0            # [FIX 85] gradi girati negli ultimi ~2 s di seguilinea
        if StoricoRotta:
            t_fine, h_fine = StoricoRotta[-1]
            prima = [s for s in StoricoRotta if t_fine - s[0] >= 0.8]
            if prima:
                velocita_giro = angle_difference(h_fine, prima[-1][1]) / max(0.1, t_fine - prima[-1][0])
            if t_fine - StoricoRotta[0][0] >= 1.5:
                giro_totale = angle_difference(h_fine, StoricoRotta[0][1])
        # [FIX 85] Shuri, campo contorto seme 1, secondo 29 (LoP che c'era dalla V25): interruzione subito dopo una
        # curva a U. Il robot aveva girato di 50 gradi negli ultimi 2 s, ma nell'ultimo 0,8 s solo a 19,6 gradi/s
        # (sotto i 25 della soglia): "non sto curvando", lato più vicino = nord, e ha attraversato verso la fila
        # vicina invece che verso ovest. Ora conta anche la rotazione TOTALE degli ultimi 2 s.
        if abs(velocita_giro) <= RwdConf.GAP_CURVA_GRADI_S and abs(giro_totale) > RwdConf.GAP_CURVA_TOT_GRADI:
            # segno della curva, e un valore sopra la soglia: per tutto il resto vale "sto curvando"
            velocita_giro = math.copysign(max(abs(giro_totale) / 2.0, RwdConf.GAP_CURVA_GRADI_S + 1), giro_totale)
            print(f"Negli ultimi 2 s ho girato di {giro_totale:.0f} gradi: ero in curva")
        if abs(velocita_giro) > RwdConf.GAP_CURVA_GRADI_S:
            passo = math.ceil(dg / 90.0 - 0.05) if velocita_giro > 0 else math.floor(dg / 90.0 + 0.05)
            avanti = (RiferimentoGriglia + 90 * passo) % 360
            if abs(angle_difference(rotta, avanti)) <= 60:
                griglia = avanti
                print(f"Stavo curvando ({velocita_giro:.0f} gradi/s): il pezzo dritto va verso {griglia:.0f}")
        if abs(angle_difference(rotta, griglia)) <= max(RwdConf.GAP_SCATTO_GRADI, 60 if abs(velocita_giro) > RwdConf.GAP_CURVA_GRADI_S else 0):
            rotta = griglia
            GiraVerso(rotta)
    print(f"Interruzione: attraverso il vuoto dritto verso {rotta} gradi")
    t0 = time.time()
    while time.time() - t0 < RwdConf.GAP_TEMPO_MAX:
        Rwd.Dritto(RwdConf.VelCrs, 0.15, heading_ref=rotta)
        Incr, _, _, _ = WebCam.VerificaVerde(Immagine)
        if Incr not in ("Bi", "Di", "No"):
            Rwd.Stop()
            print("Linea ritrovata dopo l'interruzione")
            return True
    Rwd.Stop()
    return False


def AttraversaInterruzione():
    # [FIX 57] Interruzione della linea (YOLO "Di", fino a 20 cm di vuoto).
    # 1) arretra di poco: così la camera vede tutto il pezzo dritto prima del vuoto (da regolamento
    #    almeno 5 cm di linea dritta);
    # 2) si allinea a quel pezzo: retta sui pixel neri della parte ALTA dell'immagine (la più lontana,
    #    cioè la linea che entra nel vuoto) e rotazioni di 0,7 x l'angolo finché è sotto 4 gradi.
    #    La prospettiva della camera esagera un po' l'angolo, per questo si gira a piccoli passi;
    # 3) va dritto tenendo la direzione col giroscopio finché ritrova la linea (al massimo
    #    GAP_TEMPO_MAX secondi, circa 25-30 cm), poi torna al seguilinea.
    import numpy as np
    Rwd.Stop()
    Rwd.Sterzo(-RwdConf.VelCrs, 0)
    time.sleep(RwdConf.GAP_RETRO_S)
    Rwd.Stop()
    for _ in range(4):
        FotogrammaNuovo()
        g = cv2.cvtColor(Immagine[:, :, :3], cv2.COLOR_BGR2GRAY)
        ys, xs = np.nonzero(g < RwdConf.SOGLIA_NERO)
        if len(xs) < 150:
            break
        alto = ys <= ys.min() + 0.4 * (ys.max() - ys.min())
        vx, vy, _, _ = cv2.fitLine(np.column_stack([xs[alto], ys[alto]]).astype(np.float32), cv2.DIST_L2, 0, 0.01, 0.01).flatten()
        if vy > 0:
            vx, vy = -vx, -vy
        ang = math.degrees(math.atan2(vx, -vy))
        if abs(ang) < 4 or abs(ang) > 70:
            break
        Rwd.Gira(0.7 * ang, RwdConf.VelCrs)
        Rwd.Stop()
    _, _, rotta = Rwd.GetGyro()
    print(f"Interruzione: vado dritto verso {rotta} gradi")
    t0 = time.time()
    while time.time() - t0 < RwdConf.GAP_TEMPO_MAX:
        Rwd.Dritto(RwdConf.VelCrs, 0.15, heading_ref=rotta)
        Incr, _, _, _ = WebCam.VerificaVerde(Immagine)
        if time.time() - t0 > 0.4 and Incr not in ("Bi", "Di", "No"):
            print("Linea ritrovata dopo l'interruzione")
            break
    Rwd.Stop()


def VerificaRampa():
    # [FIX 142] avanza ancora piano: True se il beccheggio arriva a OST_RAMPA_SICURA_GRADI (rampa vera)
    # alla velocità con cui il seguilinea sale (OST_RAMPA_VEL, 34): più piano il robot vero in salita quasi si ferma
    # (23/11) e una rampa vera sembrerebbe un ostacolo
    t0 = time.time()
    while time.time() - t0 < getattr(RwdConf, "OST_RAMPA_VERIFICA_S", 1.5):
        Rwd.Sterzo(int(getattr(RwdConf, "OST_RAMPA_VEL", 34)), 0)
        time.sleep(0.05)
        if Rwd.GetSensori()['imu'][0] >= getattr(RwdConf, "OST_RAMPA_SICURA_GRADI", 14):
            return True
    return False


def StaccaDallOstacolo():
    # [FIX 142] dopo aver TOCCATO l'ostacolo (muso alzato) arretra finché il laser davanti legge almeno OST_DISTANZA_GIRO_CM
    # (al massimo 1,5 s): 23/11 12:45 confermato a 5 cm, arretrava solo 0,3 s e poi "non riesco a girarmi" da tutti e due i lati
    t0 = time.time()
    Rwd.Sterzo(-RwdConf.OST_VEL_CONFERMA, 0)
    time.sleep(0.3)
    while time.time() - t0 < 1.5:
        d = Rwd.FrontaleFiltrato()
        if d >= getattr(RwdConf, "OST_DISTANZA_GIRO_CM", 12) or d == 0:
            break
        Rwd.Sterzo(-RwdConf.OST_VEL_CONFERMA, 0)
        time.sleep(0.05)
    Rwd.Stop()


def ConfermaOstacolo():
    # [FIX 56] Distingue un ostacolo vero da una rampa. Il robot avanza piano (OST_VEL_CONFERMA) per al
    # massimo OST_TEMPO_CONFERMA secondi guardando laser frontale e beccheggio:
    #  - un ostacolo (alto almeno 15 cm) si lascia avvicinare: il laser scende fino a OST_CONFERMA_CM
    #    -> il robot si ferma, arretra un poco e la funzione risponde True (parte OstAutDet);
    #  - una rampa no: prima che il laser scenda così in basso le ruote davanti salgono e il robot si
    #    inclina oltre OST_RAMPA_GRADI -> risponde False e il seguilinea continua.
    # Se allo scadere del tempo non è successa nessuna delle due cose, per sicurezza è un ostacolo.
    # [FIX 87] Il laser è quello FILTRATO (mediana): prima bastava UNA lettura sbagliata a 5 cm per
    # "confermare" l'ostacolo (scatola nera 03/11, secondo 85: 5 cm e subito dopo 54, 74, 134 cm).
    # E se allo scadere del tempo il laser in mediana vede lontano (15 cm o più) non è un ostacolo ma una
    # lettura disturbata: prima "per sicurezza" diventava sempre un ostacolo (03/11, secondo 110).
    t0 = time.time()
    letture = []
    while time.time() - t0 < RwdConf.OST_TEMPO_CONFERMA:
        Rwd.Sterzo(RwdConf.OST_VEL_CONFERMA, 0)
        time.sleep(0.05)
        s = Rwd.GetSensori()
        dFr = Rwd.FrontaleFiltrato()      # [FIX 87]
        if dFr > 0:
            letture.append(dFr)
        beccheggio = s['imu'][0]          # [FIX 23] imu = (pitch, roll, heading)
        if abs(beccheggio) > RwdConf.OST_RAMPA_GRADI and not getattr(Rwd, "giroscopio_bloccato", False):
            if beccheggio > 0 and getattr(RwdConf, "OST_RAMPA_VERIFICA", True):
                # [FIX 142] OSTACOLO O RAMPA, SE IL MUSO SI ALZA. Scatola nera 24/11 11:05 (V58), 127 s, pista nuova: davanti
                # all'ostacolo il laser leggeva 11-14 cm, il robot lo ha toccato e si è alzato di 7-9 gradi: "è una RAMPA" e
                # ha continuato (non l'ha aggirato). Anche il 23/11 12:45 (46,8 s, +8 gradi, laser 9 cm). Nelle rampe vere,
                # dopo i primi 6 gradi il robot sale fino a 20 e più; contro un ostacolo si ferma a 8-11 con il laser
                # vicino. Ora: si continua piano per OST_RAMPA_VERIFICA_S; se il beccheggio arriva a OST_RAMPA_SICURA_GRADI
                # è una rampa, se no è un ostacolo.
                if VerificaRampa():
                    Rwd.Stop()
                    print(f"Non è un ostacolo: il robot sale oltre {getattr(RwdConf, 'OST_RAMPA_SICURA_GRADI', 14)} gradi, è una RAMPA")
                    return False
                Rwd.Stop()
                print(f"Ostacolo confermato: il muso si alza solo di {beccheggio} gradi e non sale (lo sto toccando)")
                StaccaDallOstacolo()
                return True
            Rwd.Stop()
            print(f"Non è un ostacolo: il robot si inclina di {beccheggio} gradi, è una RAMPA")
            return False
        if 0 < dFr <= RwdConf.OST_CONFERMA_CM:
            Rwd.Stop()
            print(f"Ostacolo confermato a {dFr} cm")
            Rwd.Sterzo(-RwdConf.OST_VEL_CONFERMA, 0)
            time.sleep(0.3)
            Rwd.Stop()
            return True
    Rwd.Stop()
    if letture:                                       # [FIX 87]
        mediana = sorted(letture)[len(letture) // 2]
        if mediana >= getattr(RwdConf, "OST_FALSO_CM", 15):
            print(f"Falso ostacolo: in {RwdConf.OST_TEMPO_CONFERMA} s il laser frontale ha letto in mediana {mediana} cm "
                  f"(lettura disturbata): continuo a seguire la linea")
            return False
        # [FIX 90] avanzando verso un ostacolo vero la distanza scende. Se non scende e di lato c'è una parete, il
        # robot sta strisciando lungo la parete (scatola nera 03/11 V30, secondo 101: 12 -> 16 cm, parete a 12 cm)
        sx, _, dx = LaserVeri()
        if letture[-1] >= letture[0] - 1 and 0 < min(sx, dx) < RwdConf.OST_PARETE_CM:
            print(f"Non mi avvicino ({letture[0]} -> {letture[-1]} cm) e c'è una parete di lato a {min(sx, dx)} cm: "
                  f"è la parete, non un ostacolo")
            StaccaDallaParete(sx, dx)               # altrimenti il seguilinea ci torna contro e spinge
            return False
    print("Né ostacolo vicino né rampa: per sicurezza lo tratto come ostacolo")
    return True


def InseguitoreIA():
    global Immagine
    global FestaFatta
    global RottaArena
    global PosMem
    global VelCross
    global VelSl
    Centro_x=112
    center_x=112
    ErrPID=0
    ErrDeriv=0
    ErrIntegr=0
    Err_Last=0
    Direzione=''
    ContDisc = 0
    Disco=False
    UscitaLinea=False
    global ArenaEntrata
    ArenaEntrata = False                         # [FIX 117]
    err_filtr=0
    MargImm=0 
    start_timeSx = 0
    start_timeDx = 0
    i=0
    Incr_Ril=""
    LineePerse = 0         # [FIX 58] ricerche della linea fallite di fila
    pid_reset = True       # [FIX 4] azzera il PID alla prima lettura della linea
    t_pid_prec = time.time()
    # [FIX 22] aspetta il primo fotogramma della camera (evita crash con Immagine = None)
    while Immagine is None:
        time.sleep(0.05)
    RitaraturaAlloSwitch()                       # [FIX 120]
    Rwd.GetOnLed1()
    Rwd.GetOnLed2()
    PosMem = {}            # [FIX 21] (prima: PosVerde = PosRosso = PosPorta = None)
    global RiferimentoGriglia
    if RiferimentoGriglia is None:
        # [FIX 62] alla partenza il robot è appoggiato dritto sulla piastrella: la sua direzione dice
        # come sono orientate tutte le piastrelle del campo (a multipli di 90 gradi da questa)
        _, _, RiferimentoGriglia = Rwd.GetGyro()
    for i in range(2):
        sensori = Rwd.GetSensori()
        print('distanze', sensori['distanze'], "Posizione", sensori['imu'],"SW", sensori['switch'], "TILT", sensori['tilt'])
        time.sleep(0.2)

    while True:
        start_timeCiclo = time.time()
        #Immagine = WebCam.CamSL.capture_array()
        #cv2.imshow('Linea', Immagine)
        key = cv2.waitKey(1) & 0xFF
        time.sleep(0.01)
        ramo_linea = False     # [FIX 4] diventa True solo se in questo ciclo lavora il PID
        sensori = Rwd.GetSensori()
        log('distanze', sensori['distanze'], "Posizione", sensori['imu'],"SW", sensori['switch'], "TILT", sensori['tilt'])
        _,dFr,_= sensori['distanze']
        # [FIX 62] storico della direzione (ultimi 2 s): dice se il robot sta curvando e da che parte
        StoricoRotta.append((time.time(), sensori['imu'][2]))
        while StoricoRotta and time.time() - StoricoRotta[0][0] > 2.0:
            StoricoRotta.pop(0)
        # [FIX 23] ATTENZIONE AI NOMI: GetSensori()['imu'] restituisce (pitch, roll, heading).
        # Qui la variabile "roll" contiene quindi il BECCHEGGIO (salita/discesa)
        # e "pitch" il ROLLIO (inclinazione laterale). Il codice funziona, ma i nomi sono scambiati.
        roll, pitch,_ = sensori['imu']
        global ArenaDaRifareFino, UscitaArenaFatta
        if ArenaDaRifareFino and time.time() > ArenaDaRifareFino:
            ArenaDaRifareFino = 0.0                   # [FIX 133] l'ingresso non è arrivato: l'arena resta fatta
            UscitaArenaFatta = True
            print("Dopo la LoP l'ingresso dell'arena non è arrivato: l'arena resta fatta")
        if RaddrizzaSulleRuote():                     # [FIX 125] anche fuori dall'altalena, se dura
            pid_reset = True
            continue
        if ControllaAltalena():                       # [FIX 102]
            pid_reset = True
            continue
        if ControllaFineSalita(roll):                 # [FIX 138]
            pid_reset = True
            continue
        ContDisc=0
        if roll > 15:
            print("Dritto Inclinato0000000000000000")
            #Rwd.Dritto(VelSl,0.4)
            #Trasforma immagine tagliando la parte alta
            Crop = MascheraAlta(Immagine)   # [FIX 9]
        else:    
            Crop=Immagine
        cv2.imshow('Linea', Crop)
        '''
        _,tilt = Rwd.GetTilt()
        if tilt== 1 and not (roll >-10 and roll <10 and pitch > -10 and pitch < 10):
            print("tilt in azione")
            Rwd.Sterzo(-VelSl,0)
            time.sleep(0.6)
            Rwd.Stop()
        '''
        if roll >-10 and roll <10 and pitch > -10 and pitch < 10 :
            VelSl = Vel
            VelCross=RwdConf.VelCrs
        # [FIX 3] Prima: VelCross = int(VelCross*Alfa) -> VelCross moltiplicava SE STESSA
        # a ogni ciclo e in salita scendeva a zero (47 -> 14 -> 4 -> 1 -> 0).
        # Ora si parte sempre dal valore di configurazione RwdConf.VelCrs.
        elif roll >10:
            VelSl = int(Vel*RwdConf.AlfaVelSal)
            VelCross = int(RwdConf.VelCrs*RwdConf.AlfaCrosSal)
        elif roll < -10:
            VelSl = int(Vel*RwdConf.AlfaVelDis)
            VelCross = int(RwdConf.VelCrs*RwdConf.AlfaCrosDis)
        else:
            VelSl = int(Vel*RwdConf.AlfaVelDis)
            VelCross = int(RwdConf.VelCrs*RwdConf.AlfaVelDis)
        sensori = Rwd.GetSensori()
        _,dFrGrezzo,_= sensori['distanze']
        # [FIX 87] mediana delle ultime letture: una lettura isolata sotto 15 cm non ferma più il robot
        dFr = Rwd.FrontaleFiltrato()
        if 0 < dFrGrezzo < 15 and not (0 < dFr < 15):
            print(f"Laser frontale: lettura isolata {dFrGrezzo} cm ignorata (mediana {dFr} cm)")
        # [FIX 24] 0 = lettura non valida (sensore che non risponde o dati Arduino
        # persi), NON un ostacolo a 0 cm
        if 0 < dFr < 15:  #Ostacolo presente
            print("POSSIBILE OSTACOLO") 
            roll, _,_ = sensori['imu'] 
            # [FIX 56] prima: laser < 15 cm e robot in piano = ostacolo, sempre. Ma davanti a una rampa il
            # laser frontale (a circa 6 cm da terra) colpisce la salita a 14-15 cm mentre il robot è ancora
            # in piano: il robot faceva il giro dell'ostacolo intorno alla RAMPA. Ora ConfermaOstacolo()
            # avanza piano e decide: si avvicina fino a 8 cm = ostacolo, il robot si inclina = rampa.
            if roll >-9 and roll <9 and ConfermaOstacolo():
                print("OSTACOLO")  
                AggiraOstacolo()                    # [FIX 90] prima OstAutDet(-1): sempre a destra, anche contro una parete
                                  
            else:
                print("Non è un ostacolo (non sono in piano, rampa o laser disturbato): continuo")   # [FIX 87]
                Rwd.Sterzo(VelSl,0)
        else:
            Start_Decisione=time.time()
            if roll > 15: 
                print("Dritto Inclinato0000000000000000")
                #Rwd.Dritto(VelSl,0.4)
                #Trasforma immagine tagliando la parte alta
                Crop = MascheraAlta(Immagine)   # [FIX 9]
            else:    
                Crop=Immagine
            cv2.imshow('Linea', Crop)            
            Incr_Ril, confid, Centro_x, Img= WebCam.VerificaVerde(Crop)
            if (Incr_Ril in ("Sx", "Dx") and getattr(RwdConf, "FINE_SALITA_GUARDA", True)
                    and (roll > getattr(RwdConf, "VERDE_SALITA_GRADI", 10)
                         or (SalitaDa[0] is not None and roll > getattr(RwdConf, "FINE_SALITA_PIANO_GRADI", 8)))):
                # (anche tra 8 e 10 gradi, se la salita non è ancora finita: in cima alla rampa il simulatore vedeva il
                # verde a +9 e partiva il vecchio "VADO DRITTO POI GIRO")
                # [FIX 138] verde visto in salita: lo ricordo e continuo a SEGUIRE LA LINEA fino al piano
                verso_v = 1 if Incr_Ril == "Dx" else -1
                if VerdeInSalita[0] is None or VerdeInSalita[0][0] != verso_v:
                    print(f"Verde visto in salita a {'DESTRA' if verso_v > 0 else 'SINISTRA'}: lo ricordo e finisco "
                          f"la salita seguendo la linea")
                VerdeInSalita[0] = (verso_v, time.time())
                Incr_Ril = "Ln"
            #cv2.imshow('Linea', Crop)
            tempo_trascorsoCiclo = time.time()-Start_Decisione
            log("Tempo trascorso decisione: ",tempo_trascorsoCiclo)
            if Incr_Ril=="Sx":
                print ('IA           Incrocio          Sx Sx Sx Sx Sx: ', confid)
                roll, pitch,_ = sensori['imu']
                if roll >-10 and roll <10 and pitch > -10 and pitch < 10 :
                    CrosSx()
                    Crop=Immagine
                    Incr_Ril, confid, Centro_x, Img= WebCam.VerificaVerde(Crop)
                    if Incr_Ril=="Bi":
                        Rwd.Gira(25,VelCross)      # [FIX 44] prima Gira(10) + 0,2 s che girava ancora: circa 29 gradi
                        print("Correggo per bianco")
                elif roll > 10 and getattr(RwdConf, "VERDE_SALITA_AVANZA", True):
                    print("Verde in salita: avanzo sull'incrocio, poi giro a SINISTRA")     # [FIX 118]
                    SvoltaInDiscesa(-1)
                elif roll >10:
                    print("VADO DRITTO POI GIRO")
                    Rwd.Sterzo(VelSl,0)      #Sposta leggermente il robot
                    time.sleep(1.3)
                    #Rwd.Stop()
                    CrosSxIncl()
                elif roll < -10 and getattr(RwdConf, "VERDE_DISCESA_AVANZA", True):
                    print("Verde in discesa: avanzo sull'incrocio, poi giro a SINISTRA")   # [FIX 115]
                    SvoltaInDiscesa(-1)
                elif roll < -10:
                    print("INDIETRO DRITTO POI GIRO")
                    Rwd.Sterzo(-VelSl,0)      #Sposta leggermente il robot
                    time.sleep(0.6)
                    #Rwd.Stop()
                    CrosSxIncl()
                    Rwd.Sterzo(VelSl,0)      #Sposta leggermente il robot
                    time.sleep(0.3)
                    #Rwd.Stop()
                else: 
                    print("VADO DRITTO POI GIRO")
                    Rwd.Sterzo(VelSl,0)      #Sposta leggermente il robot
                    time.sleep(1)
                    #Rwd.Stop()
                    CrosSxIncl()
                    
            elif Incr_Ril=="Di":
                print ('IA-          Discontinuità      Di Di Di Di Di: ', confid) 
                # Verifica se siamo in salita, applico maschera alle prime SogMask righe dell'immagine
                if roll > 15:
                    print("MASCHERA IMMAGINE ALTA")
                    #Rwd.Dritto(VelSl,0.4)
                    #Trasforma immagine tagliando la parte alta
                    Crop = MascheraAlta(Immagine)   # [FIX 9]
                else:    
                    Crop=Immagine
                if roll > 15:
                    print("Non sono in piano, Probabile non sia Ingresso") 
                    Rwd.Sterzo(VelSl,0)    
                else:    
                    cv2.imshow('Linea', Crop)                
                    # [FIX 62] YOLO vede "Di" appena la fine della linea entra nell'immagine, quando il robot può
                    # essere ancora in curva (interruzione subito dopo una curva o una curva a U). La V23 si
                    # fermava lì, si allineava e partiva: dopo una U attraversava storta o di lato e finiva sulla
                    # fila vicina (campo contorto: LoP in tutte le gare). Ora prima segue il nastro piano fino
                    # alla sua fine (SeguiFinoAlVuoto), poi attraversa il vuoto dritto (AttraversaVuoto).
                    if RwdConf.GAP_SEGUI_FINO_AL_VUOTO:
                        SeguiFinoAlVuoto()
                        if ArgentoAllaFineDelNastro():        # [FIX 156]
                            if IngressoDopoArgento():
                                ArenaDaRifareFino = 0.0
                                UscitaLinea = True
                                ArenaEntrata = True
                                break
                            RecuperaLinea()
                        elif not AttraversaVuoto():
                            RecuperaLinea()
                    else:
                        AttraversaInterruzione()
                    # [FIX 57] Prima: una sterzata secca di 0,25 s e poi 0,9 s dritto ALLA CIECA, nella
                    # direzione in cui il robot si trovava. Se l'interruzione viene subito dopo una curva
                    # il robot è ancora storto: attraversava il vuoto di sbieco e sull'altopiano cadeva dal
                    # bordo (nel simulatore 14 cadute in 6 gare). Ora si allinea alla linea e poi va dritto
                    # tenendo la direzione col giroscopio finché ritrova la linea.
            elif Incr_Ril=="Dx":
                print ('IA            Incrocio         Dx Dx Dx Dx Dx:  ', confid)
                roll, _,_ = sensori['imu']
                if roll >-10 and roll <10 and pitch > -10 and pitch < 10 :
                    CrosDx()
                    Crop=Immagine
                    Incr_Ril, confid, Centro_x, Img= WebCam.VerificaVerde(Crop)
                    if Incr_Ril=="Bi":
                        Rwd.Gira(-25,VelCross)      # [FIX 44] prima Gira(-10) + 0,2 s che girava ancora: circa 29 gradi
                        print("Correggo per bianco")
                elif roll > 10 and getattr(RwdConf, "VERDE_SALITA_AVANZA", True):
                    print("Verde in salita: avanzo sull'incrocio, poi giro a DESTRA")     # [FIX 118]
                    SvoltaInDiscesa(1)
                elif roll >10:
                    print("VADO DRITTO POI GIRO")
                    Rwd.Sterzo(VelSl,0)      #Sposta leggermente il robot
                    time.sleep(1.3)
                    #Rwd.Stop()
                    CrosDxIncl()
                elif roll < -10 and getattr(RwdConf, "VERDE_DISCESA_AVANZA", True):
                    print("Verde in discesa: avanzo sull'incrocio, poi giro a DESTRA")     # [FIX 115]
                    SvoltaInDiscesa(1)
                elif roll < -10:
                    print("INDIETRO DRITTO POI GIRO")
                    Rwd.Sterzo(-VelSl,0)      #Sposta leggermente il robot
                    time.sleep(0.7)
                    #Rwd.Stop()
                    CrosDxIncl()
                    Rwd.Sterzo(VelSl,0)      #Sposta leggermente il robot
                    time.sleep(0.4)
                    #Rwd.Stop()

                else:
                    print("VADO DRITTO POI GIRO")
                    Rwd.Sterzo(VelSl,0)      #Sposta leggermente il robot
                    time.sleep(1)
                    #Rwd.Stop()
                    CrosDxIncl()

            elif Incr_Ril=="Fr" and ConfermaDietrofront():    # [FIX 79] se non è confermato: seguilinea (else)
                print ('IA        Incrocio             Fr Fr Fr Fr Fr : ', confid)
                roll, pitch,_ = sensori['imu']
                if roll >-10 and roll <10 and pitch > -10 and pitch < 10 :
                    CrosFF() 
                elif roll >10:
                    print("VADO DRITTO POI GIRO")
                    Rwd.Sterzo(VelSl,0)      #Sposta leggermente il robot
                    time.sleep(1.6)
                    #Rwd.Stop()
                    CrosFF()
                elif roll < -10:
                    print("INDIETRO DRITTO POI GIRO")
                    Rwd.Sterzo(-VelSl,0)      #Sposta leggermente il robot
                    time.sleep(0.7)
                    #Rwd.Stop()
                    CrosFF()
                elif pitch >10:
                    print("GIRO Orario")
                    CrosFFIncl(Verso=1)                
                elif pitch < -10:
                    print("GIRO Antiorario")
                    CrosFFIncl(Verso=-1)
                else:
                    print("VADO DRITTO POI GIRO")
                    Rwd.Sterzo(VelSl,0)      #Sposta leggermente il robot
                    time.sleep(1)
                    #Rwd.Stop()
                    CrosFF() 
            elif Incr_Ril=="In" and time.time() >= ArgentoIgnoraFino:   # [FIX 81] se no: seguilinea (else)
                global UltimoArgento
                UltimoArgento = time.time()                 # [FIX 75]
                # [FIX 33] INGRESSO NELL'ARENA: prima si CONFERMA la striscia argento da fermi,
                # poi si entra dritti tenendo la direzione con il giroscopio.
                # Prima: il robot avanzava 0,5 s e SOLO DOPO ricontrollava la striscia. La camera
                # della linea (alta 8,3 cm) vede pochi centimetri davanti: dopo l'avanzamento la
                # striscia era già sotto il robot, la conferma falliva ("Inclinazione Arena"),
                # il robot riprendeva a seguire il bianco ed entrava storto contro la barriera.
                # Inoltre le correzioni Sterzo(±35) per 0,05 s erano troppo brevi per fare effetto.
                # [FIX 46] tutti i controlli e l'ingresso sono ora nella funzione TrovaIngressoArena
                if UscitaArenaFatta and getattr(RwdConf, "ARENA_UNA_VOLTA", False):
                    # [FIX 66] SCATOLA NERA 23/10, secondo 596: uscito dall'arena, dopo un'interruzione il
                    # robot ha ritrovato la linea girando di 60 gradi, è tornato indietro ed è RIENTRATO
                    # nell'arena. L'arena c'è una volta sola: se la striscia argento è confermata vuol dire
                    # che sto tornando indietro sulla linea, quindi faccio dietrofront.
                    if TrovaIngressoArena(roll, entra=False):
                        global UltimoDietrofront
                        # [FIX 98] Scatola nera 05/11 ore 15:12, secondi 470-493: qui il robot restava fermo 23 s
                        # perché Gira(180) non girava (FIX 97). Ora il dietrofront si fa una volta; se entro
                        # DIETROFRONT_PAUSA_S rivede l'argento, la striscia non va presa sul serio: la scarta e
                        # continua (dopo l'arena il robot non entra comunque più: ARENA_UNA_VOLTA).
                        if time.time() - UltimoDietrofront > getattr(RwdConf, "DIETROFRONT_PAUSA_S", 30):
                            UltimoDietrofront = time.time()
                            print("Striscia argento ma l'arena è già fatta: sto tornando indietro, faccio dietrofront")
                            Rwd.Gira(180, VelArena)
                            Rwd.Stop()
                        else:
                            ScartaArgento("argento di nuovo dopo il dietrofront: lo ignoro")
                            Rwd.Sterzo(VelSl, 0)
                            time.sleep(0.3)
                        pid_reset = True
                        continue
                    Rwd.Sterzo(VelSl,0)
                    continue
                if TrovaIngressoArena(roll):
                    if ArenaDaRifareFino:
                        print("Rientro nell'arena dopo la LoP: la rifaccio con la ricerca libera")
                    ArenaDaRifareFino = 0.0                  # [FIX 133]
                    UscitaLinea=True
                    ArenaEntrata = True              # [FIX 117]
                    break
                Rwd.Sterzo(VelSl,0)
            elif Incr_Ril=="Ro":
                Rwd.Stop()
                time.sleep(0.5)
                Rwd.Sterzo(VelSl,0)
                time.sleep(0.1)
                Rwd.Stop()
                time.sleep(0.1)
                #Immagine = WebCam.CamSL.capture_array()

                if roll > 15:
                    print("Maschero immagine")
                    #Rwd.Dritto(VelSl,0.4)
                    #Trasforma immagine tagliando la parte alta
                    Crop = MascheraAlta(Immagine)   # [FIX 9]
                else:    
                    Crop=Immagine
                cv2.imshow('Linea', Crop)

                Incr_Ril, confid, Centro_x, Img= WebCam.VerificaVerde(Crop)
                if Incr_Ril=="Ro" and getattr(RwdConf, "ARRIVO_SULLA_ROSSA", True):
                    # [FIX 127] arrivo: SOPRA la linea rossa, fermo ARRIVO_FERMO_S, poi la festa, poi fermo fino allo switch
                    print ('IA     STOP                 RO RO RO RO RO: ', confid)
                    SullaLineaRossa()
                    if FermoSullaRossa() and RwdConf.FESTA and not FestaFatta:
                        Festeggia()
                        FestaFatta = True
                    if (UscitaArenaFatta or ArenaDaRifareFino) and getattr(RwdConf, "FERMO_DOPO_ARRIVO", True):   # [FIX 133]
                        print("GARA FINITA: resto fermo sulla linea rossa (spegnete lo switch)")
                        while Rwd.GetSwitch()['sw_sof']:
                            Rwd.Stop()
                            time.sleep(0.2)
                    time.sleep(1)
                elif Incr_Ril=="Ro":
                    print ('IA     STOP                 RO RO RO RO RO: ', confid)
                    if roll >-10 and roll <10 and pitch > -10 and pitch < 10 :
                        time.sleep(0.5)
                        Rwd.Stop() 
                    else:
                        Rwd.Sterzo(VelSl,60)
                        time.sleep(0.5)
                        Rwd.Stop()
                    if RwdConf.FESTA and not FestaFatta:   # [FIX 32] una sola festa per run
                        Festeggia()
                        FestaFatta = True
                    if UscitaArenaFatta and getattr(RwdConf, "FERMO_DOPO_ARRIVO", True):
                        # [FIX 95] GARA FINITA: arena fatta e linea rossa, il robot resta fermo finché si spegne lo switch.
                        # Scatola nera 05/11 (V33): dopo la festa (286,7 s) ripartiva, scendeva di nuovo la rampa e
                        # rivedeva l'ingresso dell'arena 16 volte ("faccio dietrofront").
                        # prima avanzo ancora un poco: il robot si fermava a pochi cm PRIMA della linea rossa (Shuri, batteria
                        # del 03/11: "si ferma 1 cm prima della piastrella d'arrivo") e così la supera con le ruote
                        Rwd.Dritto(VelSl, getattr(RwdConf, "AVANZA_ARRIVO_S", 1.0), ruota=False)
                        Rwd.Stop()
                        print("GARA FINITA: resto fermo sulla linea rossa (spegnete lo switch)")
                        while Rwd.GetSwitch()['sw_sof']:
                            Rwd.Stop()
                            time.sleep(0.2)
                    time.sleep(10)
                    #Rwd.Gira(180, VelCross)#
                    #time.sleep(0.6)#
                    

            elif Incr_Ril=="Bi" and RwdConf.RECUPERO_SICURO:
                # [FIX 58] LINEA PERSA, ricerca SICURA. Prima: girava di 25° da una parte e di 50°
                # dall'altra e, appena vedeva del nero, andava avanti alla cieca; se non vedeva niente
                # arretrava 0,7 s e ripartiva. Vicino a un bordo rialzato andare avanti senza linea
                # vuol dire cadere. Ora il robot cerca la linea SENZA andare mai avanti: prima ruota sul
                # posto (ventaglio di angoli col giroscopio), poi torna indietro sulla strada già fatta.
                print ('IA         BIANCO               Bi Bi Bi Bi Bi: ')
                # [FIX 75] Linea finita poco dopo aver visto l'argento: quasi sicuramente sono all'ingresso
                # dell'arena e la conferma da fermo non è riuscita (a metà curva la striscia era sul bordo
                # dell'immagine). Prima il robot cercava la linea, tornava indietro e prendeva una linea
                # fuori sequenza (simulatore V27, pista lunga). Ora riprova l'ingresso.
                if (UltimoArgento and time.time() - UltimoArgento < RwdConf.ARGENTO_RECENTE_S
                        and not UscitaArenaFatta and IngressoDopoArgento()):
                    ArenaDaRifareFino = 0.0          # [FIX 133]
                    UscitaLinea = True
                    ArenaEntrata = True              # [FIX 117]
                    break
                if RecuperaLinea():
                    LineePerse = 0
                else:
                    LineePerse += 1
                    if LineePerse >= 2:
                        print("Linea non ritrovata: resto fermo, il capitano può chiamare la LoP")
                        Rwd.Stop()
                        time.sleep(1.0)
            elif Incr_Ril=="Bi":
                print ('IA         BIANCO               Bi Bi Bi Bi Bi: ') 
                # Cerchiamo la linea a destra
                Rwd.Gira(-25,VelCross) 
                FotogrammaNuovo()          # [FIX 44] immagine scattata a robot fermo
                #time.sleep(0.45)
                #Rwd.Stop()
                #Immagine = WebCam.CamSL.capture_array()

                if roll > 15:
                    print("Mashero immagine")
                    #Rwd.Dritto(VelSl,0.4)
                    #Trasforma immagine tagliando la parte alta
                    Crop = MascheraAlta(Immagine)   # [FIX 9]
                else:    
                    Crop=Immagine
                cv2.imshow('Linea', Crop)

                Incr_Ril, confid, Centro_x, Img= WebCam.VerificaVerde(Crop)
                
                if Incr_Ril != "No" and Incr_Ril != "Bi":  # Trovata linea a Destra
                    Rwd.Sterzo(VelSl,0)
                    time.sleep(0.1)
                else:                       # Non trovata a destra Guarda a sinistra
                    Rwd.Gira(50,VelCross)
                    FotogrammaNuovo()      # [FIX 44] immagine scattata a robot fermo
                    #time.sleep(0.85)
                    #Rwd.Stop()
                    #Immagine = WebCam.CamSL.capture_array()
                    # Carico immagine per cercare riga a sinistra
                    if roll > 15:
                        print("Maschero immagine")
                        #Rwd.Dritto(VelSl,0.4)
                        #Trasforma immagine tagliando la parte alta
                        Crop = MascheraAlta(Immagine)   # [FIX 9]
                    else:    
                        Crop=Immagine
                    cv2.imshow('Linea', Crop)

                    Incr_Ril, confid, Centro_x, Img= WebCam.VerificaVerde(Crop)
                    
                    if Incr_Ril != "No" and Incr_Ril != "Bi":  # Riga trovata a sinistra
                        Rwd.Sterzo(VelSl,0)
                        time.sleep(0.2)
                    else:                       # Non trovata mi riposiziono centralmente
                        Rwd.Gira(-25,VelCross)
                        #time.sleep(0.50)
                        #Rwd.Stop()
                        #time.sleep(0.2)
                        Rwd.Sterzo(-VelSl,0)    # Torno indietro per ripartire
                        time.sleep(0.7)
                        #Rwd.Stop() 

            else:       #elif Incr_Ril=="Ln":  # Non abbiamo casi particolari ma la linea
                if roll > 15:
                    print("Maschero immagine")
                    Crop = MascheraAlta(Immagine)   # [FIX 9]
                else:    
                    Crop=Immagine
                cv2.imshow('Linea', Crop)
                # [FIX 59] incrocio senza verde: attraversarlo dritto invece di seguire il baricentro
                verde_ricordato = (VerdeInSalita[0] is not None and          # [FIX 138] c'è un verde, non è
                                   time.time() - VerdeInSalita[0][1] < getattr(RwdConf, "VERDE_SALITA_RICORDO_S", 10.0))
                if RwdConf.INCROCI_DRITTI and not verde_ricordato and IncrocioDritto(Crop):   # "senza verde"
                    pid_reset = True
                    continue
                # Determino l'errore di posizionamento rispetto alla linea ideale
                Disco,err_Corr=WebCam.CalcolaErrore(Crop)
                forte = getattr(RwdConf, "OSCILLA_ERR", 140)       # [FIX 141]
                segno_o = 2 if Disco == "BusterDx" else -2 if Disco == "BusterSx" else (    # 2 = spinta (booster)
                    1 if err_Corr > forte else -1 if err_Corr < -forte else 0)
                if ControllaOscillazione(segno_o):
                    pid_reset = True
                    continue
                if Disco == "BusterDx":
                    BoosterDx()
                elif Disco == "BusterSx":
                    BoosterSx()
                else:
                    # ===== PID SEGUILINEA =====  [FIX 4]
                    ramo_linea = True
                    adesso = time.time()
                    if pid_reset:
                        # Dopo un incrocio, un ostacolo o all'avvio si riparte da zero:
                        # niente integrale "vecchio" e niente derivata falsata
                        ErrIntegr = 0
                        Err_Last = err_Corr
                        t_pid_prec = adesso
                        pid_reset = False
                    DeltaT = max(adesso - t_pid_prec, 0.01)   # tempo VERO tra due calcoli del PID
                    t_pid_prec = adesso
                    ErrIntegr += err_Corr*DeltaT
                    # anti-windup: l'integrale non può crescere all'infinito
                    ErrIntegr = max(-RwdConf.IntegrMax, min(RwdConf.IntegrMax, ErrIntegr))
                    # derivata = (errore ATTUALE - errore PRECEDENTE) / dt
                    # (prima era al contrario e il termine D amplificava le oscillazioni)
                    ErrDeriv = (err_Corr - Err_Last) / DeltaT
                    err_PID = (Kp * err_Corr) + (Ki * ErrIntegr) + (Kd * ErrDeriv)
                    Err_Last=err_Corr
                    log('IA         Seguilinea           Ln Ln Ln Ln Ln: ', err_PID)
                    # Kp NON va moltiplicato di nuovo qui (prima: err_PID*Kp)
                    if roll >-10 and roll <10 and pitch > -10 and pitch < 10 :
                        Rwd.Sterzo(VelSl,err_PID)
                    elif roll >10:
                        Rwd.Sterzo(VelSl,err_PID*RwdConf.AlfaCorSal)
                    elif roll < -10:
                        Rwd.Sterzo(VelSl,err_PID*RwdConf.AlfaCorDis)
                    else:
                        Rwd.Sterzo(VelSl,err_PID*RwdConf.AlfaCorDis)

        if not ramo_linea:
            pid_reset = True   # [FIX 4] in questo ciclo c'è stata una manovra: al prossimo tratto di linea il PID riparte pulito
        tempo_trascorsoCiclo = time.time()-start_timeCiclo
        log("Oggi: ", datetime.now(),"Tempo Ciclo: ", tempo_trascorsoCiclo)
        sensori = Rwd.GetSensori()
        _,SwSf = sensori['switch'] 
        if not SwSf and not UscitaLinea and getattr(RwdConf, "SWITCH_CONFERMA", True) and not SwitchConfermatoSpento():
            SwSf = True                              # [FIX 117] disturbo di un attimo: il seguilinea continua
        if (cv2.waitKey(1) & 0xFF == ord('q')) or not SwSf or UscitaLinea:
            Rwd.GetOffLed1()
            break
        time.sleep(0.01)
    Rwd.GetOffLed1()
    Rwd.GetOffLed2()  
  
def AccostaTriangolo():
    # [FIX 54] Si avvicina PIANO al bordo del triangolo tenendo la direzione col giroscopio, finché il laser
    # frontale legge SCARICO_CM oppure finché il robot non avanza più (sta già toccando il bordo).
    # Così la pallina, aprendo la pinza, cade DENTRO il triangolo.
    # [FIX 181] V33, seme 2000, urto a 321,51 s. Margine per l'inerzia dopo lo stop.
    arresto = RwdConf.SCARICO_CM
    if getattr(RwdConf, "SCARICO_GRADUALE", False):
        arresto += getattr(RwdConf, "SCARICO_MARGINE_CM", 1)
    _, _, rotta = Rwd.GetGyro()
    for tentativo in range(3):
        t0 = time.time()
        storico = []
        fermo = False
        while time.time() - t0 < 2.5:
            _, dFr, _ = LaserVeri()
            if dFr <= arresto:
                break
            storico = (storico + [dFr])[-6:]
            if len(storico) == 6 and dFr < 12 and max(storico) - min(storico) < 1:
                fermo = True                           # da 0,6 s non mi avvicino: sono contro qualcosa
                break
            Rwd.Dritto(int(VelArena * 0.5), 0.1, heading_ref=rotta)
        Rwd.Stop()
        # [FIX 77] Fermo ancora lontano dal triangolo con un fianco attaccato al muro: è lo spigolo del robot
        # contro il muro, non il triangolo (simulatore V27: muso a 10 cm, pallina caduta 4 cm fuori). Arretro,
        # mi stacco di qualche cm dal muro e riprovo.
        dSx, dFr, dDx = LaserVeri()
        if dFr <= RwdConf.SCARICO_CM + 3 or min(dSx, dDx) > 8 or tentativo == 2:
            break
        via = 1 if dSx < dDx else -1                   # muro a sinistra: mi stacco verso destra
        print(f"Triangolo a {dFr} cm ma un fianco tocca il muro: mi stacco e riprovo")
        Rwd.Dritto(-int(VelArena * 0.5), 0.6, heading_ref=rotta)
        Rwd.RuotaVerso((rotta + via * 25) % 360, tolleranza=3, timeout=2.0)
        Rwd.Dritto(int(VelArena * 0.5), 0.5, heading_ref=(rotta + via * 25) % 360)
        Rwd.RuotaVerso(rotta, tolleranza=3, timeout=2.0)
        Rwd.Stop()
    _, dFr, _ = LaserVeri()
    print(f"Accostato al triangolo: muso a {dFr} cm dal bordo")
    if RwdConf.RETRO_SCARICO_S > 0:
        Rwd.Sterzo(-VelArena, 0)
        time.sleep(RwdConf.RETRO_SCARICO_S)
        Rwd.Stop()


def ScaricaPalla(TipoAzione): #Tipo Azione corrisponde a triVerde(1) TriRosso(2) Uscita(3)
    global PosMem
    max_area = 0
    center_x = 112
    center_y = 112
    tipo = "" 
    frame = None
    ContaGiro = 0
    i=0
    print("Cerco Elemento", TipoAzione)
    GiraVersoMemoria(TipoAzione)   # [FIX 21]
    time.sleep(0.1)    
    centrature = 0                 # [FIX 83] quante volte mi sono già girato verso un triangolo visto di lato
    while True:
        sensori = Rwd.GetSensori()
        _,SwSf=sensori['switch']
        if cv2.waitKey(1) == ord('q') or not SwSf:
            break
        #Rwd.Pinza(110)
        ImmArena = WebCam.CamAr.capture_array()
        array = cv2.resize(ImmArena, (224, 224), interpolation=cv2.INTER_AREA)
        cv2.imshow('Linea', array)
        cv2.waitKey(1)
        closest_box, area, centro_x, centro_y, tipo, frame = WebCam.CercaPortaTri(array, TipoAzione)
        cv2.imshow('Linea', frame)
        if (cv2.waitKey(1) & 0xFF == ord('q')): 
            break
        sensori = Rwd.GetSensori()
        _,dFr,_=sensori['distanze'] 
        if closest_box:
            MemorizzaPosizione(tipo)   # [FIX 21]
                
        if closest_box and tipo == TipoAzione: # Trovato triangolo verde o rosso    
            print("Distanza triangolo: ", dFr)
            # [FIX 83] SCARICO SOLO CON IL TRIANGOLO DAVANTI. Shuri, pista lunga seme 2, secondo 267: dopo la presa
            # il robot si è girato verso la direzione ricordata del triangolo, lo ha visto sul BORDO destro
            # dell'immagine e il laser frontale leggeva 16 cm... ma era il MURO accanto al triangolo. Sotto i 17 cm
            # il codice scaricava subito (anche nel ramo che stava ancora sterzando verso il triangolo): pallina
            # lasciata 5 cm fuori, contata come salvata, poi la nera portata prima delle due vive (-1032 punti).
            # Ora: se il muro è vicino e il triangolo non è al centro dell'immagine, arretro e mi giro verso il
            # triangolo (angolo dai pixel, come per le palline: FIX 30) prima di scaricare.
            gradi_tri = (centro_x - center_x) * RwdConf.GradiPerPixelArena
            if dFr < 17 and abs(centro_x - center_x) > RwdConf.SCARICO_CENTRO_PX and centrature < 4:
                centrature += 1
                print(f"Triangolo di lato ({gradi_tri:+.0f} gradi) e muro a {dFr} cm: arretro e mi giro verso il triangolo")
                Rwd.Stop()
                Rwd.Dritto(-int(VelArena * 0.7), RwdConf.SCARICO_ARRETRA_S)
                Rwd.Stop()
                _, _, hd_ora = Rwd.GetGyro()
                Rwd.RuotaVerso((hd_ora + gradi_tri) % 360, tolleranza=3, timeout=3.0)
                Rwd.Stop()
                continue
            if dFr > 14:
                if centro_x < (center_x-10):
                    Rwd.Sterzo(VelArena, -60)
                    #time.sleep(0.05)
                    #Rwd.Stop()
                
                elif centro_x > (center_x+10):
                    Rwd.Sterzo(VelArena, 60)
                    #time.sleep(0.05)
                    #Rwd.Stop()
                    
                else:
                    Rwd.Sterzo(VelArena, 0)
                    #time.sleep(0.5)
                    #Rwd.Stop()
                
            elif not getattr(RwdConf, "SCARICO_GRADUALE", False):
                # [FIX 181] Con l'accostamento graduale si passa direttamente al laser qui sotto.
                # V33, seme 2002, urto a 260,08 s durante gli 1,3 s di avanzamento a tempo.
                Rwd.Stop()
                print("Scarico Palla")
                Rwd.Sterzo(VelArena,0)
                time.sleep(1.3) 
                Rwd.Stop()
                ImmArena = WebCam.CamAr.capture_array()
                array = cv2.resize(ImmArena, (224, 224), interpolation=cv2.INTER_AREA)
                cv2.imshow('Linea', array)
                cv2.waitKey(1)
                closest_box, area, centro_x, centro_y, tipo, frame = WebCam.CercaPortaTri(array, TipoAzione)
                cv2.imshow('Linea', frame)
                dSx,dFr,dDx=Rwd.Distanze()
                if dSx < 18:                    #or centro_x: > (center_x+10):
                    Rwd.Sterzo(-VelArena,0)
                    time.sleep(0.6)
                    Rwd.Gira(20,VelArena)
                    Rwd.Sterzo(VelArena,-60)
                    time.sleep(1.5) 
                    Rwd.Stop() 
                elif dDx < 18:                  # or centro_x < (center_x-10):
                    Rwd.Sterzo(-VelArena,0)
                    time.sleep(0.6)
                    Rwd.Gira(-20,VelArena)
                    Rwd.Sterzo(VelArena,60)
                    time.sleep(1.5) 
                    Rwd.Stop() 
            sensori = Rwd.GetSensori()
            _,dFr,_=sensori['distanze']
            if dFr < 17:        
                print("Scarico Palla")
                AccostaTriangolo()             # [FIX 54] prima: avanti 1,3 s a tempo e indietro 0,4 s
                if getattr(RwdConf, "CUOPPO", True) and getattr(RwdConf, "SCARICO_DI_SCHIENA", True):
                    MostraLaSchiena()          # [FIX 165]
                SvuotaPinza()
                time.sleep(1)
                
                
                #Rwd.Stop()
                break
        else:
            ContaGiro +=1
            i +=1
            print("Nessun Triangolo Verde.")

            if ContaGiro < 10*i:
                Rwd.Sterzo(int(VelArena), 80) 
                if i>3:
                    i=1
            else:
                sensori = Rwd.GetSensori()
                _,dFr,_=sensori['distanze']    
                if dFr > 20:
                    Rwd.Sterzo(VelArena,0)
                    time.sleep(0.5)
                    #Rwd.Stop()
                else: 
                    Rwd.Sterzo(-VelArena,0)
                    time.sleep(0.4)
                ContaGiro=0
        #cv2.imshow('Linea', frame)
        sensori = Rwd.GetSensori()
        _,SwSf=sensori['switch']           
        if cv2.waitKey(1) == ord('q') or not SwSf:
            break
    
    cv2.destroyAllWindows()

def TrovaUscitaIA(TipoAzione): #Tipo Azione corrisponde a triVerde(1) TriRosso(2) Uscita(3)
    global PosMem
    global Immagine
    max_area = 0
    center_x = 112
    center_y = 112
    tipo = "" 
    frame = None
    ContaGiro = 0
    CordYArrivo=110
    Rwd.GetOnLed1()
    Rwd.GetOnLed2()      
    i=0
    print("Cerco Elemento", TipoAzione)
    GiraVersoMemoria(TipoAzione)   # [FIX 21]
    time.sleep(0.1)    
    Verso=1
    storico = []    # [FIX 26] (tempo, direzione) degli ultimi 2 secondi di ricerca
    rotta_porta = None  # [FIX 34] direzione assoluta della porta (dal giroscopio + posizione nell'immagine)
    blocchi = 0                 # [FIX 38] quante volte si è incastrato
    perimetro_fatto = False     # [FIX 38] il giro dei muri si fa una volta sola (poi decide di nuovo la camera)
    t_inizio = time.time()
    while True:
        # [FIX 39] Se la camera linea vede la striscia NERA sotto il muso, siamo sull'uscita: si esce.
        # Prima il robot ci passava vicino o sopra mentre cercava la porta con la camera dell'arena
        # e non se ne accorgeva.
        cosa, angolo = GuardaPavimento(apertura_davanti=False)
        if cosa == "nero":
            EsciSullaStriscia(angolo)
            break
        # [FIX 38] se con la camera non trova l'uscita entro TempoMaxRicercaPorta, giro dei muri
        if not perimetro_fatto and time.time() - t_inizio > RwdConf.TempoMaxRicercaPorta:
            perimetro_fatto = True
            print("Uscita non trovata con la camera: cerco lungo i muri")
            if PerimetroUscita(Verso, davanti_al_muro=False):
                break
        sensori = Rwd.GetSensori()
        _,SwSf=sensori['switch']
        if cv2.waitKey(1) == ord('q') or not SwSf:
            break
        #Rwd.Pinza(110)
        ImmArena = WebCam.CamAr.capture_array()
        array = cv2.resize(ImmArena, (224, 224), interpolation=cv2.INTER_AREA)
        cv2.imshow('Linea', array)
        cv2.waitKey(1)
        closest_box, area, centro_x, centro_y, tipo, frame = WebCam.CercaPortaTri(array, TipoAzione)
        cv2.imshow('Linea', frame)
        if (cv2.waitKey(1) & 0xFF == ord('q')): 
            break
        sensori = Rwd.GetSensori()
        _,dFr,_=sensori['distanze'] 
        if closest_box:
            MemorizzaPosizione(tipo)   # [FIX 21]
                
        if closest_box and tipo == TipoAzione: # Trovato triangolo verde o rosso    
            print("Posizione Altezza Porta: ", centro_y)
            if centro_y < CordYArrivo:
                _, _, hd = Rwd.GetGyro()     # [FIX 34] da lontano la porta è tutta nell'immagine:
                rotta_porta = (hd + (centro_x - center_x) * RwdConf.GradiPerPixelArena) % 360   # direzione affidabile
                if centro_x < (center_x-10):
                    Rwd.Sterzo(VelArena, -45)
                    #time.sleep(0.05)
                    #Rwd.Stop()
                
                elif centro_x > (center_x+10):
                    Rwd.Sterzo(VelArena, 45)
                    #time.sleep(0.05)
                    #Rwd.Stop()
                    
                else:
                    Rwd.Sterzo(VelArena, 0)
                    #time.sleep(0.5)
                    #Rwd.Stop()
                
            else:
                # [FIX 34] ARRIVATO ALLA PORTA (sostituisce la vecchia manovra a tempo e il FIX 25)
                Rwd.Stop()
                print("Arrivato alla porta")
                # [FIX 48] TOLTO il controllo "è l'ingresso?" fatto qui con VerificaVerde sull'immagine della
                # camera ARENA: è il modello della camera LINEA, addestrato su altre immagini, e poteva dire
                # "argento" anche davanti all'uscita facendo partire il giro dei muri. Ora l'argento lo
                # controlla la camera linea, sul pavimento, mentre il robot si avvicina alla porta
                # (AvvicinatiAllaPorta) e mentre esce (EsciControllando). Se è l'ingresso, EsciDallaPorta
                # restituisce "ingresso" e il robot fa quello che faceva prima: giro dei muri.
                if True:
                    if rotta_porta is None:
                        _, _, hd = Rwd.GetGyro()
                        rotta_porta = (hd + (centro_x - center_x) * RwdConf.GradiPerPixelArena) % 360
                    if getattr(RwdConf, "USCITA_CAMERA_ESCI_BENE", True):
                        # [FIX 154] SCATOLA NERA 01/12 11:35 (V63), 474-483 s: "Arrivato alla porta", "Uscito storto",
                        # "Uscita confermata" in 1,3 s, poi il seguilinea dentro la porta ha preso la linea che va
                        # all'ingresso. Qui si chiamava EsciDallaPorta(rotta_porta, TipoAzione): dalla V38 (FIX 103)
                        # EsciDallaPorta vuole (rotta, DURATA) e TipoAzione vale 0, cioè 0 secondi di uscita, senza
                        # guardare il pavimento. Ora si esce come dal giro dei muri: avanti guardando il pavimento
                        # (argento = ingresso, si torna dentro; nero = uscita, ci si squadra e si passa la porta).
                        esito_u = EsciControllando(rotta_porta, RwdConf.TempoUscitaPorta)
                        esito = "ingresso" if esito_u == "ingresso" else esito_u != "bloccato"
                    else:
                        esito = EsciDallaPorta(rotta_porta, TipoAzione)
                    if esito == "ingresso":
                        # [FIX 46] uscendo ha visto la striscia ARGENTO: era l'ingresso ed è già tornato dentro
                        _, _, hd = Rwd.GetGyro()
                        PorteScartate.append(hd)
                        PosMem.pop(TipoAzione, None)
                        print("Era l'INGRESSO: cerco l'uscita lungo i muri")
                        if PerimetroUscita(Verso, davanti_al_muro=True):
                            break
                        rotta_porta = None
                        continue
                    if esito:
                        break
                    print("Uscita non riuscita: riprendo la ricerca della porta")
                    rotta_porta = None
        else:    
            ContaGiro +=1
            i +=1
            print("Nessun Triangolo Verde.")

            # [FIX 26] ANTI-BLOCCO: il robot sta cercando ruotando, ma se in 1,5 s la direzione
            # cambia meno di 6 gradi vuol dire che è incastrato (per esempio contro uno stipite,
            # dove il laser frontale centrale "vede" libero attraverso l'apertura).
            _,_,hd = Rwd.GetGyro()
            adesso = time.time()
            storico.append((adesso, hd))
            storico = [s for s in storico if adesso - s[0] < 2.0]
            if adesso - storico[0][0] > 1.5 and max(abs(angle_difference(s[1], hd)) for s in storico) < 6:
                print("BLOCCATO: torno indietro e giro")
                blocchi += 1                                  # [FIX 38]
                if blocchi >= 2 and not perimetro_fatto:
                    perimetro_fatto = True
                    print("Bloccato due volte: cerco l'uscita lungo i muri")
                    if PerimetroUscita(Verso, davanti_al_muro=True):
                        break
                Rwd.Sterzo(-VelArena,0)
                time.sleep(0.8)
                Rwd.Stop()
                Rwd.Gira(Verso*70, VelArena)
                storico = []
                ContaGiro = 0
                continue

            if ContaGiro < 10*i:
                Rwd.Sterzo(int(VelArena)*0.7, Verso*70) 
                if i%3==0:
                    i=1
                    
            else:
                sensori = Rwd.GetSensori()
                _,dFr,_=LaserVeri()       # [FIX 48] laser a 0 = spazio libero, non muro
                if dFr > 20:
                    if i%2==0:
                        Rwd.Sterzo(VelArena,0)
                        time.sleep(1.3)
                        #Rwd.Stop()
                    else:
                        Rwd.Sterzo(VelArena,0)
                        time.sleep(0.7)
                        #Rwd.Stop()
                        
                else: 
                    Rwd.Sterzo(-VelArena,0)
                    time.sleep(0.7)
                ContaGiro=0
            #if i%2==0:
            #    Verso=-1*Verso                
        #cv2.imshow('Linea', frame)
        sensori = Rwd.GetSensori()
        _,SwSf=sensori['switch']           
        if cv2.waitKey(1) == ord('q') or not SwSf:
            break
    Rwd.GetOffLed1()
    Rwd.GetOffLed2()    
    cv2.destroyAllWindows()



def TrovaUscita(): # NON USATA dal main (sostituita da TrovaUscitaIA)
    global PosMem
    ParSX = False
    ParDX = False
    max_area = 0
    center_x = 112
    center_y = 112
    tipo = "" 
    frame = None
    ContaGiro = 0
    TipoAzione=0
    #Rwd.Sterzo(-VelArena,0)
    #time.sleep(0.4) 
    #Rwd.Gira(180,VelArena)
    #time.sleep(1)
    Rwd.Sterzo(VelArena,0)
    time.sleep(2) 
    Rwd.Stop() 
    Rwd.GetOnLed1()
    Rwd.GetOnLed2()
    print("Cerco Elemento", TipoAzione)
    trovato = False
    i=0
    Verso=1
    GiraVersoMemoria(0)   # [FIX 21]
    while True:
        sensori = Rwd.GetSensori()
        _,SwSf=sensori['switch']
        if cv2.waitKey(1) == ord('q') or not SwSf:
            break
        #Rwd.Pinza(110)
        Immagine = WebCam.CamAr.capture_array()
        array = cv2.resize(Immagine, (224, 224), interpolation=cv2.INTER_AREA)
        cv2.imshow('Linea', array)
        cv2.waitKey(1)
        closest_box, area, centro_x, centro_y, tipo, frame = WebCam.CercaPortaTri(Immagine, TipoAzione)
            ######
        sensori = Rwd.GetSensori()
        _,dFr,_=sensori['distanze']    
        if closest_box and tipo== TipoAzione: # Trovato triangolo verde/TriRosso    
            if centro_y < 80:
                print("CentroY: ",centro_y)
                if centro_x < (center_x - 10): #30
                    Rwd.Sterzo(VelArena, -50)#35
                    #time.sleep(0.05)
                    #Rwd.Stop()
                    
                elif centro_x > (center_x + 10):
                    Rwd.Sterzo(VelArena, 50)
                    #time.sleep(0.15)
                    #Rwd.Stop()
                else:
                    Rwd.Sterzo(VelArena*0.7, 0)
                '''
                else:
                    cv2.imshow('YOLOv8 Detection', frame)
                    print("Area ",area, centro_x, centro_y)
                    #Rwd.Stop()
                    #time.sleep(0.2)
                    if area < 11000:
                        Rwd.Sterzo(VelArena*0.7, 0) 
                        #time.sleep()
                '''
            else:
                Rwd.Stop()
                Rwd.Sterzo(VelArena,0)      # Mi avvicino alla porta per far vedere meglio la striscia
                time.sleep(0.5)
                Rwd.Stop()
                
                print("Simo davanti alla porta VERIFICA")
                ImmArena = WebCam.CamAr.capture_array()
                array = cv2.resize(Immagine, (224, 224), interpolation=cv2.INTER_AREA)
                cv2.imshow('Linea', array)
                cv2.waitKey(1)
                closest_box, area, centro_x, centro_y, tipo, frame = WebCam.VerificaUscita(ImmArena)
                cv2.imshow('Linea', frame)
                time.sleep(1)
                if closest_box and tipo == 0:
                    trovato = True
                    print("TROVATO")
                    Rwd.Stop()
                    time.sleep(0.5)
                    dSx,dFr,dDx=Rwd.Distanze()
                    if centro_x < (center_x - 15): 
                        print("Centro verso sinistra")
                        Rwd.Sterzo(VelArena, -100)
                        time.sleep(0.15)
                        Rwd.Stop()
                    elif centro_x > (center_x + 15):
                        print("Centro verso destra")
                        Rwd.Sterzo(VelArena, 100)
                        time.sleep(0.15)
                        Rwd.Stop()
                    Rwd.Sterzo(VelArena, 0)
                    time.sleep(0.4)    
                    '''
                    if dSx < 25:
                        print("Mi allontano da sinistra")
                        ParSX = True
                        #Rwd.Sterzo(-VelArena,0)
                        #time.sleep(0.8)
                        #Rwd.Gira(35,VelArena)
                        Rwd.Sterzo(VelArena,30)
                        time.sleep(1) 
                        Rwd.Stop() 
                        Rwd.Gira(-40,VelArena)
                        Rwd.Sterzo(VelArena,0)
                        time.sleep(0.4) 
                        Rwd.Stop() 

                    elif dDx < 25:
                        print("Mi allontano da destra")
                        ParDX = True
                        #Rwd.Sterzo(-VelArena,0)
                        #time.sleep(0.8)
                        #Rwd.Gira(-35,VelArena)
                        Rwd.Sterzo(VelArena,-30)
                        time.sleep(1) 
                        Rwd.Stop() 
                        Rwd.Gira(40,VelArena)
                        Rwd.Sterzo(VelArena,0)
                        time.sleep(0.4) 
                        Rwd.Stop() 
                    '''
                    # Ricarico l'immagine dalla nuova posizione e verifico tipo e posizione    
                    ImmArena = WebCam.CamAr.capture_array()
                    array = cv2.resize(Immagine, (224, 224), interpolation=cv2.INTER_AREA)
                    cv2.imshow('Linea', array)
                    cv2.waitKey(1)
                    closest_box, area, centro_x, centro_y, tipo, frame = WebCam.VerificaUscita(ImmArena)
                    cv2.imshow('Linea', frame)
                    time.sleep(1)
                    if closest_box and tipo == 0:
                        trovato = True
                        print("TROVATO")
                        Rwd.Stop()
                        if centro_x < (center_x - 15): 
                            print("Centro verso sinistra")
                            Rwd.Sterzo(VelArena, -100)
                            time.sleep(0.20)
                            Rwd.Stop()
                        elif centro_x > (center_x + 15):
                            print("Centro verso destra")
                            Rwd.Sterzo(VelArena, 100)
                            time.sleep(0.20)
                            Rwd.Stop()
                        '''
                        sensori = Rwd.GetSensori()
                        _,dFr,_=sensori['distanze']
                        if dFr < 20:
                            if ParDX:
                                Rwd.Gira(45, VelSl)
                                Rwd.Stop()
                            elif ParSX:
                                Rwd.Gira(-45, VelSl)
                                Rwd.Stop()
                        Rwd.Sterzo(VelArena, 0)
                        time.sleep(1.5)
                        Rwd.Stop()
                        '''
                        Rwd.Sterzo(VelArena, 0)
                        time.sleep(0.5)
                        Rwd.Stop()
                        break
                else:
                    print("NON E' L'USCITA")
                    Rwd.Sterzo(-VelArena, 0)
                    time.sleep(1.9)
                    Rwd.Gira(30,VelArena)      # [FIX 44] prima Gira(25) + 0,1 s che girava ancora
                    time.sleep(0.1) 
                    Verso=-1*Verso
                    trovato = False
        else:
            ContaGiro +=1
            i +=1
            print("Nessuna Porta Trovata.")

            if ContaGiro < 40*i:
                if Verso >0:
                    Rwd.Sterzo(int(VelArena), 75) 
                else:
                    Rwd.Sterzo(int(VelArena), -75)
                if i>5:
                    i=1
            else:
                sensori = Rwd.GetSensori()
                _,dFr,_=sensori['distanze']    
                if dFr > 24:
                    y = 0
                    while dFr > 20 and y < (0.4*i):
                        sensori = Rwd.GetSensori()
                        _,dFr,_=sensori['distanze']    
                        Rwd.Sterzo(VelArena,0)
                        time.sleep(0.1)
                        y = y + 0.1
                    #Rwd.Stop()
                else: 
                    Rwd.Sterzo(-VelArena,0) 
                    time.sleep(2.2)
                ContaGiro=0
                if i%2 ==0:
                    Verso =-1*Verso
                print("Direzione",Verso)
        cv2.imshow('Linea', frame)
        sensori = Rwd.GetSensori()
        _,SwSf=sensori['switch']
        if cv2.waitKey(1) == ord('q') or not SwSf:
            break
    
    cv2.destroyAllWindows()

def ColorePallina(img224, box):
    # [FIX 130] colore VERO della pallina, dalla luminosità (V di HSV) del centro del riquadro: l'argento è chiaro (scatola
    # nera 19/11: V mediana 123-159), la nera è scura (32-52) anche se rovinata. 0 = argento, 1 = nera, None = non so.
    import numpy as np
    if img224 is None or box is None:
        return None, None
    img = img224
    if img.ndim == 3 and img.shape[2] == 4:
        img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
    x1, y1, x2, y2 = [int(v) for v in box[:4]]
    w, h = x2 - x1, y2 - y1
    if w < 6 or h < 6:
        return None, None
    c = img[max(0, y1 + h // 4):min(img.shape[0], y2 - h // 4), max(0, x1 + w // 4):min(img.shape[1], x2 - w // 4)]
    if c.size == 0:
        return None, None
    v = int(np.median(cv2.cvtColor(c, cv2.COLOR_BGR2HSV)[..., 2]))
    # [FIX 134] 23/11 10:30: camera arena bloccata a 48 ms: pavimento V 239 (bruciato), la nera V 110-190, l'argento 239.
    # Con la camera troppo esposta (FIX 134) e il pavimento bruciato il colore non è affidabile: "non so" (decide YOLO).
    pavimento = int(np.median(cv2.cvtColor(img, cv2.COLOR_BGR2HSV)[..., 2]))
    if not WebCam.CameraArenaOk[0] and pavimento >= getattr(RwdConf, "ARENA_PAVIMENTO_BRUCIATO_V", 232):
        return None, v
    if v <= getattr(RwdConf, "ARENA_NERA_V_MAX", 90):
        return 1, v
    if v >= getattr(RwdConf, "ARENA_ARGENTO_V_MIN", 110):
        return 0, v
    return None, v


def ClassiDaCercare():
    # [FIX 131] quali palline cercare: prima le due argento, poi la nera; nella ricerca LIBERA tutte (prima l'argento)
    if ArenaLibera:
        return (0, 1)
    return (0,) if Arg < 2 else (1,)


def GiraInArena(gradi):
    # [FIX 74] Rotazione grande in arena (dopo aver lasciato la pallina, nella ricerca). Prima Rwd.Gira: se uno
    # spigolo toccava il muro o il triangolo il robot spingeva per 8 s (timeout) e poi ripartiva da lì
    # (simulatore V27: robot a 5 cm dal muro dopo lo scarico, rotazione bloccata, poi 150 s senza trovare la
    # pallina successiva). Ora: un po' indietro per avere spazio, rotazione ad anello chiuso; se il giroscopio
    # dice che è bloccata, ancora indietro e si riprova.
    _, _, hd = Rwd.GetGyro()
    obiettivo = (hd + gradi) % 360
    Rwd.Dritto(-int(VelArena * 0.7), 0.4, heading_ref=hd)
    Rwd.Stop()
    for tentativo in range(3):
        esito = Rwd.RuotaVerso(obiettivo, VelArena, tolleranza=5, timeout=6.0)
        if esito is True:
            return True
        print("Rotazione in arena bloccata (giroscopio): arretro e riprovo")
        _, _, hd = Rwd.GetGyro()
        Rwd.Dritto(-int(VelArena * 0.7), 0.6, heading_ref=hd)
        Rwd.Stop()
    return False


def ArenaAI():  
    global PrAng
    global ArenaCompleta
    global Arg
    global Nera
    global ArenaIniziata, ArenaLibera
    ArenaIniziata = True                       # [FIX 131]
    if ArenaLibera:
        print("Arena: RICERCA LIBERA: porto ogni pallina che vedo nel suo triangolo (prima le argento)")
    max_area = 0
    center_x = 112
    center_y = 112
    tipo = "" 
    frame = None
    contatore= 0
    area=1500
    print("AVVIO ARENA")
    Rwd.Stop()
    if getattr(RwdConf, "CAM_ARENA_RITARA_IN_ARENA", True):
        WebCam.RitaraCameraArena()                   # [FIX 134]
    WebCam.AutoregolaCam(WebCam.CamAr)
    time.sleep(0.5)
    Posiz=Rwd.GetGyro()
    # Visualizza i valori letti
    Rwd.GetOnLed1()
    Rwd.GetOnLed2()    
    sensori = Rwd.GetSensori()
    _,SwSf=sensori['switch']
    # Verifica la posizione d'ingresso se uno dei sensori laterali percepisce un oggetto si piega
    dSx,dFr,dDx=Rwd.Distanze()
    print(dSx,dFr,dDx)
    time.sleep(1)
    Verso=1
    if dSx < 22 :
        print("Piega a Sinistra")
        #Rwd.Sterzo(VelArena,0)             
        #time.sleep(0.6)
        Rwd.Gira(40,VelArena)      # [FIX 44] prima Gira(3) + 0,5 s che girava ancora: circa 40 gradi
        Verso=1
        Rwd.Stop()
        
    elif dDx < 22:
        print("Piega a Destra")
        #Rwd.Sterzo(VelArena,0)             
        #time.sleep(0.6)
        Rwd.Gira(-40,VelArena)     # [FIX 44] prima Gira(-3) + 0,5 s che girava ancora: circa 40 gradi
        Verso=-1
        Rwd.Stop()
    if dFr < 35:
        print("Fronte Occupato correggo")
        if dSx > dDx:
            Rwd.Gira(-45,VelArena)     # [FIX 44] prima Gira(-9) + 0,5 s che girava ancora: circa 45 gradi
            Verso=-1
            Rwd.Stop()
        else:
            Rwd.Gira(45,VelArena)      # [FIX 44] prima Gira(9) + 0,5 s che girava ancora: circa 45 gradi
            Verso=1
            Rwd.Stop()            
        Rwd.Sterzo(VelArena,0)             
        time.sleep(1.2) #1
        Rwd.Stop()
    else:
        print("Fronte Libero")
        if dSx > dDx:
            Verso=-1
            Rwd.Stop()
        else:
            Verso=1
            Rwd.Stop()
    #else:    
    #    Rwd.Sterzo(VelArena,0)             
    #    time.sleep(0.5)
    Rwd.Stop()
    Rwd.Sterzo(VelArena,0)             
    time.sleep(1.2) #1
    Rwd.Stop()
    Rwd.Sterzo(-VelArena,0)          
    time.sleep(0.4)
    Rwd.Stop()
    #Verifico posizione entrata e fisso rotazione ricerca oraria o antioraria    
    dSx,dFr,dDx=Rwd.Distanze()
    print(dSx,dFr,dDx) 
    if dSx > dDx:
        print("Robot a destra - Rotazione antioraria")
        Verso=-1
    else:
        print("Robot a destra - Rotazione oraria")
        Verso=1 
        
    Rwd.Stop()
    time.sleep(2)
    
    ContaGiro=0
    i = 0
    passi_ricerca = 0          # [FIX 76] passi della ricerca a scatti
    bordo_tentativi = 0        # [FIX 119] quante volte mi sono girato verso una pallina tagliata dal bordo
     
    Rwd.Sterzo(VelArena,0)
    time.sleep(1.5) 
    Rwd.Stop() 
    t_presa = time.time()                      # [FIX 132] ultima pallina portata (o inizio dell'arena)
    mancate_fase = 0                           # [FIX 137] prese mancate dall'ultima pallina portata
    while True:
        # [FIX 132] TEMPO MASSIMO. Scatola nera 19/11 11:33 (V54): dopo una nera presa per argento il robot cercava solo
        # la nera (già nel triangolo verde) e girava per sempre (265-308 s, poi 354-412 s e 449-477 s dopo due LoP).
        # Se per ARENA_CERCA_MAX_S non porta nessuna pallina passa alla ricerca LIBERA; se anche così per
        # ARENA_LIBERA_MAX_S non trova niente, l'arena è finita: va a cercare l'uscita.
        if getattr(RwdConf, "ARENA_TEMPO_MAX", True):
            fermo_da = time.time() - t_presa
            if not ArenaLibera and fermo_da > getattr(RwdConf, "ARENA_CERCA_MAX_S", 60.0):
                ArenaLibera = True
                t_presa = time.time()
                print(f"Arena: da {fermo_da:.0f} s non trovo la pallina che cerco (argento {Arg}, nere {Nera}): "
                      f"RICERCA LIBERA, prendo argento e nere")
            elif ArenaLibera and fermo_da > getattr(RwdConf, "ARENA_LIBERA_MAX_S", 60.0):
                print(f"Arena: da {fermo_da:.0f} s nessuna pallina (argento {Arg}, nere {Nera}): cerco l'uscita")
                ArenaCompleta = True
                break
        ImmArena = WebCam.CamAr.capture_array()
        array = cv2.resize(ImmArena, (224, 224), interpolation=cv2.INTER_AREA)
        cv2.imshow('Linea', array)
        cv2.waitKey(1)
        Ammessi = ClassiDaCercare()                  # [FIX 131]
        TipoPalla = Ammessi[0]
        closest_box, area, centro_x, centro_y, tipo, frame = WebCam.PallinaNuova(array, Ammessi if len(Ammessi) > 1 else TipoPalla)
        cv2.imshow('Linea', frame)
        cv2.waitKey(1)
            ######
        if closest_box and tipo in Ammessi:
            TipoPalla = tipo                         # [FIX 131] la classe vista (nella ricerca libera può essere l'una o l'altra)
            passi_ricerca = 0                        # [FIX 76]
            prima_x, prima_y = centro_x, centro_y    # [FIX 137] dov'era la pallina nella prima foto
            if area < 5500:
                if centro_x < (center_x-10):
                    Rwd.Sterzo(VelArena, -50)
                    #time.sleep(0.05)
                    #Rwd.Stop()
                
                elif centro_x > (center_x+10):
                    Rwd.Sterzo(VelArena, 50)
                    #time.sleep(0.05)
                    #Rwd.Stop()
                    
                else:
                    Rwd.Sterzo(VelArena, 0)
                    #time.sleep(0.5)
                    #Rwd.Stop()
                
            else:
                Rwd.Stop()
                
                ImmArena = WebCam.CamAr.capture_array()
                array = cv2.resize(ImmArena, (224, 224), interpolation=cv2.INTER_AREA)
                cv2.imshow('Linea', array)
                cv2.waitKey(1)
                closest_box, area, centro_x, centro_y, tipo, frame = WebCam.PallinaNuova(array, TipoPalla)
                cv2.imshow('Linea', frame)
                cv2.waitKey(1)           
                # [FIX 30] CORREZIONE FINALE PROPORZIONALE.
                # Prima: se la pallina era a più di 15 pixel dal centro, il robot girava SEMPRE
                # per 0,3 s a piena potenza (25-39 gradi!), anche quando servivano 3-4 gradi.
                # Da vicino 15 pixel sono circa 1 cm: la correzione scattava per niente, la pallina
                # finiva 8-13 cm di lato e la pinza si chiudeva a vuoto (nel simulatore: 7 prese
                # mancate su 7 dopo questa correzione, 0 mancate senza).
                # Inoltre, se nella seconda foto la pallina non si vedeva, centro_x valeva 0 e il
                # robot girava a sinistra "alla cieca".
                # Ora: si gira solo dell'angolo che serve, misurato con il giroscopio.
                # [FIX 119] PALLINA TAGLIATA DAL BORDO DELL'IMMAGINE. Scatola nera 16/11 V50, 506 s: la pallina era sul
                # bordo sinistro (centro x=30 su 224): il riquadro di YOLO ne vedeva solo un pezzo, il centro era sbagliato,
                # la correzione di -25 gradi non bastava e la pinza si è chiusa a vuoto. Ora, se il riquadro tocca il bordo,
                # il robot si gira verso la pallina (più PALLINA_BORDO_EXTRA gradi) e la riguarda, al massimo 3 volte.
                b = WebCam.UltimaPallina[0]
                bordo = getattr(RwdConf, "PALLINA_BORDO_PX", 4)
                if (closest_box and tipo == TipoPalla and b is not None and bordo_tentativi < 3
                        and getattr(RwdConf, "PALLINA_BORDO_RIPROVA", True) and (b[0] <= bordo or b[2] >= 224 - bordo)):
                    bordo_tentativi += 1
                    gradi = (centro_x - center_x) * RwdConf.GradiPerPixelArena
                    gradi += math.copysign(getattr(RwdConf, "PALLINA_BORDO_EXTRA", 10), gradi if gradi else (1 if b[0] > bordo else -1))
                    print(f"Pallina tagliata dal bordo dell'immagine (x {b[0]}-{b[2]}): mi giro di {gradi:.0f} gradi e la riguardo")
                    _, _, hd_ora = Rwd.GetGyro()
                    Rwd.RuotaVerso((hd_ora + gradi) % 360, tolleranza=1.5, timeout=3.0)
                    Rwd.Stop()
                    continue
                if closest_box and tipo == TipoPalla:
                    gradi = (centro_x - center_x) * RwdConf.GradiPerPixelArena
                    if abs(gradi) >= 3:
                        print(f"Correggo di {gradi:.0f} gradi verso la pallina")
                        # [FIX 72] prima Rwd.Gira: si fermava a 3 gradi dall'obiettivo ma il robot continuava a
                        # ruotare (scatola nera 26/10: "correggo di -19" -> girato di 26, "+17" -> 24, "+4" -> 8,
                        # "-4" -> 11): la pinza si chiudeva di lato alla pallina. Ora rotazione ad anello chiuso
                        # che aspetta il giroscopio e arriva entro 1,5 gradi.
                        _, _, hd_ora = Rwd.GetGyro()
                        Rwd.RuotaVerso((hd_ora + gradi) % 360, tolleranza=1.5, timeout=3.0)
                        Rwd.Stop()
                else:
                    print("Pallina non vista nella seconda foto: nessuna correzione")
                if getattr(RwdConf, "ARENA_CONFERMA_PRESA", True):
                    # [FIX 130] PRIMA DI CARICARE: LA PALLINA E' DAVVERO QUI DAVANTI, ED E' DEL COLORE GIUSTO? Scatola nera
                    # 19/11 11:33 (V54), 245-248 s: il robot andava verso un'argento LONTANA (centro y 10-17) e in mezzo c'era
                    # la nera. Per UN fotogramma YOLO ha visto un riquadro grande (134,163) "argento": stop; nella seconda
                    # foto c'era di nuovo solo l'argento lontana (106,14), ma il robot ha caricato lo stesso: ha preso la
                    # NERA e l'ha portata nel triangolo verde. Ora deve vederla grande anche nella seconda foto, e il colore
                    # deve tornare (argento chiara, nera scura).
                    if not (closest_box and tipo == TipoPalla and area >= getattr(RwdConf, "ARENA_CONFERMA_AREA", 3300)):
                        print(f"Pallina non confermata da vicino nella seconda foto (area {area}): non la carico, mi riavvicino")
                        continue
                    # [FIX 137] Scatola nera 23/11 10:30 (V56), 444-455 s: nella prima foto una pallina sul bordo sinistro
                    # (13,143), nella seconda UN'ALTRA pallina più lontana (108,121): ha caricato quella, a vuoto. La
                    # seconda foto deve vedere la pallina nello stesso posto della prima.
                    if (abs(centro_x - prima_x) > getattr(RwdConf, "ARENA_CONFERMA_DX", 50)
                            or abs(centro_y - prima_y) > getattr(RwdConf, "ARENA_CONFERMA_DY", 45)):
                        print(f"La seconda foto vede un'altra pallina ({centro_x},{centro_y} invece di {prima_x},{prima_y}): "
                              f"non la carico, la riguardo")
                        continue
                    colore, v_med = ColorePallina(array, WebCam.UltimaPallina[0])
                    if colore is not None and colore != TipoPalla:
                        nomi = {0: "ARGENTO", 1: "NERA"}
                        if colore in ClassiDaCercare():
                            print(f"YOLO dice {nomi[TipoPalla]} ma il colore dice {nomi[colore]} (V {v_med}): la porto come {nomi[colore]}")
                            TipoPalla = colore
                        else:
                            print(f"YOLO dice {nomi[TipoPalla]} ma il colore dice {nomi[colore]} (V {v_med}): non la carico, la lascio dov'è")
                            GiraInArena(Verso * 60)
                            Rwd.Stop()
                            continue
                if area > 9000:
                    Rwd.Sterzo(-VelArena, 0)
                    time.sleep(0.2)
                    Rwd.Stop()
                print("Carica Pallina")
                bordo_tentativi = 0                    # [FIX 119]
                if getattr(RwdConf, "CUOPPO", True):
                    PrendiConCuoppo()                  # [FIX 165]
                else:
                    Rwd.Sterzo(-VelArena, 0)
                    time.sleep(0.5)
                    Rwd.Stop()
                    AbbassaPinza()
                    time.sleep(0.4)
                    Rwd.Sterzo(VelArena*0.7, 0)
                    time.sleep(1.1) #1.85
                    Rwd.Stop()
                    ChiudiPinza()
                    time.sleep(0.5)
                    Rwd.Sterzo(-VelArena, 0)
                    time.sleep(0.4)
                    Rwd.Stop()
                    CaricaPalla()
                    time.sleep(1)
                print("TIPO: ", tipo)
                print(contatore)

                PallaPresa = PallinaPresa()            # [FIX 165] prima lo switch 1 della pinza
                
                print("Pallina", PallaPresa)

                if PallaPresa:
                    print("PALLINA CATTURATA",PallaPresa)
                    t_presa = time.time()            # [FIX 132]
                    mancate_fase = 0                 # [FIX 137]
                    if TipoPalla == 0:
                        print("Scarica Argento")
                        Arg+=1
                        ScaricaPalla(3)
                        # [FIX 183] V33, seme 2007, 209–234 s di trasporto conteggiati
                        # come ricerca. La modalità libera anticipava la vittima nera.
                        if Arg == 1 and getattr(RwdConf, "ARENA_TEMPO_DA_SCARICO", False):
                            trattenuta, acceso = Rwd.GetSensori()['switch']
                            if acceso and not trattenuta:
                                t_presa = time.time()
                        GiraInArena(Verso*160)         # [FIX 74] prima Rwd.Gira(Verso*160) (vedi GiraInArena)
                        print("Fermo")
                        Rwd.Stop()
                    else:
                        print("Scarica Nero")
                        Nera+=1
                        ScaricaPalla(2)
                        # [FIX 182] V33, seme 2000, 383–399 s. Dopo l'ultimo deposito
                        # basta staccarsi dal triangolo, non occorre ripartire alla ricerca di palline.
                        if Arg >= 2 and getattr(RwdConf, "USCITA_DIRETTA", False):
                            trattenuta, acceso = Rwd.GetSensori()['switch']
                            if not acceso:
                                Rwd.Stop()
                                break
                            if not trattenuta:
                                print("Ultimo deposito: mi stacco e cerco la porta")
                                Rwd.Dritto(-int(VelArena * 0.7), getattr(RwdConf, "USCITA_DISTACCO_S", 1.1), ruota=False)
                                Rwd.Stop()
                                ArenaCompleta = True
                                break
                        GiraInArena(Verso*(-160))      # [FIX 74] prima Rwd.Gira(Verso*(-160))
                        Rwd.Sterzo(-VelArena,0)
                        time.sleep(0.5) 
                        Rwd.Sterzo(VelArena,0)
                        time.sleep(1.8)
                        Rwd.Stop()
                        GiraInArena(Verso*(-120))      # [FIX 74]
                        print("Fermo")
                        Rwd.Stop()
                else:
                    print("PALLINA NON CATTURATA",PallaPresa)
                    # [FIX 137] una presa mancata vuol dire che le palline ci sono: almeno ARENA_DOPO_MANCATA_S per riprovare
                    # (23/11 10:30: mancata a 455 s, ricerca libera finita a 490 s contando dall'ingresso a 422 s)
                    mancate_fase += 1
                    if mancate_fase <= 3:
                        lim = getattr(RwdConf, "ARENA_LIBERA_MAX_S" if ArenaLibera else "ARENA_CERCA_MAX_S", 60.0)
                        t_presa = max(t_presa, time.time() - lim + getattr(RwdConf, "ARENA_DOPO_MANCATA_S", 40.0))
                    ApriPinza()
                    time.sleep(0.5)
                if Arg >= 2 and Nera >= 1:
                    ArenaCompleta=True
                    break
                else:
                    ArenaCompleta=False
        else:
            ContaGiro +=1
            contatore = 0
            i+=1
            print("Nessuna sfera trovata.")
            if getattr(RwdConf, "RICERCA_A_SCATTI", False):
                # [FIX 76] RICERCA A SCATTI. Prima il robot ruotava di continuo per 1-3 s, poi andava avanti
                # 1,7 s e girava di 100 gradi: non faceva mai un giro completo e poteva restare in una parte
                # dell'arena (scatola nera 23/10: 100 s per trovare la seconda pallina; simulatore V27: 150 s
                # senza trovarla, LoP). Ora: scatti di RICERCA_PASSO_GRADI gradi, fermo a ogni scatto così la
                # camera arena vede un'immagine ferma; dopo un giro completo si sposta (avanti se c'è spazio,
                # altrimenti gira) e ricomincia.
                passi_ricerca += 1
                if passi_ricerca <= int(360 / RwdConf.RICERCA_PASSO_GRADI):
                    _, _, hd = Rwd.GetGyro()
                    Rwd.RuotaVerso((hd + Verso * RwdConf.RICERCA_PASSO_GRADI) % 360, VelArena, tolleranza=4, timeout=2.0)
                    Rwd.Stop()
                    time.sleep(0.15)                 # immagine ferma per la camera arena
                else:
                    passi_ricerca = 0
                    _, dFr, _ = LaserVeri()
                    if dFr > 40:
                        print("Giro completo senza palline: mi sposto più avanti")
                        _, _, hd = Rwd.GetGyro()
                        Rwd.Dritto(VelArena, min(2.5, (dFr - 25) / RwdConf.VelocitaArenaCmS), heading_ref=hd)
                        Rwd.Stop()
                    else:
                        print("Giro completo senza palline e muro vicino: mi giro")
                        GiraInArena(Verso * 120)
                    Verso = -Verso
            elif ContaGiro < 10*i:
                Rwd.Sterzo(int(VelArena*0.7), Verso*80)
                if i >3:
                    i=1
            else:
                _,dFr,_ = Rwd.Distanze()
                if dFr > 20:
                    Rwd.Sterzo(VelArena,0)
                    time.sleep(1.7)
                    Rwd.Sterzo(-VelArena,0)
                    time.sleep(0.4)
                    Rwd.Stop()
                elif dFr <15 : 
                    Rwd.Sterzo(-VelArena,0)
                    time.sleep(0.7)
                    Rwd.Stop()
                GiraInArena(Verso*(-100))      # [FIX 74]
                Verso=(-1)*Verso
                ContaGiro=0
            #time.sleep(0.2)
            #Rwd.Stop()
            
        if frame is None:
            cv2.imshow('Linea', array)
        else:
            cv2.imshow('Linea', frame)
        sensori = Rwd.GetSensori()
        _,SwSf=sensori['switch']            
        if not SwSf and not ArenaCompleta and getattr(RwdConf, "SWITCH_CONFERMA", True) and not SwitchConfermatoSpento():
            SwSf = True                              # [FIX 117] anche in arena un disturbo di un attimo non ferma le palline
        if cv2.waitKey(1) == ord('q') or not SwSf or ArenaCompleta:
            break
    Rwd.GetOffLed1()
    Rwd.GetOffLed2()
    #TrovaUscita(2)
    
    #cv2.destroyAllWindows()      

Rwd.GetOffLed1()
Rwd.GetOffLed2()

Rwd.Braccio(RwdConf.CUOPPO_SU if getattr(RwdConf, "CUOPPO", True) else 40)     # [FIX 165]
time.sleep(1)

Rwd.Pinza(160)       
time.sleep(1)
'''
Rwd.Sterzo(30,0)
time.sleep(0.5)
Rwd.Stop()
Rwd.Sterzo(30,0)
time.sleep(0.5)
Rwd.Stop()
Rwd.Sterzo(30,0)
time.sleep(0.5)
Rwd.Stop()
'''
'''
AbbassaPinza()
time.sleep(1)
Rwd.Sterzo(25,0)
time.sleep(0.8)
Rwd.Stop()
ChiudiPinza()
time.sleep(1)
CaricaPalla()
time.sleep(2)
SvuotaPinza()
time.sleep(2)
print("FATTO")
'''

# [FIX 112] Autotaratura della camera linea UNA VOLTA all'avvio.
# Sul robot: LED accesi durante l'assestamento e il calcolo Otsu. Nel simulatore
# si usa il valore di configurazione, così le prove restano confrontabili con V45.
def _taratura_camera_linea_avvio():
    # [FIX 114] la riserva è la soglia di taratura_nero.json (TaraNero.py) se c'è, altrimenti ViennaDataConf
    soglia_riserva = int(getattr(WebCam, "SOGLIA_NERO_RISERVA", getattr(RwdConf, "SOGLIA_NERO", 110)))
    if "finto_hw" in _sys.modules:
        WebCam.ImpostaSogliaNero(soglia_riserva)
        Monitor.evento(f"SIMULATORE: autotaratura camera linea saltata; soglia {soglia_riserva} da ViennaDataConf", "sistema")
        return
    # [FIX 114] INTERRUTTORE (feature flag): con CAM_LINEA_AUTOTARATURA = False si torna alla taratura della
    # V45/V47 (AutoregolaCam, esposizione automatica, soglia da taratura_nero.json o ViennaDataConf).
    if not getattr(RwdConf, "CAM_LINEA_AUTOTARATURA", True):
        WebCam.AutoregolaCam(WebCam.CamSL)
        Monitor.evento(f"CAMERA LINEA: autotaratura spenta (CAM_LINEA_AUTOTARATURA = False); soglia {WebCam.SOGLIA_NERO}; "
                       f"fuoco {getattr(WebCam, '_INFO_FUOCO_LINEA', {}).get('modo', 'non noto')}; "
                       f"{getattr(RwdConf, 'CAM_LINEA_FPS', 20)} FPS", "sistema")
        return

    Rwd.Stop()
    try:
        Rwd.GetOnLed1()
        Rwd.GetOnLed2()
        print("[FIX 112] Camera linea: LED accesi, assesto esposizione e calcolo Otsu...")
        esito = WebCam.AutotaraturaLinea(WebCam.CamSL)
    except Exception as e:
        WebCam.ImpostaSogliaNero(soglia_riserva)
        esito = {"soglia": soglia_riserva, "fonte": "ViennaDataConf.SOGLIA_NERO",
                 "otsu_ok": False, "soglia_otsu": None, "motivo": str(e),
                 "misure": None, "esposizione": {"bloccata": False},
                 "fuoco": {}, "fps": int(getattr(RwdConf, "CAM_LINEA_FPS", 20))}
    finally:
        # I LED tornano nello stato di attesa; durante la gara vengono riaccesi
        # dalle funzioni del seguilinea come nella versione precedente.
        try:
            Rwd.GetOffLed1()
            Rwd.GetOffLed2()
        except Exception as e:
            print("[FIX 112] Avviso: non riesco a spegnere i LED dopo la taratura:", e)

    global TaraturaLineaDaRifare
    TaraturaLineaDaRifare = not esito.get("otsu_ok")          # [FIX 120]
    m = esito.get("misure") or {}
    exp = esito.get("esposizione") or {}
    fuoco = esito.get("fuoco") or {}
    dettagli = (f"soglia {esito.get('soglia')} ({esito.get('fonte')}); "
                f"Otsu={esito.get('soglia_otsu')}; "
                f"esposizione {'bloccata' if exp.get('bloccata') else 'NON bloccata'} "
                f"({exp.get('exposure_us')} us, gain {exp.get('gain')}); "
                f"fuoco {fuoco.get('modo', 'non noto')}; {esito.get('fps')} FPS")
    if esito.get("otsu_ok"):
        extra = (f"; nero V={m.get('nero_tipico')} (max97 {m.get('nero_max_97')}), "
                 f"bianco V={m.get('bianco_tipico')} (min3 {m.get('bianco_min_3')})")
        avvisi = []
        if not exp.get("bloccata"):
            avvisi.append("esposizione non bloccata")
        if fuoco.get("avviso"):
            avvisi.append(fuoco["avviso"])
        Monitor.evento("CAMERA LINEA: " + dettagli + extra +
                       ("; ATTENZIONE: " + "; ".join(avvisi) if avvisi else ""),
                       "errore" if avvisi else "sistema")
    else:
        Monitor.evento("ATTENZIONE CAMERA LINEA: " + dettagli +
                       f"; uso il valore di riserva. Motivo: {esito.get('motivo')}", "errore")


def RitaraturaAlloSwitch():
    # [FIX 120] Se la taratura all'avvio del programma è venuta male (robot in mano, coperto, non sulla linea), la si rifà
    # una volta quando parte la gara: adesso il robot è appoggiato sulla linea. Dura circa 2,5 s, robot fermo.
    global TaraturaLineaDaRifare
    # [FIX 186] dopo un SOCCORSO DELLA LUCE (FIX 185) la si rifà alla prima ripartenza (LoP): il robot è fermo sulla
    # linea, e con la luce di adesso si può bloccare di nuovo un'esposizione giusta. Dura circa 2,5 s.
    if getattr(WebCam, "LineaDaRitarare", [False])[0]:
        WebCam.LineaDaRitarare[0] = False
        if getattr(RwdConf, "CAM_LINEA_RITARA_DOPO_SOCCORSO", True):
            Monitor.evento("LUCE: dopo il soccorso rifaccio la taratura della camera linea, robot fermo sulla linea", "sistema")
            TaraturaLineaDaRifare = True
    if not TaraturaLineaDaRifare or not getattr(RwdConf, "CAM_LINEA_RITARA_ALLO_SWITCH", True):
        return
    TaraturaLineaDaRifare = False                  # una volta sola: se viene male di nuovo resta la riserva
    print("Rifaccio la taratura della camera linea adesso che il robot è sulla linea")
    _taratura_camera_linea_avvio()
    TaraturaLineaDaRifare = False

_taratura_camera_linea_avvio()
# [FIX 114] il controllo VISTA della V47 (FIX 113) ora parte DOPO la taratura della camera linea, così usa la
# soglia del nero vera della gara (nella V47 partiva prima, dentro Monitor.avvia).
Monitor.controlli_avvio()

# [FIX 171] COMUNICAZIONE COL ROBOT COMPAGNO: si accende all'avvio (così ascolta già mentre il robot aspetta lo switch:
# un "GO" arrivato prima della partenza vale lo stesso). Tutto spento se SQUADRA = False.
if getattr(RwdConf, "SQUADRA", False):
    import ViennaSquadra
    _sq = ViennaSquadra.Squadra_robot(annuncia=lambda t: Monitor.evento(t, "gara"))
    Monitor.evento(f"Squadra: {_sq.nome}, IP {', '.join(ViennaSquadra.miei_ip()) or '?'}, porta {_sq.porta}, "
                   f"pagina :{_sq.porta_http}", "sistema")


def AspettaCompagno():
    # [FIX 171] Acceso lo switch per una gara nuova, se SQUADRA_ASPETTA_PARTENZA è una parola (es. "GO"), il robot sta
    # fermo finché quella parola non arriva dal compagno (o è già arrivata), lo switch viene spento o passano
    # SQUADRA_ASPETTA_MAX_S secondi. Restituisce True se si parte.
    parola = getattr(RwdConf, "SQUADRA_ASPETTA_PARTENZA", "")
    if not (getattr(RwdConf, "SQUADRA", False) and parola):
        return True
    import ViennaSquadra
    S = ViennaSquadra.Squadra_robot()
    Rwd.Stop()
    massimo = getattr(RwdConf, "SQUADRA_ASPETTA_MAX_S", 600)
    Monitor.evento(f"Squadra: aspetto '{parola}' dal compagno prima di partire (al massimo {massimo:.0f} s)", "gara")
    if S.aspetta(parola, massimo, continua=lambda: Rwd.GetSwitch()['sw_sof']):
        Monitor.evento(f"Squadra: arrivato '{parola}': parto", "gara")
        return True
    if not Rwd.GetSwitch()['sw_sof']:
        Monitor.evento("Squadra: switch spento mentre aspettavo il compagno", "gara")
        return False
    parto = getattr(RwdConf, "SQUADRA_PARTI_DOPO_MAX", True)
    Monitor.evento(f"Squadra: '{parola}' non arrivato in {massimo:.0f} s: " + ("parto lo stesso" if parto else "resto fermo"),
                   "errore")
    return parto

# La camera arena mantiene la sua regolazione durante le fasi in arena.
#WebCam.AutoregolaCam(WebCam.CamAr)

Rwd.Stop()

SwPrec = False      # [FIX 7] stato dello switch al ciclo precedente
SwSpentoDa = [None]  # [FIX 128] da quando lo switch è spento
GiaPartito = [False]  # [FIX 128] la gara è già partita una volta

# [FIX 6] try/finally: QUALSIASI errore (o Ctrl+C) passa dal blocco "finally"
# che ferma i motori. Prima, se Python andava in errore, la PCA9685 continuava
# a mandare l'ultimo comando e i servo a rotazione continua NON si fermavano.
try:
    while True:
        Arena = WebCam.CamAr.capture_array()
        ImmCol=Immagine
        sensori = Rwd.GetSensori()
        log(sensori['switch'])
        _,SwSf=sensori['switch']

        # [FIX 7] Switch appena acceso (fronte di salita) = nuova run
        # [FIX 128] ...ma NON dopo una LoP. Scatole nere 16/11 (V50 449-772 s, V51 378 s, V52 310 s, V53 144-228 s): a ogni
        # LoP "NUOVA RUN: contatori azzerati" cancellava anche "uscito dall'arena" e le palline salvate; dopo una LoP oltre
        # l'arena, alla linea rossa il robot non restava fermo (gara non "finita"). Come la scatola nera (FIX 108): è una
        # gara nuova solo se lo switch è rimasto spento più di CRONO_NUOVA_GARA_S (120 s) o alla prima accensione.
        if not SwSf and SwSpentoDa[0] is None:
            SwSpentoDa[0] = time.time()
        if SwSf and not SwPrec and RwdConf.AZZERA_CONTATORI_A_OGNI_AVVIO:
            spento = time.time() - SwSpentoDa[0] if SwSpentoDa[0] is not None else 1e9
            try:
                spento = max(spento, Monitor.switch_spento_da_s())   # misura più precisa della scatola nera
            except Exception:
                pass
            if (not getattr(RwdConf, "LOP_TIENE_LA_GARA", True) or not GiaPartito[0]
                    or spento > getattr(RwdConf, "CRONO_NUOVA_GARA_S", 120.0)):
                NuovaRun()
                if not AspettaCompagno():               # [FIX 171] prova a squadre: parto quando il compagno lo dice
                    SwPrec = False
                    time.sleep(0.2)
                    continue
            else:
                print(f"LoP (switch spento {spento:.0f} s)")
                NuovaRun(lop=True)
            GiaPartito[0] = True
        if SwSf:
            SwSpentoDa[0] = None
        SwPrec = SwSf

        if SwSf:
            print("AZIONE")
            
            time.sleep(0.3)
            sensori = Rwd.GetSensori()
            _,SwSf=sensori['switch']
            
            if  not SwSf:
                time.sleep(0.1)
            else:
                Protetto(InseguitoreIA)                 # [FIX 100]
            time.sleep(0.3)    
            sensori = Rwd.GetSensori()
            _,SwSf=sensori['switch']
            
            # [FIX 117] all'arena SOLO se il seguilinea è finito perché il robot è entrato: se è finito per lo
            # switch spento (LoP) o per un disturbo, si torna ad aspettare e poi si riparte dal seguilinea
            fasi_ok = ArenaEntrata or not getattr(RwdConf, "SWITCH_CONFERMA", True)
            if SwSf and not fasi_ok:
                print("Seguilinea finito senza entrare nell'arena: non passo all'arena, riparto dal seguilinea")
            if  not SwSf or not fasi_ok:
                time.sleep(0.1)
            else:
                if ArenaCompleta and getattr(RwdConf, "ARENA_RIENTRO_USCITA", True):
                    print("Arena già completa: cerco subito l'uscita")       # [FIX 139]
                else:
                    Protetto(ArenaAI)                   # [FIX 100]
            time.sleep(0.3)
            sensori = Rwd.GetSensori()
            _,SwSf=sensori['switch']
            
            # [FIX 117] all'uscita solo se le palline sono finite (ArenaCompleta), non se l'arena si è interrotta
            fasi_ok = fasi_ok and (ArenaCompleta or not getattr(RwdConf, "SWITCH_CONFERMA", True))
            if  not SwSf or not fasi_ok: #or OutArena          [FIX 117]
                time.sleep(0.1)
            
            else:
                Protetto(TrovaUscitaArena)  # [FIX 46] prima TrovaUscitaIA(0). [FIX 100] protetta
            time.sleep(0.3)
            # Lo switch potrebbe essere stato spento e riacceso durante la run
            _,SwPrec = Rwd.GetSensori()['switch']


        else:
            Rwd.Stop()
            #sensori = Rwd.GetSensori()
            Posiz=Rwd.GetGyro()
            Swi=Rwd.GetSwitch()
            # Visualizza i valori letti
            print("PAUSA......")
            print("Distanze:", Rwd.Distanze())
            print("IMU:", Rwd.GetGyro())
            print("Switch:", Rwd.GetSwitch())
            time.sleep(0.5)



        cv2.imshow('Arena', Arena)
        cv2.imshow('Linea', Immagine)
        if (cv2.waitKey(1) & 0xFF == ord('q')): 
            break
        time.sleep(0.05)

except KeyboardInterrupt:
    print("Interrotto da tastiera (Ctrl+C)")

finally:
    # [FIX 6] Arresto sicuro: viene eseguito SEMPRE, anche dopo un errore
    print("ARRESTO SICURO DEL ROBOT")
    try:
        Rwd.Stop()
        Rwd.SpegniPWM()
    except Exception as e:
        print("Errore durante lo stop motori:", e)
    try:
        WebCam.CamAr.stop()
        WebCam.CamSL.stop()
    except Exception:
        pass
    Rwd.GetOffLed1()
    Rwd.GetOffLed2()
    Rwd.StopLetture()
    Monitor.chiudi()        # [FIX 37] chiude la scatola nera e rimette a posto il terminale
    time.sleep(1)    
    cv2.destroyAllWindows()
