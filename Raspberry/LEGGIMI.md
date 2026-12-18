# Il BIOS del robot: `bios.py` (10/12, V69; pagina SuperTeam dalla V70)

Una schermata blu come il "Setup" dei vecchi computer, che parte **all'accensione** del robot:

- **conto alla rovescia di 5 s**: se nessuno tocca la tastiera parte da sola la versione di gara (come prima
  `avvia_ultima_versione.sh`, che il BIOS usa: modelli YOLO ricopiati se mancano, `Cingoli_GARA`, `avvio_robot.log`);
- premendo un tasto si entra nel **menu**:
  1. **Avvia una versione**: tutte le `Cingoli_V<n>` sul robot con impronta, modelli YOLO (4/4 o in rosso) e interruttori
     cambiati. Quando il programma del robot si chiude, si torna nel BIOS. **Dalla 1.7 (15/12)** anche le versioni col
     punto (`Cingoli_V7.1`): vengono dopo la V7 e prima della V8, anche per l'avvio automatico
     (`avvia_ultima_versione.sh` nuovo: va ricopiato in `~/` insieme a `bios.py`).
  2. **Interruttori**: i parametri vero/falso di `ViennaDataConf.py` della versione scelta, a gruppi (Ostacolo, Linea,
     Arena, Uscita, Arduino, Camere...), con la spiegazione e il numero del FIX. **Dalla 1.6 (14/12)** la spiegazione è
     in parole semplici: cosa fa, **ACCESO =**, **SPENTO =**, "Cambialo se" e un **consiglio** (lascia ACCESO / da provare /
     non toccare / solo laboratorio). Le spiegazioni stanno in `interruttori_spiegati.json`, accanto a `bios.py`: si
     correggono anche senza fare una versione nuova del robot. Se il file o una voce mancano, si vede il commento del codice.
     **Dalla 1.8 (17/12, chiesto da Battista per il robot a ruote)** ogni voce ha anche un **esempio** da ACCESO e uno da SPENTO; il tasto **I** apre la
     spiegazione intera su tutta la pagina. Le stesse spiegazioni da leggere al computer: [`INTERRUTTORI_SPIEGATI.md`](../INTERRUTTORI_SPIEGATI.md)
     (si rifà con `python3 Strumenti/spiega_interruttori.py`).
     Frecce, Invio/Spazio per ACCESO/SPENTO, `C` = come il codice, `F10` o `S` = salva. Si salvano in
     `impostazioni.json` nella cartella della versione: **il codice e l'impronta non cambiano**. Li legge la **V69 e dopo**
     (le versioni prima si possono lanciare, ma ignorano il file: il BIOS lo dice). Nella scatola nera:
     "BIOS: interruttori cambiati: ..." e il campo `impostazioni` nell'intestazione. Ogni salvataggio finisce in `~/bios.log`.
  3. **Versione di gara**: l'ultima copiata sul robot oppure una fissata (scrive `~/Cingoli_FISSA`).
  4. **Controllo dei pezzi**: Arduino (righe al secondo, laser, bussola, switch), camere, temperatura, disco, alimentazione.
  5. **Ultime scatole nere**: durata, LoP, interruttori cambiati.
  6. **Ripristina interruttori**: `impostazioni.json` diventa `impostazioni.json.bak` (non si cancella niente).
  7. **SuperTeam** (BIOS 1.1, V70): la comunicazione col robot compagno (Wi-Fi, Bluetooth, **LEGO SPIKE** con Pybricks):
     acceso/spento, i canali, la parola per partire, l'IP del compagno, il nome dello SPIKE...; a destra cosa dire al
     compagno (i nostri IP e porte). **P** = prova di collegamento dal vivo (si scrive una parola e parte, si vede cosa
     arriva; q = torna al BIOS). Per lo SPIKE, una volta sola: `sudo apt install python3-bleak`.

