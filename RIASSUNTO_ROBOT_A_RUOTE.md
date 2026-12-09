# RoboCassano – il robot a ruote (ClaudeRob): cosa abbiamo fatto (fino al 09/12/2026)

Riassunto da tenere come riferimento per il nuovo robot coi cingoli. Repository: `Giooooonni93/Robocassano27`.

## 1. Il robot a ruote
- **Cervello:** Raspberry Pi 5, programma in Python (`RwdFoto.py` + classi `Vienna*.py`), avvio automatico all'accensione.
- **Occhi:** 2 camere (linea in basso, arena inclinata) con 4 modelli YOLO NCNN: linea e incroci (`Cross3`), palline (`PalCol3`),
  triangoli (`TrianFull3`), uscita/ingresso (`Exit3`). I modelli stanno solo sul Raspberry: **da mettere su GitHub**.
- **Sensi:** Arduino Nano con 3 laser VL53L1X (sinistro, davanti, destro), giroscopio BNO055, 2 switch. Manda 20 righe al secondo di 10
  numeri a 230400 baud. Nano classica tarocca (non si riprogramma più), Nano ESP32 in prova (sketch di Gioele, da sistemare).
- **Gambe:** 4 servo a rotazione continua Feetech FS5106R (uno per ruota), PCA9685. Sotto circa 40 di sterzo non girano.
- **Mani:** braccio con servo DM996 e pinza.
- **Energia:** LiPo 3S 2200 mAh, 3 buck.

## 2. Come lavoriamo (le regole che hanno funzionato)
1. **La scatola nera** (`run_*.jsonl`, una per run, 10 campioni al secondo, eventi in chiaro): ogni correzione nasce da lì, mai da
   un'idea a caso. Metodo: trovare l'evento, guardare i dati secondo per secondo, capire la causa fisica, riprodurla nel
   simulatore, correggere, dimostrare la correzione con una prova prima/dopo.
2. **Il simulatore** (Python + numpy + opencv): piste RoboCup a piastrelle, la pista della scuola con ponte, tunnel e altalena,
   luci e ombre, cono del laser, guasti (giroscopio bloccato, laser falsi, Arduino muto). Ogni versione si confronta con la
   precedente. Limite: YOLO è un "oracolo", il laser laterale è un raggio sottile, gli ostacoli sono piccoli.
3. **Versioni:** ogni modifica è una versione nuova in una cartella nuova (`ClaudeRob_V<n>`), ogni correzione è un `[FIX n]` nel
   codice con il suo perché, CHANGELOG e LEGGIMI_MODIFICHE aggiornati, ogni funzione nuova con un **interruttore** in
   `ViennaDataConf.py` (sul robot si spegne senza fare una versione nuova).
4. **GitHub come nelle aziende:** `main` protetto, si lavora su rami, versioni prenotate con le issue ("V<n> – nome – argomento"),
   pull request con le tre domande (che problema, cosa cambia, come sappiamo che funziona), **controllo automatico** a ogni pull
   request (compila, contiene tutti i FIX, file in CRLF, gare nel simulatore contro la versione prima). Unisce solo il prof.
5. **Sul robot:** impronta del codice nella scatola nera (si sa sempre quale versione ha girato), cabina di pilotaggio nel
   terminale (laser, assetto, cronometro, LoP, stato dell'Arduino, prove superate).

## 3. Le versioni e i FIX principali (V39 → V65, FIX 104 → 159)
| Versioni | Cosa hanno risolto |
|---|---|
| V39-V41 | Uscita col laser davanti; LoP che piantava il programma; falsi "non avanzo" all'ingresso |
| V42-V44 | Cabina di pilotaggio; una scatola nera per run con le LoP dentro; un solo programma alla volta |
| V45 | Falso ingresso in mezzo alla pista (il laser davanti deve vedere l'arena) |
| V46-V48 | Camera della linea: fuoco fisso, esposizione bloccata, soglia del nero automatica (Otsu); luce e metadati delle camere |
| V50-V53 | Verde in discesa e in salita; fessure nel tunnel; niente salto all'arena; taratura sicura della camera; rotonda in cima alla rampa; robot sul muso dopo l'altalena |
| V54-V57 | Fermo sopra la linea rossa; la LoP non azzera la gara; pallina nera presa per argento; ricerca libera dopo una LoP; camera arena al buio |
| V58-V61 | Verde in salita ricordato; angoli dell'arena; destra-sinistra senza fine; ostacolo preso per rampa; scatola dell'ostacolo presa per l'ingresso; bordo della pista vicino all'ostacolo |
| V62-V63 | Salti finti della bussola (BNO055); uscita in discesa; Arduino che si stacca (motori fermi e porta riaperta) e stato in cabina |
| V64 | Uscita dall'arena: fermo appena fuori sulla linea giusta, uscita cercata prima con la camera; argento preso di sbieco |
| V65 (pull request #77, da unire) | Camera arena che si ferma non blocca più il programma; incastrato allo stipite; ostacolo seguendo il contorno col laser (spento, da provare) |

## 4. Le lezioni (valgono anche per il robot coi cingoli)
- **Hardware prima del software:** molti "errori" erano cavi o sensori: cavo flat della camera (camera che si ferma), USB
  dell'Arduino (si stacca con i disturbi), BNO055 che si blocca (-2, -2, 0) o salta di 50-150 gradi (magnetometro), modelli YOLO
  copiati a 0 byte. Cavi corti e fissati, connettori bloccati, controllo dei modelli all'avvio.
- **Mai aspettare per sempre:** ogni lettura (camera, seriale, I2C) deve avere un tempo massimo; un sensore che tace = motori fermi.
- **Il robot deve accorgersi di essere fermo:** laser che non cambiano, immagine che non cambia, rotta che non cambia = incastrato.
- **Luce:** la camera della linea va tarata sulla pista (esposizione e soglia), con un avviso quando la luce cambia.
- **Le porte dell'arena sono il punto più difficile:** stipiti, ingresso e uscita vicini, linea che riparte subito dopo l'uscita.
- **Un interruttore per ogni idea nuova:** se in gara va peggio, si spegne in 10 secondi.
- **Il simulatore aiuta ma non basta:** le scatole nere vere decidono.

## 5. Cose aperte sul robot a ruote
- Unire la V65 e provarla (contorno dell'ostacolo con `OST_SEGUI_CONTORNO = True`).
- Gioele: V66 (le sue modifiche dalla V64: doppia curva, scarico verificato, ordine delle palline, riserva di tempo).
- Nano ESP32: sketch di Gioele da sistemare (riavviare solo il laser che non va, watchdog) e provare.
- BNO055 che si blocca: fissaggio e fili.
- Modelli YOLO su GitHub.
