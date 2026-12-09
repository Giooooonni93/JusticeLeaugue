# Il vecchio programma del robot cingolato (2026): cosa ci insegna

I quattro file `CTCing*26.py` sono il programma del robot cingolato scritto dalla squadra prima di Claude (recuperati
dal prof il 09/12/2026). Restano qui **come riferimento**: il programma di gara è `Cingoli_V<n>/`.

## 1. Come era collegato il robot (DA CONFRONTARE col robot nuovo)

Nella Cingoli V3 ho copiato i collegamenti del robot a ruote. Il vecchio programma del cingolato dice cose diverse:

| Cosa | Vecchio cingolato (2026) | Cingoli V3 (ora) |
|---|---|---|
| Scheda dei servo | **una sola PCA9685, 0x40** | cingoli su 0x41, cuoppo su 0x40 |
| Cingolo sinistro / destro | canali 15 / 0 | 15 / 0 (uguale) |
| Servo del cuoppo ("braccio") | **canale 7** | canale 4 |
| Luci (LED) | **GPIO 12 e 25** | GPIO 22 e 23 |
| Camera linea / arena | **1 / 0** | 0 / 1 |
| Camera linea | 360 x 260, fuoco automatico | 440 x 260, fuoco fisso (FIX 46) |
| Riga dell'Arduino | 8 valori: `cuoppo, sx, fronte, dx, rotta, rollio, beccheggio, switch` (con un giroscopio) | 13 valori (sketch nuovo) |
| Switch | uno solo | due |

**Da decidere col robot montato:** quale di queste vale per il robot nuovo. Ognuna si cambia in un punto solo
(`ViennaDataConf.py`, `ViennaClsRobot.py` per le luci, `ViennaClsWebCam.py` per le camere).

## 2. I servo dei cingoli: dati preziosi
- **Fermo a 307 tick** (1,5 ms) per tutti e due, ±102 tick per il massimo: conferma il "fermo" di riserva della V1.
- **Verso:** il cingolo SINISTRO va avanti coi tick BASSI e il destro coi tick ALTI (`_set_motor(sx, -v)`,
  `_set_motor(dx, +v)`). Nella V3 la riserva dice il contrario (`avanti` sx +1, dx -1): **da invertire**
  (TaraCingoli.py, prova "z", lo scopre comunque).
- **Il robot non andava dritto:** `Sterzo` moltiplicava il sinistro per 0,95 e il destro per 1,05. Sono i nostri
  `CINGOLI_GUADAGNO_SX/DX` (prova "d" di TaraCingoli).
- **Velocità molto più basse delle nostre:** la tabella di `Sterzo` divide la velocità per 1,4 circa, quindi a
  `Vel = 55` il servo riceveva circa +39 tick, con le girate (`VelMaxGiro = 28`) circa +20. Con la mappa della V3,
  `Vel = 57` dà circa +59 tick: il robot nuovo andrebbe **molto più veloce** del vecchio. Riserva consigliata per i
  cingoli: `Vel` circa 38, `VelCrs` circa 25-30, poi si sistemano con le scatole nere.

## 3. Il cuoppo
- Angoli usati: giù **180**, su (con la pallina) **80**, scarico **40**, all'accensione **10**.
  ATTENZIONE: nella V3 `CUOPPO_SU = 40` è l'angolo che nel vecchio robot SCARICAVA la pallina! Riserva da cambiare
  (su 80, scarico 40) e da controllare con TaraCuoppo.py.
- Presa: avvicinamento con la camera finché la pallina è grande (area > 8000), poi avanti 1 s, indietro 0,55 s,
  cuoppo giù, **avanti 0,7 s col cuoppo giù**, indietro 0,7 s, cuoppo su. Il laser nel cuoppo (`dPal < 4`) c'era ma
  era spento (`SwPal = True`): probabilmente non era affidabile. Da provare bene con TaraCuoppo.py ("p").
- Scarico: si avvicina al triangolo (laser davanti 14 cm), avanti 0,8 s, indietro 0,6 s, **gira di 180°, indietro
  1,1 s**, cuoppo all'indietro, poi **avanti 0,4 s e indietro forte per 1 s**: una "spinta" per far uscire la pallina.
  Conferma lo scarico di schiena della V3; la retromarcia era più lunga della nostra (`SCARICO_RETRO_S = 0,8`).
  La spinta finale è un'idea da prendere (con un interruttore).

## 4. Cose da NON riprendere (il codice ClaudeRob le ha già corrette)
- Modelli YOLO caricati **a ogni foto** (FIX 1): era la causa principale della lentezza.
- `_init_arduino` che richiama sé stesso (dopo ~30 minuti senza Arduino: RecursionError, FIX 17).
- `_set_pwm` con 4 tentativi da 0,1 s (fino a 0,4 s di blocco per canale, FIX 12).
- `controls.AeEnable: True` scritto coi due punti: per Python è un'annotazione e non fa niente (FIX 5).
- `Gira` senza tempo massimo e senza anticipo (FIX 8, FIX 72, FIX 97).
- Una foto salvata su OneDrive a ogni incrocio e a ogni ciclo dell'arena (lento, riempie la SD; FIX 2).
- Ostacolo a tempi fissi dalla parte destra (nel codice ClaudeRob: lato libero, laser, contorno).

## 5. Idee da tenere
- Rallentare in salita e in discesa (beccheggio oltre ±10°) e non svoltare in pendenza (oltre ±13°): c'è già nel
  codice ClaudeRob (FIX 82, 115, 118), coi numeri del robot a ruote.
- `LeggiCross`: riconoscimento dei verdi coi colori (dove sta il nero rispetto al verde). Il codice ClaudeRob ha il suo
  controllo coi colori dopo YOLO (`VerificaVerde`, FIX 57 e seguenti).