**F2 oppure Ctrl+B = torna al BIOS** (BIOS 1.2, 11/12; Ctrl+B dalla 1.5, 13/12: in VNC dal Mac F2 spesso non arriva, sul Mac serve
**fn+F2**; Ctrl+B arriva sempre. I tasti speciali ricevuti si scrivono in `~/bios_tasti.log`): mentre gira il programma del robot, F2 lo ferma come Ctrl+C (motori fermi,
scatola nera chiusa; se non si chiude in 6 s lo ferma a forza e spegne le uscite dei motori) e torna al menu. Il promemoria
è nel titolo della finestra. Prima di lanciare il programma il BIOS pulisce lo schermo: la cabina parte in alto.

**Finestra piccola** (BIOS 1.3, 11/12): la cabina vuole almeno 100 x 38; con meno la versione mostra il pannello vecchio
(righe LASER / ASSETTO / MOTORI). Prima di lanciare il programma il BIOS chiede al terminale di diventare 120 x 40; se resta
piccolo lo dice in rosso e aspetta Invio (al massimo 15 s). Ingrandendo la finestra anche dopo, la cabina compare da sola.
Lanciato a mano: `env LANG=C.UTF-8 LC_ALL=C.UTF-8 lxterminal --no-remote --geometry=120x40 -e python3 ~/bios.py`.

**Lettere strane ("â") nella cabina** (BIOS 1.4, 11/12): il Raspberry è in `it_IT@euro`, non in UTF-8, e un terminale aperto a
mano (anche in VNC) mostra male i caratteri della cabina, che si disegna anche storta. Se il BIOS si accorge che il terminale
non è in UTF-8, si riapre da solo in una finestra nuova 120 x 40 in UTF-8 (la finestra vecchia si può chiudere).

Per usarlo serve una tastiera collegata al robot o VNC. Senza tastiera parte tutto da solo.

![Accensione](../immagini/bios/1_accensione.png)
![Menu](../immagini/bios/2_menu.png)
![Interruttori](../immagini/bios/7_salvato.png)
![Interruttori spiegati (1.6)](../immagini/bios/interruttori_spiegati.png)
![SuperTeam](../immagini/bios/superteam.png)

Le schermate si rifanno con `python3 Strumenti_prove_Claude/prova_bios.py` (terminale finto, niente robot).

## Metterlo sul robot (una volta sola)

```
curl -L -o ~/bios.py https://raw.githubusercontent.com/Giooooonni93/Robocassano27/main/Raspberry/bios.py
curl -L -o ~/interruttori_spiegati.json https://raw.githubusercontent.com/Giooooonni93/Robocassano27/main/Raspberry/interruttori_spiegati.json
curl -L -o ~/avvia_ultima_versione.sh https://raw.githubusercontent.com/Giooooonni93/Robocassano27/main/Raspberry/avvia_ultima_versione.sh
chmod +x ~/bios.py ~/avvia_ultima_versione.sh
python3 ~/bios.py --subito          # prova: deve aprirsi il menu (Q per uscire)
cp ~/.config/labwc/autostart ~/.config/labwc/autostart.prima_del_bios
echo 'env LANG=C.UTF-8 LC_ALL=C.UTF-8 lxterminal --geometry=120x40 -e python3 /home/pi/bios.py &' > ~/.config/labwc/autostart
```

Per tornare all'avvio di prima: `cp ~/.config/labwc/autostart.prima_del_bios ~/.config/labwc/autostart`.
Altre opzioni: `python3 ~/bios.py --secondi 10` (attesa più lunga), `--subito` (niente attesa).

# Avvio semplice del robot: `avvia_robot.sh` (23/11)

Un solo comando, dal terminale del robot, da VNC **o anche da SSH** (la finestra si apre comunque sullo schermo del robot):

```
~/avvia_robot.sh          # parte l'ULTIMA versione (come all'accensione)
~/avvia_robot.sh 55       # parte la Cingoli_V55
```

Fa tutto da solo: ferma il programma del robot se sta già girando, apre la finestra grande 120 x 40 in UTF-8 (cabina con
le due camere) e, se il programma si chiude per un errore, la finestra **resta aperta** con le ultime scritte finché
premete Invio. Non cancella niente.

