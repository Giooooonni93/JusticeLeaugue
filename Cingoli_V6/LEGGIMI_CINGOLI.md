# Robot coi cingoli – il primo avvio (Cingoli V6)

Da fare **in quest'ordine**, la prima volta e ogni volta che si cambia qualcosa di meccanico (servo, GY-511, cuoppo).
Tutto si fa sul Raspberry, dalla cartella `~/Cingoli_V6`, con il programma di gara **chiuso** (un solo programma alla
volta può usare la porta dell'Arduino). Le tarature finiscono in `~/taratura_cingoli/` e valgono per tutte le versioni.

## 0bis. PRIMA DI TUTTO: il BNO055 al banco
Come si fa una prova, passo per passo: `ISTRUZIONI_PROVE.md` (cartella principale).

1. Rifate le saldature della scheda WCMCU-055 (connettore a pettine, cavetti corti). COM3 / I2C-SEL a **GND** (indirizzo
   **0x28**: 0x29 è l'indirizzo dei laser all'accensione).
2. Caricate `Arduino/ProvaBNO055/ProvaBNO055.ino` (monitor seriale a 115200): deve trovare 0x28 e "Chip ID 0xA0".
3. **Prova A**: giri di 90 gradi contro una squadra, 10 volte: deve tornare a 0 entro 1-2 gradi. **Prova B**: ferma 5
   minuti: scrivete di quanto si sposta la rotta (sotto 5 gradi = bene). Mandate i numeri a Claude.

## 0. L'Arduino Nano ESP32
1. IDE di Arduino: Strumenti > Scheda > **Arduino Nano ESP32**; Strumenti > Pin Numbering > **By Arduino pin (default)**.
2. Libreria: **VL53L1X** (Pololu). Il GY-511 non ha bisogno di librerie.
3. Aprire `Arduino/InoSensorCingoli_V3/InoSensorCingoli_V3.ino` (dalla Cingoli V6; prima `_V2`; librerie anche Adafruit BNO055 e
   Adafruit Unified Sensor), Verifica, Carica. La Nano ESP32 va alimentata SOLO dal cavo USB del Raspberry.
4. Monitor seriale: deve scrivere `READY CINGOLI V3` e poi 50 righe al secondo di **16 numeri**:
   `laser_sx,laser_fr,laser_dx,laser_cuoppo(mm),rotta,rollio,beccheggio,ax,ay,az,mx,my,mz,switch1,switch2,riavvii`
   (rotta -999 = BNO055 non trovato; ax...mz a 0 = GY-511 non montato).
   Col robot fermo e in piano uno tra ax, ay, az vale circa 1000 (è la gravità). Se compare `GY-511 FAIL` o
   `VL53L1X #n FAIL`: fili. La Nano ESP32 lavora a **3,3 V**: i pin non sopportano 5 V.
5. Sul Raspberry compare come `/dev/ttyACM0`.

## 1. I cingoli: `python3 TaraCingoli.py`
I servo sono **digitali e senza vite**: il punto in cui stanno fermi si trova solo così.
1. Robot **sollevato** (cingoli in aria). Prova **z** per il cingolo sinistro e poi per il destro: si trova il fermo,
   poi il programma sale e scende di un tick alla volta e voi dite quando il cingolo comincia a girare (zona morta).
   Alla fine dite in che verso spinge il robot.
2. Prova **m**: quanti tick servono per la velocità massima (quando non va più veloce).
3. Prova **s**: togliendo il segnale i servo si fermano? Se sì, si può mettere `CINGOLI_FERMO_SENZA_SEGNALE = True`.
4. **w** per salvare. Poi il robot **a terra**: prova **d** (va dritto?) finché curva meno di 2-3 gradi, **v** (cm al
   secondo, col metro). La prova **g** (gradi al secondo girando) si fa DOPO la taratura del GY-511.

## 2. Il GY-511 (dalla V5 solo di RISERVA, se c'è): `python3 TaraGY511.py`
Il GY-511 **non ha il giroscopio**: la rotta viene dalla bussola, che va tarata col robot **completo** (batteria,
cingoli, cuoppo, tutto avvitato).
1. Prova **a**: controlla come è montato (assi). Se dice NO, cambiare `GY511_ASSE_AVANTI` / `GY511_ASSE_SINISTRA` in
   `ViennaDataConf.py` e rifare.
2. Prova **z** su un piano in bolla (zero del beccheggio e del rollio).
3. Prova **c**: il robot gira da solo sul posto per due giri (motori accesi: così la taratura conosce anche il campo
   dei servo). Lontano da ferro e termosifoni, meglio sulla pista. Oppure **t**, a mano, in tutte le direzioni.
   Deve dire che il campo varia meno del 20%.
4. Prova **v**: guardate la rotta mentre girate il robot a mano, e il disturbo quando partono i motori.
5. **w** per salvare. Poi tornate a `TaraCingoli.py`, prova **g** (gradi al secondo) e salvate.

## 3. Il cuoppo: `python3 TaraCuoppo.py`
1. Con `+ - ++ --` o con un numero portate il cuoppo nelle quattro posizioni e scrivete `su`, `meta`, `giu`, `scarico`.
   **Piano verso 0 e 180**: se il servo ronza e forza, tornate indietro.
2. `prova`: il giro completo, come in gara.
3. `p`: il laser senza pallina, con l'argento e con la nera: calcola le soglie. Se dice che si sovrappongono, il
   laser va spostato.
4. `pl` (dalla V2): mettete la pallina dove il cuoppo, scendendo, la prende in pieno; il programma legge il laser
   ANTERIORE e lo salva: in gara il robot si avvicina alla pallina finché il laser legge quel valore.
5. **w** per salvare.

## 3bis. La scheda audio (Waveshare WM8960 Audio HAT, 2 casse)
Il robot suona quando vede un verde e quando supera qualcosa (ostacolo, rampa, altalena, arena, palline, uscita, arrivo).
1. La scheda si monta sui 40 pin del Raspberry. Usa l'I2C (indirizzo 0x1a: nessun conflitto con le PCA9685 0x40 e 0x41)
   e i pin GPIO 18, 19, 20, 21 (I2S). I relè dei LED (GPIO 22 e 23) e gli altri fili sul connettore vanno portati sopra
   la scheda (connettore passante).
2. Sul Raspberry Pi 5, in `/boot/firmware/config.txt` aggiungere (DA VERIFICARE sul nostro Raspberry):
   ```
   dtparam=i2s=on
   dtoverlay=wm8960-soundcard
   ```
   e riavviare. `aplay -l` deve mostrare una scheda `wm8960soundcard`. Se non c'è, si usa il programma di
   installazione di Waveshare (pagina "WM8960 Audio HAT" del loro wiki).
3. `alsamixer` (F6 per scegliere la scheda wm8960): alzare **Speaker** e **Playback**, e accendere (tasto M) le voci
   **Left Output Mixer PCM** e **Right Output Mixer PCM**. Poi `sudo alsactl store` per ricordarle all'accensione.
4. `python3 ProvaSuoni.py`: elenca le schede e suona tutti i suoni. Se non si sente niente ma la scheda c'è, in
   `ViennaDataConf.py` mettere `SUONI_DISPOSITIVO = "plughw:CARD=wm8960soundcard"`.
5. Suoni vostri: un file `~/suoni_cingoli/<nome>.wav` (nomi: verde_sinistra, verde_destra, dietrofront, ostacolo,
   rampa, altalena, interruzione, arena, pallina, salvata, uscita, arrivo) prende il posto della nota. Corti (sotto 1 s)!
6. Per gareggiare in silenzio: `SUONI = False`.

## 3quater. Il BIOS (dalla V5)
All'accensione la schermata blu del BIOS (`Raspberry/bios.py`, istruzioni in `Raspberry/LEGGIMI.md`): si sceglie la
versione, si cambiano gli interruttori senza toccare il codice, si prepara la prova a squadre (pagina 7).

## 3ter. Prove a squadre (SuperTeam)
Tutto in `SQUADRA_LEGGIMI.md` (anche in inglese per l'altra squadra). Prova: `python3 ProvaSquadra.py`.

## 4. La prima gara
`./avvia.sh` (o `python3 RwdFoto.py`). Nella scatola nera (`run_..._CingoliV1.jsonl`) ci sono anche il laser del
cuoppo (`cuo`) e la bussola (`gy`: bussola grezza, disturbo %, se sta correggendo). In cabina, "stimata: bussola non
creduta" vuol dire che in quel momento la rotta viene solo dai motori.

## Cose da decidere con la squadra
- La pallina esce **dietro**, dall'apertura sul retro (confermato): davanti al triangolo il robot si gira e ci arriva
  **in retromarcia** (`SCARICO_DI_SCHIENA = True`). Da provare: quanta retromarcia serve (`SCARICO_RETRO_S`) perché la
  pallina cada dentro il triangolo e non sul bordo.
- Il cuoppo tiene **una pallina alla volta** (come la pinza)? Il programma ne porta una alla volta.
- Le velocità (`Vel`, `VelCrs`, `VelArena`, `VelRuota`) e i tempi delle manovre sono quelli del robot a ruote: vanno
  rifatti guardando le scatole nere.
