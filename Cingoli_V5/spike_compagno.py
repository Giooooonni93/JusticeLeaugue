# spike_compagno.py - [FIX 176] (ClaudeRob V70) PROGRAMMA PER UN HUB LEGO SPIKE CON IL FIRMWARE PYBRICKS
#
# Serve quando il robot compagno (SuperTeam) è un LEGO SPIKE Prime / Essential (o Robot Inventor). NON gira sul Raspberry:
# si apre su https://code.pybricks.com dal computer, si collega l'hub (Bluetooth del browser) e si carica con "Run" / il
# pulsante di download. Prima, una volta sola, sull'hub va messo il firmware Pybricks (stesso sito: "Install firmware";
# per tornare al firmware LEGO basta l'app SPIKE).
#
# Come parla con il nostro robot (ClaudeRob, ViennaSquadra.py, canale "spike"):
#   - quello che questo programma stampa con print("GO") arriva al nostro robot come la parola GO;
#   - le parole che manda il nostro robot (ARENA, EXIT, DONE...) arrivano qui una per riga: si vedono sullo schermo
#     dell'hub e si possono usare nel programma della squadra (funzione parola_arrivata qui sotto).
# Prova: tasto SINISTRO dell'hub (sullo SPIKE Essential il tasto centrale) = manda "GO". Il nostro robot si collega da solo all'hub (deve essere acceso e
# non collegato al computer) e fa partire questo programma.
#
# Per l'altra squadra (English): load this file with https://code.pybricks.com on your SPIKE hub (Pybricks firmware).
# print("GO") sends GO to our robot; words from our robot arrive one per line (see parola_arrivata = word_received).

from pybricks.parameters import Button, Color
from pybricks.tools import wait, StopWatch
from usys import stdin
from uselect import poll

try:
    from pybricks.hubs import PrimeHub as Hub        # SPIKE Prime e Robot Inventor: schermo 5 x 5
    PULSANTE = Button.LEFT                           # il centrale ferma il programma: si usa il sinistro
except ImportError:
    from pybricks.hubs import EssentialHub as Hub    # SPIKE Essential: solo la luce e un tasto
    PULSANTE = Button.CENTER

hub = Hub()
if PULSANTE == Button.CENTER:
    hub.system.set_stop_button(None)                 # il tasto serve per "GO" (si spegne tenendolo premuto)
ultima = ""


def mostra(parola):
    try:
        hub.display.text(parola, on=200, off=50)
    except AttributeError:
        hub.light.blink(Color.GREEN, [200, 200])     # hub senza schermo: lampeggia verde


def parola_arrivata(parola):
    # QUI la squadra mette cosa fare quando arriva una parola dal nostro robot, per esempio:
    #   if parola == "DONE":  partire con la propria parte di gara
    global ultima
    ultima = parola
    mostra(parola)


def manda(parola):
    print(parola)                                    # arriva al nostro robot


tastiera = poll()
tastiera.register(stdin)
riga = ""
premuto = StopWatch()
hub.light.on(Color.BLUE)
while True:
    while tastiera.poll(0):                          # quello che manda il nostro robot, carattere per carattere
        c = stdin.read(1)
        if c in ("\n", "\r"):
            if riga:
                parola_arrivata(riga.strip().upper())
                riga = ""
        else:
            riga += c
    if PULSANTE in hub.buttons.pressed() and premuto.time() > 800:
        manda("GO")
        mostra("GO")
        premuto.reset()
    wait(10)