## Metterlo sul robot (una volta sola)

```
curl -L -o ~/avvia_robot.sh https://raw.githubusercontent.com/Giooooonni93/Robocassano27/main/Raspberry/avvia_robot.sh
curl -L -o ~/interruttori_spiegati.json https://raw.githubusercontent.com/Giooooonni93/Robocassano27/main/Raspberry/interruttori_spiegati.json
curl -L -o ~/avvia_ultima_versione.sh https://raw.githubusercontent.com/Giooooonni93/Robocassano27/main/Raspberry/avvia_ultima_versione.sh
chmod +x ~/avvia_robot.sh ~/avvia_ultima_versione.sh
```

## Scritte della cabina più grandi (24/11)

La grandezza delle scritte la decide il terminale, non il programma. Una volta sola, dal terminale del robot:
```
sed -i 's/^fontname=.*/fontname=Monospace 13/' ~/.config/lxterminal/lxterminal.conf
```
(oppure, in una finestra di lxterminal: Modifica > Preferenze > Carattere). Poi `~/avvia_robot.sh`. Controllate che la
cabina stia ancora nello schermo: nella finestra `tput cols; tput lines` deve dare almeno 100 e 38. Se è più piccola provate
12; se c'è spazio 14. Per tornare come prima: `Monospace 10`.

---

# Avvio del robot con l'ultima versione

`avvia_ultima_versione.sh` (12/11) fa partire il robot **sempre con l'ultima versione** copiata sul Raspberry. Così non
serve più il comando `ln -sfn ... ~/Cingoli_GARA` a ogni versione nuova.

A ogni accensione:
1. sceglie la cartella `~/Cingoli_V<n>` con il **numero più alto** che contiene `RwdFoto.py` (una cartella vuota o
   copiata a metà viene saltata; nomi come `Cingoli_V46_copia` vengono ignorati);
2. se mancano **o sono vuoti** (26/11: copia interrotta, file a 0 byte, YOLO dava `IndexError: list index out of range`), ci copia
   i **4 modelli YOLO** da `/home/pi` o dall'ultima versione che li ha buoni; quelli vuoti li sposta in `~/modelli_rotti_<data>`;
3. rende eseguibile `avvia.sh`;
4. sposta `~/Cingoli_GARA` su quella cartella, scrive quale versione parte (con l'impronta) e la fa partire.

Quello che fa lo scrive anche in `~/avvio_robot.log`. Non cancella niente.

## Restare su una versione (per esempio per tornare indietro)

```
echo Cingoli_V43 > ~/Cingoli_FISSA
```
Finché c'è questo file parte quella versione. Per tornare all'ultima: `rm ~/Cingoli_FISSA`.

## Metterlo sul robot (una volta sola)

Dal terminale del robot (`pi@master:~ $`):
```
curl -L -o ~/interruttori_spiegati.json https://raw.githubusercontent.com/Giooooonni93/Robocassano27/main/Raspberry/interruttori_spiegati.json
curl -L -o ~/avvia_ultima_versione.sh https://raw.githubusercontent.com/Giooooonni93/Robocassano27/main/Raspberry/avvia_ultima_versione.sh
chmod +x ~/avvia_ultima_versione.sh
cp ~/.config/labwc/autostart ~/.config/labwc/autostart.prima_del_12nov_ultima
echo 'env LANG=C.UTF-8 LC_ALL=C.UTF-8 lxterminal --geometry=120x40 -e /home/pi/avvia_ultima_versione.sh &' > ~/.config/labwc/autostart
```
Poi `sudo reboot`. Per tornare all'avvio di prima:
`cp ~/.config/labwc/autostart.prima_del_12nov_ultima ~/.config/labwc/autostart`.

## Avviarlo a mano dal terminale del robot (in VNC, non da SSH)

```
env LANG=C.UTF-8 LC_ALL=C.UTF-8 ~/avvia_ultima_versione.sh
```
Prima controllate che non stia già girando: `pgrep -af RwdFoto`.
