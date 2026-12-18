# Gli interruttori spiegati (Cingoli_V7)

Le stesse spiegazioni del BIOS (menu **2 Interruttori**, tasto **I** per la spiegazione intera). Il testo sta in [`Raspberry/interruttori_spiegati.json`](Raspberry/interruttori_spiegati.json): se una frase non si capisce, si corregge lì e si rifà questa pagina con `python3 Strumenti/spiega_interruttori.py`. L'elenco tecnico (righe del codice, FIX) è in [`INTERRUTTORI.md`](INTERRUTTORI.md).

## Prima di tutto: le regole delle LoP

Quando lo switch si spegne e si riaccende, il programma fa questi conti, in quest'ordine:

1. **`AZZERA_CONTATORI_A_OGNI_AVVIO`** SPENTO: non fa nessun conto, il robot riparte come se niente fosse. Le regole qui sotto
   non partono mai. Va tenuto **ACCESO**.
2. **`LOP_TIENE_LA_GARA`**: switch spento più di 2 minuti (o prima accensione) = **gara nuova**, si azzera tutto.
   Meno di 2 minuti = **LoP**: palline, arena e uscita restano come erano, e si guarda **dove** era il robot:

| Dove era il robot alla LoP | Regola | Cosa fa quando riparte |
|---|---|---|
| dentro l'arena, palline **non ancora finite** | `ARENA_LIBERA_DOPO_LOP` | ricerca libera: porta ogni pallina che vede nel suo triangolo |
| dentro l'arena, palline **finite**, cercava l'uscita | `ARENA_RIENTRO_USCITA` | cerca subito l'uscita, niente palline |
| **già uscito** dall'arena, rimesso prima dell'ingresso | `LOP_RIFAI_ARENA` | per 60 s l'ingresso vale di nuovo: se lo ritrova rientra e ricontrolla le palline |
| durante l'**ingresso** nell'arena | `INGRESSO_LOP_ANNULLA` | l'ingresso non conta: riparte dal seguilinea e rientra davvero |

Sono quattro regole diverse perché ognuna vale in un posto diverso: non si pestano i piedi.

## Cingoli, cuoppo, giroscopio

### `CINGOLI`  ·  nel codice ACCESO  ·  FIX 160

Il robot si muove coi due cingoli (un servo per lato).

- 🟢 **ACCESO:** Due servo, ognuno col suo "fermo" dalla taratura (TaraCingoli.py).
  - *Esempio:* Il robot parte sulla linea: i due cingoli girano ognuno col suo fermo tarato e in rettilineo va dritto.
- 🔴 **SPENTO:** Quattro ruote come il robot a ruote: serve solo per il vecchio simulatore.
  - *Esempio:* Il programma comanda quattro ruote che non ci sono: i cingoli girano coi numeri sbagliati e il robot sbanda.
- **Cambialo se:** Mai sul robot coi cingoli.
- **Consiglio:** lascia ACCESO

### `CINGOLI_FERMO_SENZA_SEGNALE`  ·  nel codice SPENTO  ·  FIX 160

Come si ferma un cingolo: togliendo il segnale al servo invece di mandargli il "fermo".

- 🟢 **ACCESO:** Il servo riceve zero impulsi e si ferma (se è un servo che si ferma senza segnale).
  - *Esempio:* TaraCingoli.py ha visto che i servo stanno fermi senza impulsi: allo STOP il robot è fermo del tutto.
- 🔴 **SPENTO:** Il servo riceve il valore di "fermo" trovato con TaraCingoli.py.
  - *Esempio:* Allo STOP il servo riceve il suo fermo (per esempio 307): se il fermo è tarato bene il robot sta fermo.
- **Cambialo se:** Accendilo solo se TaraCingoli.py (prova s) ha visto che i servo si fermano davvero senza segnale.
- **Consiglio:** lascia SPENTO finché non è provato

### `GY511`  ·  nel codice ACCESO  ·  FIX 162

L'Arduino manda anche i numeri del GY-511 (accelerometro e bussola).

- 🟢 **ACCESO:** Se il BNO055 manca, la rotta viene dal GY-511 (bussola + motori).
  - *Esempio:* Il BNO055 si stacca a metà gara: la rotta continua col GY-511 e le girate restano quasi giuste.
- 🔴 **SPENTO:** Il GY-511 non si usa.
  - *Esempio:* Il BNO055 si stacca: la rotta la danno solo i motori, e dopo qualche girata sbaglia di parecchi gradi.
- **Cambialo se:** Il GY-511 non è montato o dà numeri strani.
- **Consiglio:** lascia ACCESO

### `ROTTA_FUSA`  ·  nel codice ACCESO  ·  FIX 163

Solo col GY-511: la rotta la danno i motori e la bussola la corregge piano piano.

- 🟢 **ACCESO:** I salti della bussola (ferro, motori) non spostano la rotta.
  - *Esempio:* Col GY-511 il robot passa vicino al ferro sotto la pista: la bussola salta di 30 gradi ma la rotta resta ferma.
- 🔴 **SPENTO:** Rotta della sola bussola, salti compresi.
  - *Esempio:* Stessa scena: la rotta salta di 30 gradi e il robot sterza per correggere un errore che non c'è.
- **Cambialo se:** Mai, se si usa il GY-511.
- **Consiglio:** lascia ACCESO

### `CUOPPO`  ·  nel codice ACCESO  ·  FIX 164

Al posto della pinza il robot ha il cuoppo (cilindro con gli elastici).

- 🟢 **ACCESO:** Presa e scarico col cuoppo.
  - *Esempio:* In arena il robot si mette sopra la pallina, il cuoppo scende, gli elastici la tengono e il cuoppo risale.
- 🔴 **SPENTO:** Pinza del robot a ruote: sul cingolato non c'è.
  - *Esempio:* Il robot prova ad aprire e chiudere una pinza che non c'è: la pallina resta per terra.
- **Cambialo se:** Mai sul robot coi cingoli.
- **Consiglio:** lascia ACCESO

### `CUOPPO_LASER`  ·  nel codice ACCESO  ·  FIX 164

Il laser dentro il cuoppo dice se la pallina è stata presa.

- 🟢 **ACCESO:** Se il laser dice "vuoto" il robot riprova la presa.
  - *Esempio:* Il cuoppo risale ma la pallina è scappata: il laser dice vuoto e il robot riprova subito.
- 🔴 **SPENTO:** Il robot si fida dello switch 1, come il robot a ruote.
  - *Esempio:* Stessa scena: il robot va al triangolo convinto di avere la pallina e scarica il vuoto.
- **Cambialo se:** Il laser del cuoppo dà letture sbagliate (pallina presa ma "vuoto").
- **Consiglio:** lascia ACCESO

### `SCARICO_DI_SCHIENA`  ·  nel codice ACCESO  ·  FIX 165

La pallina esce dall'apertura DIETRO il robot.

- 🟢 **ACCESO:** Davanti al triangolo il robot si gira e ci arriva in retromarcia.
  - *Esempio:* Davanti al triangolo verde il robot fa mezzo giro, ci arriva di schiena e il cuoppo si gira: la pallina esce dietro, dentro il triangolo.
- 🔴 **SPENTO:** Scarica davanti, col muso verso il triangolo.
  - *Esempio:* Il robot scarica col muso verso il triangolo: col cuoppo di adesso la pallina esce dalla parte sbagliata.
- **Cambialo se:** Il cuoppo viene cambiato e la pallina esce davanti.
- **Consiglio:** lascia ACCESO

### `PRESA_COL_LASER`  ·  nel codice ACCESO  ·  FIX 168

Avvicinandosi alla pallina il robot usa il laser davanti (che la vede).

- 🟢 **ACCESO:** Si ferma quando la pallina è proprio sotto il cuoppo (PRESA_LASER_CM).
  - *Esempio:* Il laser davanti vede la pallina a 12 cm: il robot avanza piano e si ferma quando è proprio sotto il cuoppo.
- 🔴 **SPENTO:** Avanti e indietro a tempo, come la Cingoli V1 (nel simulatore: nessuna pallina presa).
  - *Esempio:* Il robot avanza per un tempo fisso: se la pallina era più lontana o più vicina il cuoppo scende a vuoto.
- **Cambialo se:** Il laser davanti non vede le palline (montato più in alto).
- **Consiglio:** lascia ACCESO

## Suoni

### `SUONI`  ·  nel codice ACCESO  ·  FIX 170

Il robot suona quando vede un verde e quando supera qualcosa.

- 🟢 **ACCESO:** Suoni dalle casse della scheda WM8960 (mai attese: il robot non rallenta).
  - *Esempio:* Il robot vede un verde a sinistra: si sente il suono del verde dalle casse, e il robot non rallenta.
- 🔴 **SPENTO:** Robot muto.
  - *Esempio:* Il robot fa tutta la gara in silenzio: nessun aiuto a capire cosa ha visto.
- **Cambialo se:** In gara i suoni disturbano, o la scheda audio non va.
- **Consiglio:** a scelta della squadra

## Ostacolo

### `OST_RAMPA_VERIFICA`  ·  nel codice ACCESO  ·  FIX 142

Quando il muso si alza davanti a qualcosa, il robot controlla se è davvero una rampa o se ha urtato l'ostacolo.

- 🟢 **ACCESO:** Avanza piano 1,5 s: se sale oltre 14 gradi è una rampa, se no è l'ostacolo e lo aggira.
  - *Esempio:* Davanti c'è la scatola dell'ostacolo e il muso si alza di 7 gradi toccandola: il robot capisce che non è una rampa e la aggira.
- 🔴 **SPENTO:** Ogni muso alzato è una rampa (prima della V59 l'ostacolo veniva preso per una rampa).
  - *Esempio:* 24/11, V58: il robot ha preso l'ostacolo per una rampa e ha continuato a spingerlo.
- **Cambialo se:** Il robot si ferma all'inizio delle rampe vere.
- **Consiglio:** lascia ACCESO

### `OST_BORDO`  ·  nel codice ACCESO  ·  FIX 148

Mentre aggira l'ostacolo, se la camera vede il bordo della pista torna indietro e passa dall'altra parte.

- 🟢 **ACCESO:** Non cade dalla pista girando intorno all'ostacolo.
  - *Esempio:* Il robot aggira l'ostacolo a sinistra, ma a sinistra finisce la pista: la camera vede poco bianco, torna indietro e passa a destra.
- 🔴 **SPENTO:** Aggira sempre dal lato scelto, anche se c'è il bordo.
  - *Esempio:* Il robot gira intorno all'ostacolo dal lato del bordo e cade dalla pista.
- **Cambialo se:** Si ferma o torna indietro senza motivo vicino all'ostacolo.
- **Consiglio:** lascia ACCESO

### `OST_SEGUI_CONTORNO`  ·  nel codice SPENTO  ·  FIX 157

Aggira l'ostacolo seguendone il bordo con il laser laterale, invece di fare un rettangolo fisso.

- 🟢 **ACCESO:** Gira stretto intorno all'ostacolo, a circa 9 cm.
  - *Esempio:* Ostacolo rotondo: il robot ci gira intorno a circa 9 cm, come seguendo un muro, e ritrova la linea dall'altra parte.
- 🔴 **SPENTO:** Fa il rettangolo di sempre (più largo).
  - *Esempio:* Il robot fa un rettangolo largo intorno all'ostacolo (04/12: giro largo di 16-23 s).
- **Cambialo se:** Perde la linea dopo l'ostacolo o lo tocca. Serve il laser del lato dove gira.
- **Consiglio:** da provare (oggi spento)

## Linea, verdi, incroci

### `VERDE_SALITA_AVANZA`  ·  nel codice ACCESO  ·  FIX 118

Verde visto in salita: avanza fino all'incrocio prima di girare.

- 🟢 **ACCESO:** Gira sopra l'incrocio, non prima.
  - *Esempio:* Verde a destra a metà rampa: il robot sale fino all'incrocio e gira con le ruote sopra l'incrocio.
- 🔴 **SPENTO:** Si ferma e gira subito (girava 13 cm prima).
  - *Esempio:* 16/11: in salita il robot girava 13 cm prima dell'incrocio e usciva dalla linea.
- **Cambialo se:** In salita sbaglia la svolta al verde.
- **Consiglio:** lascia ACCESO

### `VERDE_SALITA_FINISCI`  ·  nel codice ACCESO  ·  FIX 135

Verde visto in salita: prima finisce la salita, poi cerca l'incrocio.

- 🟢 **ACCESO:** Non gira mentre è ancora inclinato.
  - *Esempio:* Rotonda in cima alla rampa: il robot finisce la salita e gira solo quando è in piano.
- 🔴 **SPENTO:** Prova a girare anche sulla rampa.
  - *Esempio:* 23/11, V56: il robot provava a girare ancora inclinato e prendeva il ramo sbagliato.
- **Cambialo se:** Alla rotonda in cima alla rampa va dritto.
- **Consiglio:** lascia ACCESO

### `OSCILLA_CONTROLLO`  ·  nel codice ACCESO  ·  FIX 141

Se nel seguilinea sterza a destra e a sinistra senza avanzare, si ferma e decide.

- 🟢 **ACCESO:** Dopo 6 s di destra-sinistra si ferma, guarda il verde o passa l'angolo.
  - *Esempio:* Angolo della piastrella col quadrato: dopo 6 s di destra-sinistra il robot si ferma, cerca il verde e poi passa l'angolo.
- 🔴 **SPENTO:** Può restare a oscillare per sempre in un angolo.
  - *Esempio:* 23/11 12:25, V57: il robot ha oscillato a lungo nello stesso angolo.
- **Cambialo se:** Si ferma in tratti dove seguiva bene.
- **Consiglio:** lascia ACCESO

### `CURVA_RECUPERO`  ·  nel codice ACCESO  ·  FIX 180

(Gioele, V72) In curva, se il robot spinge sempre dallo stesso lato senza girare, si rimette sulla linea.

- 🟢 **ACCESO:** Ruota di 12 gradi verso la curva e fa un passo.
  - *Esempio:* Curva stretta: il robot spinge a destra ma non gira (ruota bloccata contro qualcosa); dopo qualche spinta ruota di 12 gradi e riparte.
- 🔴 **SPENTO:** Come la V71.
  - *Esempio:* Il robot continua a spingere dallo stesso lato senza muoversi finché non arriva la LoP.
- **Cambialo se:** Fa manovre strane nelle curve normali.
- **Consiglio:** da provare

### `VERDE_DISCESA_AVANZA`  ·  nel codice ACCESO  ·  FIX 115

Verde visto in discesa: avanza fino all'incrocio e gira lì.

- 🟢 **ACCESO:** Gira sopra l'incrocio in fondo alla discesa.
  - *Esempio:* Incrocio con due verdi in fondo alla discesa: il robot arriva sopra l'incrocio e gira di 90 gradi.
- 🔴 **SPENTO:** Torna indietro e poi gira (andava dritto 4 volte su 4).
  - *Esempio:* 13/11, V48: in fondo alla discesa il robot andava dritto 4 volte su 4.
- **Cambialo se:** In discesa sbaglia la svolta al verde.
- **Consiglio:** lascia ACCESO

### `CONTROLLO_VERDE`  ·  nel codice ACCESO

Secondo parere sui verdi: controlla con i colori che il verde sia prima dell'incrocio.

- 🟢 **ACCESO:** Gira solo se anche i colori confermano il verde.
  - *Esempio:* YOLO vede un verde dopo l'incrocio (non vale): i colori dicono che è dalla parte sbagliata e il robot va dritto.
- 🔴 **SPENTO:** Decide solo YOLO.
  - *Esempio:* Il robot gira per un verde che stava dopo l'incrocio e sbaglia strada.
- **Cambialo se:** Ignora verdi veri (luce strana sul verde).
- **Consiglio:** lascia ACCESO

### `DIETRO_CONFERMA`  ·  nel codice ACCESO  ·  FIX 79

Dietrofront (doppio verde) solo se è sicuro.

- 🟢 **ACCESO:** Il doppio verde deve essere confermato dai colori e rivisto da fermo.
  - *Esempio:* Due verdi veri: il robot si ferma, li rivede, i colori confermano e fa il dietrofront.
- 🔴 **SPENTO:** Fa dietrofront appena YOLO vede due verdi.
  - *Esempio:* Un riflesso fa vedere a YOLO due verdi: il robot fa dietrofront senza motivo.
- **Cambialo se:** Non fa il dietrofront sui doppi verdi veri.
- **Consiglio:** lascia ACCESO

### `GAP_SEGUI_FINO_AL_VUOTO`  ·  nel codice ACCESO  ·  FIX 62

Interruzione della linea (il nastro nero finisce e riprende più avanti, fino a 20 cm dopo). Decide COME il robot attraversa il pezzo senza linea.

- 🟢 **ACCESO:** Il robot continua a seguire il nastro fino all'ultimo centimetro, guarda in che direzione va l'ultimo pezzo e attraversa il vuoto dritto in quella direzione, tenendo la rotta col giroscopio.
  - *Esempio:* Il nastro arriva un po' storto all'interruzione: il robot si mette nella stessa direzione dell'ultimo pezzo e dall'altra parte ritrova la linea.
- 🔴 **SPENTO:** Il robot si ferma appena YOLO vede l'interruzione ("Di"), arretra un po', si allinea alla linea che vede e poi va dritto (il metodo vecchio, V23).
  - *Esempio:* Se YOLO vede l'interruzione quando il robot è ancora lontano dalla fine del nastro, si allinea a un pezzo di linea storto e attraversa nella direzione sbagliata.
- **Cambialo se:** Alle interruzioni il robot sbaglia direzione spesso e con il metodo vecchio va meglio.
- **Consiglio:** lascia ACCESO

### `GAP_SEGUI_FILTRO_RIGHE`  ·  nel codice ACCESO  ·  FIX 116

Lavora insieme a GAP_SEGUI_FINO_AL_VUOTO. Mentre segue il nastro fino alla fine, il robot non prende per linea le righe nere SOTTILI: fessure tra le piastrelle, bordi dello scotch, ombre strette. In più non può girare più di 45 gradi in tutto.

- 🟢 **ACCESO:** Le righe più sottili di 15 pixel (il nastro vero è circa 70) vengono cancellate dall'immagine prima di decidere dove andare.
  - *Esempio:* Nel tunnel (13/11) il nastro finisce e sotto la camera c'è la fessura tra due piastrelle: il robot la ignora e attraversa dritto.
- 🔴 **SPENTO:** Anche le fessure e lo scotch contano come linea, e non c'è il limite dei 45 gradi.
  - *Esempio:* 13/11, V48: alla fine del nastro nel tunnel il robot ha inseguito la fessura tra le piastrelle ed è girato di 105 gradi, uscendo dal percorso.
- **Cambialo se:** Il robot perde linee vere molto sottili (per esempio una linea disegnata a pennarello invece che col nastro).
- **Consiglio:** lascia ACCESO

### `RECUPERO_SICURO`  ·  nel codice ACCESO

Linea persa (la camera vede solo bianco, YOLO dice "Bi"): decide COME il robot la cerca.

- 🟢 **ACCESO:** Il robot non va mai avanti alla cieca. Prima gira sul posto a ventaglio (30, 60, 90, 120 gradi a destra e a sinistra di dove l'ha persa); se non la vede torna indietro a piccoli passi sulla strada appena fatta, guardando dopo ogni passo; poi rifà il ventaglio.
  - *Esempio:* Dopo una curva a gomito la linea riparte quasi all'indietro: il robot la ritrova girando di 90-120 gradi senza muoversi dal posto.
- 🔴 **SPENTO:** Ricerca vecchia: gira di 25 gradi da una parte e di 50 dall'altra e, appena vede un po' di nero, va avanti; se non vede niente arretra 0,7 s e riparte.
  - *Esempio:* Vicino al bordo della pista vede un'ombra scura, ci va contro credendo che sia la linea e cade dal bordo (LoP).
- **Cambialo se:** La ricerca è troppo lenta e la pista non ha bordi pericolosi.
- **Consiglio:** lascia ACCESO

### `INCROCI_DRITTI`  ·  nel codice ACCESO

Incrocio SENZA quadrati verdi: per regolamento si va dritto. Decide COME il robot lo attraversa.

- 🟢 **ACCESO:** Il robot riconosce l'incrocio, si gira verso il ramo opposto a quello da cui arriva e lo attraversa dritto per 0,7 s tenendo la rotta col giroscopio. Per 2 s non cerca un altro incrocio, e subito dopo una svolta al verde non interviene.
  - *Esempio:* Il robot arriva all'incrocio un po' storto, verso destra: invece di farsi tirare dal ramo di destra, si raddrizza e prosegue sul ramo davanti.
- 🔴 **SPENTO:** Nessun aiuto: il seguilinea segue il "centro" di tutto il nero che vede, come all'inizio.
  - *Esempio:* Arrivando storto, il centro del nero è spostato verso il ramo laterale: il robot gira lì e finisce su una linea fuori sequenza (nel simulatore fino a 3 LoP a gara).
- **Cambialo se:** Il robot prende una curva normale per un incrocio e la "taglia" (succede nel simulatore prima del tunnel).
- **Consiglio:** lascia ACCESO

## Salite, altalena, muso

### `IMPENNATA_RADDRIZZA`  ·  nel codice ACCESO  ·  FIX 125

Robot sulle ruote davanti (dopo l'altalena): si raddrizza.

- 🟢 **ACCESO:** Fa dei colpetti per rimettersi su quattro ruote.
  - *Esempio:* Dopo l'altalena il robot è sul muso a -60 gradi: colpetti di retromarcia e torna su quattro ruote.
- 🔴 **SPENTO:** Resta sul muso finché non lo si aiuta.
  - *Esempio:* Il robot resta sul muso finché l'arbitro non chiama LoP.
- **Cambialo se:** Fa colpetti quando non serve.
- **Consiglio:** lascia ACCESO

### `IMPENNATA_TOLLERANTE`  ·  nel codice ACCESO  ·  FIX 129

Serve a capire che il robot è finito SUL MUSO (sulle ruote davanti, inclinato in avanti di più di 35 gradi), di solito dopo l'altalena. Il controllo vuole due cose: muso molto giù (giroscopio) e laser davanti vicino al pavimento.

- 🟢 **ACCESO:** Il controllo è più largo: va bene anche il laser a 0 (troppo vicino al pavimento per misurare) se il muso è giù di 45 gradi; e se il muso è giù di 50 gradi o più basta il giroscopio, qualunque cosa dica il laser.
  - *Esempio:* Dopo l'altalena il robot è a -60 gradi e il laser guarda oltre la tavola e legge 80 cm: capisce lo stesso di essere sul muso e fa i colpetti per raddrizzarsi.
- 🔴 **SPENTO:** Il robot si crede sul muso solo se il laser davanti legge tra 1 e 10 cm.
  - *Esempio:* 16/11, V53: robot sul muso, laser a 0 o lontano, il colpetto per raddrizzarsi non è mai partito.
- **Cambialo se:** In una discesa normale e ripida il robot scrive "Muso giù" e fa i colpetti senza motivo.
- **Consiglio:** lascia ACCESO

### `IMPENNATA_PROVA_AVANTI`  ·  nel codice ACCESO  ·  FIX 136

Sul muso: dopo i colpetti indietro, prova colpetti in avanti.

- 🟢 **ACCESO:** Se indietro non basta, prova avanti.
  - *Esempio:* Due colpetti indietro non bastano: il robot prova in avanti e scende dal muso.
- 🔴 **SPENTO:** Solo colpetti indietro.
  - *Esempio:* 23/11, V56: colpetti indietro inutili, il robot è rimasto a -75 gradi con 2 LoP.
- **Cambialo se:** I colpetti avanti lo fanno cadere peggio.
- **Consiglio:** lascia ACCESO

### `IMPENNATA_ANTERIORI`  ·  nel codice ACCESO  ·  FIX 146

Sul muso: prima prova a scendere muovendo solo le ruote davanti.

- 🟢 **ACCESO:** Ruote davanti indietro al massimo per 2,5 s, poi i colpetti.
  - *Esempio:* Sul muso: le ruote davanti girano indietro al massimo e in 1,3 s il robot torna giù (prova nel simulatore).
- 🔴 **SPENTO:** Subito i colpetti.
  - *Esempio:* Subito i colpetti con tutte e quattro le ruote.
- **Cambialo se:** Peggiora (il 26/11 da -54 è andato a -82 gradi).
- **Consiglio:** da guardare

### `FINE_SALITA_GUARDA`  ·  nel codice ACCESO  ·  FIX 138

Se ha visto il verde in salita, in cima si ferma 1,5 s e guarda l'incrocio.

- 🟢 **ACCESO:** Non sbaglia la rotonda in cima alla rampa.
  - *Esempio:* Verde visto in salita: in cima il robot si ferma 1,5 s, rivede l'incrocio da fermo e gira dalla parte giusta.
- 🔴 **SPENTO:** Non si ferma in cima.
  - *Esempio:* In cima alla rampa il robot non si ferma e sbaglia la rotonda.
- **Cambialo se:** Si ferma in cima anche senza verde.
- **Consiglio:** lascia ACCESO

### `FINE_SALITA_NO_ALTALENA`  ·  nel codice ACCESO  ·  FIX 143

Lavora insieme a FINE_SALITA_GUARDA. Se il robot ha visto un verde in salita, in cima si ferma 1,5 s a guardare l'incrocio. Ma in cima all'ALTALENA non deve fermarsi: questo interruttore lo capisce.

- 🟢 **ACCESO:** Durante la sosta di 1,5 s il robot controlla il beccheggio: se scende sotto -10 gradi vuol dire che la tavola si sta abbassando, cioè è l'altalena. La sosta finisce subito e ci pensa la procedura dell'altalena.
  - *Esempio:* Il robot sale sull'altalena, la tavola si abbassa: scrive "Era l'altalena: niente sosta" e scende normalmente.
- 🔴 **SPENTO:** La sosta dura sempre 1,5 s, anche se il robot è sul perno dell'altalena.
  - *Esempio:* 24/11, V58: tre volte il robot è rimasto fermo 1,5 s proprio sul perno dell'altalena, mentre la tavola si muoveva.
- **Cambialo se:** Il robot non fa più la sosta in cima alle rampe vere con la rotonda.
- **Consiglio:** lascia ACCESO

### `ALTALENA_ATTIVA`  ·  nel codice ACCESO  ·  FIX 102

Riconosce l'altalena dal salto del muso quando la tavola cade.

- 🟢 **ACCESO:** Dopo la caduta si ferma, si raddrizza e ritrova la linea.
  - *Esempio:* La tavola cade da +21 a -22 gradi: il robot si ferma, aspetta il giroscopio e ricontrolla la linea.
- 🔴 **SPENTO:** L'altalena è una salita come le altre.
  - *Esempio:* Dopo la caduta della tavola il robot riparte subito, storto, e perde la linea.
- **Cambialo se:** Crede di essere sull'altalena dopo un dosso.
- **Consiglio:** lascia ACCESO

### `ROLLIO_POSITIVO_A_DESTRA`  ·  nel codice SPENTO

NON cambia come guida il robot. Cambia solo una PAROLA: quando il robot è inclinato di lato, nella cabina e nella scatola nera si legge "INCLINATO verso destra" oppure "verso sinistra". Il giroscopio dà un numero (rollio) positivo o negativo: questo interruttore dice quale segno vuol dire destra.

- 🟢 **ACCESO:** Rollio positivo = il robot è inclinato verso DESTRA.
  - *Esempio:* Il robot passa con le ruote di destra più in basso; il giroscopio dà +12: la cabina scrive "INCLINATO verso destra 12 gradi".
- 🔴 **SPENTO:** Rollio positivo = il robot è inclinato verso SINISTRA (è il valore di adesso).
  - *Esempio:* Stessa situazione: la cabina scrive "INCLINATO verso sinistra 12 gradi".
- **Cambialo se:** Prova da fare una volta sola: tenete il robot fermo con il lato DESTRO più basso. Se la cabina scrive "sinistra", cambiate questo interruttore.
- **Consiglio:** non toccare (solo per la prova sopra)

## Ingresso dell'arena

### `ARGENTO_OGGETTO`  ·  nel codice ACCESO  ·  FIX 147

La striscia ARGENTO sul pavimento segna l'ingresso dell'arena. Ma anche la scatola dell'ostacolo può essere scambiata per argento da YOLO. Questo interruttore distingue le due cose.

- 🟢 **ACCESO:** Quando YOLO dice "argento", il robot controlla: se il laser davanti vede qualcosa a meno di 25 cm E più del 20% della parte alta dell'immagine è colorata, è l'OSTACOLO, non l'ingresso. Allora lo aggira invece di entrare.
  - *Esempio:* La scatola di cartone dell'ostacolo, vista da vicino, sembra argento: il robot scrive "Ingresso ANNULLATO: è l'OSTACOLO" e la aggira.
- 🔴 **SPENTO:** Ogni volta che YOLO dice "argento" il robot pensa all'ingresso dell'arena.
  - *Esempio:* 26/11, V60: davanti alla scatola dell'ostacolo il robot ha scritto "Sono entrato nell'arena" in mezzo alla pista e ha cominciato a cercare le palline.
- **Cambialo se:** Il robot non entra all'ingresso VERO dell'arena perché crede di avere davanti l'ostacolo (per esempio se c'è un oggetto colorato vicino all'ingresso).
- **Consiglio:** lascia ACCESO

### `INGRESSO_LOP_ANNULLA`  ·  nel codice ACCESO  ·  FIX 188

Entrare nell'arena dura qualche secondo: il robot si ferma sulla striscia argento, si centra, attraversa la porta. Se proprio in quei secondi si spegne lo switch (LoP), questo interruttore decide se l'ingresso vale o no.

- 🟢 **ACCESO:** Switch spento durante l'ingresso = l'ingresso NON conta. Quando si riaccende, il robot riparte dal seguilinea e deve ritrovare la striscia argento per entrare.
  - *Esempio:* Il robot si sta centrando sull'argento, l'arbitro chiama LoP e lo rimette prima dell'ingresso: il robot scrive "Ingresso interrotto: non conto l'arena", segue la linea, ritrova l'argento ed entra davvero.
- 🔴 **SPENTO:** L'ingresso conta anche se è stato interrotto: alla ripartenza il robot crede di essere già dentro l'arena.
  - *Esempio:* 11/12: robot fermo fuori dall'arena, ma in cabina "Sono entrato nell'arena": cerca le palline in mezzo alla pista.
- **Cambialo se:** Dopo una LoP all'ingresso il robot non riesce più a entrare.
- **Consiglio:** lascia ACCESO

### `GAP_ARGENTO_CONTROLLO`  ·  nel codice ACCESO  ·  FIX 156

A fine nastro riguarda da fermo: se vede l'argento, è l'ingresso dell'arena.

- 🟢 **ACCESO:** Riconosce l'ingresso preso di sbieco.
  - *Esempio:* Il robot arriva di sbieco all'ingresso: a fine nastro si ferma, vede l'argento ed entra nell'arena.
- 🔴 **SPENTO:** A fine nastro attraversa e basta.
  - *Esempio:* 01/12, V63: 4 LoP all'ingresso preso di sbieco, scambiato per un'interruzione.
- **Cambialo se:** Si ferma a guardare a ogni interruzione.
- **Consiglio:** lascia ACCESO

## Arena e palline

### `RICERCA_A_SCATTI`  ·  nel codice ACCESO  ·  FIX 76

In arena cerca le palline girando a scatti, da fermo.

- 🟢 **ACCESO:** Foto ferme e nitide, giro completo.
  - *Esempio:* In arena il robot gira, si ferma, scatta la foto, gira ancora: le palline si vedono nitide.
- 🔴 **SPENTO:** Cerca girando di continuo.
  - *Esempio:* Il robot gira continuamente e le foto vengono mosse: alcune palline non si vedono.
- **Cambialo se:** È troppo lento a trovare le palline.
- **Consiglio:** lascia ACCESO

### `ARENA_UNA_VOLTA`  ·  nel codice ACCESO

Dopo essere uscito dall'arena, un'altra striscia argento non lo fa rientrare.

- 🟢 **ACCESO:** Fa dietrofront e cerca la linea giusta.
  - *Esempio:* Dopo l'uscita il robot rivede l'argento dell'ingresso: fa dietrofront e cerca la linea giusta.
- 🔴 **SPENTO:** Può rientrare nell'arena.
  - *Esempio:* Il robot rientra nell'arena e rifà tutto, perdendo minuti.
- **Cambialo se:** Mai: rientrare fa perdere tempo.
- **Consiglio:** lascia ACCESO

### `LOP_TIENE_LA_GARA`  ·  nel codice ACCESO  ·  FIX 128

Regola generale delle LoP, sopra le altre tre (ARENA_LIBERA_DOPO_LOP, ARENA_RIENTRO_USCITA, LOP_RIFAI_ARENA). Quando lo switch si riaccende, il programma deve capire: è una LoP nella stessa gara, o una gara nuova?

- 🟢 **ACCESO:** Se lo switch è stato spento MENO di 2 minuti è una LoP: palline portate, arena fatta e uscita fatta restano come erano, e si applicano le regole delle LoP. Oltre i 2 minuti (o alla prima accensione) è una gara nuova e si azzera tutto.
  - *Esempio:* LoP dopo l'altalena, con l'arena già fatta: switch spento 10 s. Alla ripartenza il robot sa che l'arena è fatta e alla linea rossa si ferma per l'arrivo.
- 🔴 **SPENTO:** OGNI accensione dello switch è una gara nuova: palline, arena e uscita si azzerano.
  - *Esempio:* 16/11: a ogni LoP "NUOVA RUN: contatori azzerati"; dopo una LoP oltre l'arena, alla linea rossa il robot non si fermava perché per lui la gara non era finita.
- **Cambialo se:** Mai in gara.
- **Consiglio:** lascia ACCESO

### `ARENA_CONFERMA_PRESA`  ·  nel codice ACCESO  ·  FIX 130

Prima di prendere una pallina la riguarda da vicino: grandezza e colore giusti.

- 🟢 **ACCESO:** Non prende la nera al posto dell'argento.
  - *Esempio:* La pallina sembra argento ma da vicino il colore è scuro: il robot non la prende come argento.
- 🔴 **SPENTO:** Prende appena YOLO la vede grande.
  - *Esempio:* 19/11, V54: il robot ha caricato la nera credendola argento e l'ha portata nel verde.
- **Cambialo se:** Rinuncia a palline vere.
- **Consiglio:** lascia ACCESO

### `ARENA_LIBERA_DOPO_LOP`  ·  nel codice ACCESO  ·  FIX 131

Una delle tre regole delle LoP che riguardano l'arena (le altre: ARENA_RIENTRO_USCITA e LOP_RIFAI_ARENA). Conta DOVE era il robot quando è stato spento lo switch. Questa vale se era DENTRO l'arena e NON aveva ancora finito le palline.

- 🟢 **ACCESO:** Alla ripartenza il robot fa la RICERCA LIBERA: non si fida del conto di prima ("ho già portato 1 argento"). Riguarda tutta l'arena e porta OGNI pallina che vede nel suo triangolo: argento nel verde, nera nel rosso. Se per 60 s non trova niente, cerca l'uscita. Idea di Battista.
  - *Esempio:* Il robot ha portato una pallina NERA nel verde credendola argento, poi LoP: alla ripartenza cerca tutto, rivede le palline rimaste e le porta ognuna al posto giusto.
- 🔴 **SPENTO:** Alla ripartenza il robot continua il conto di prima e cerca solo le palline che secondo lui mancano.
  - *Esempio:* 19/11, V54: il robot credeva di aver portato le due argento (una era la nera) e ha cercato solo la nera per sempre, anche dopo le LoP.
- **Cambialo se:** Dopo una LoP in arena il robot riporta palline già messe nel triangolo giusto e perde tempo.
- **Consiglio:** lascia ACCESO

### `ARENA_TEMPO_MAX`  ·  nel codice ACCESO  ·  FIX 132

Tempi massimi in arena: senza palline per 60 s fa la ricerca libera, poi esce.

- 🟢 **ACCESO:** Non resta nell'arena per sempre.
  - *Esempio:* 60 s senza trovare palline: il robot passa alla ricerca libera, dopo altri 60 s cerca l'uscita.
- 🔴 **SPENTO:** Cerca finché non le trova tutte.
  - *Esempio:* Una pallina nascosta dietro il triangolo: il robot la cerca fino alla fine del tempo di gara.
- **Cambialo se:** Esce con palline ancora da prendere.
- **Consiglio:** lascia ACCESO

### `LOP_RIFAI_ARENA`  ·  nel codice ACCESO  ·  FIX 133

Una delle tre regole delle LoP che riguardano l'arena (le altre: ARENA_LIBERA_DOPO_LOP e ARENA_RIENTRO_USCITA). Vale se il robot era GIÀ USCITO dall'arena e viene rimesso dall'arbitro al checkpoint PRIMA dell'arena.

- 🟢 **ACCESO:** Per 60 s dopo la ripartenza la striscia argento dell'ingresso vale di nuovo: se il robot la ritrova, rientra e fa la ricerca libera (rimette a posto le palline). Se in 60 s non la ritrova, l'arena resta fatta.
  - *Esempio:* LoP subito dopo l'uscita, l'arbitro rimette il robot prima dell'arena: il robot rivede l'argento, rientra, controlla le palline ed esce di nuovo.
- 🔴 **SPENTO:** L'arena resta fatta: se il robot rivede l'argento dell'ingresso fa dietrofront (ARENA_UNA_VOLTA) e cerca un'altra strada.
  - *Esempio:* Prova del 19/11 nel simulatore: rimesso prima dell'arena, il robot ha fatto dietrofront davanti all'ingresso, ha preso una linea sbagliata e ha fatto altre 2 LoP.
- **Cambialo se:** Il robot rientra nell'arena quando non serve (per esempio se l'arbitro lo rimette DOPO l'arena e lui rivede un argento).
- **Consiglio:** lascia ACCESO, ma il 15/12 alle 09:06 era SPENTO dal BIOS: rimettetelo come il codice (tasto C)

### `ARENA_RIENTRO_USCITA`  ·  nel codice ACCESO  ·  FIX 139

Una delle tre regole delle LoP che riguardano l'arena (le altre: ARENA_LIBERA_DOPO_LOP e LOP_RIFAI_ARENA). Vale se, quando è stato spento lo switch, il robot era DENTRO l'arena, aveva GIÀ portato tutte le palline e stava cercando l'USCITA.

- 🟢 **ACCESO:** Alla ripartenza l'arena resta "completa": il robot cerca subito l'uscita, senza ricominciare con le palline.
  - *Esempio:* Palline tutte nei triangoli, il robot si incastra in un angolo cercando l'uscita, LoP: rimesso nell'arena, va subito a cercare la porta d'uscita.
- 🔴 **SPENTO:** Alla ripartenza vale la regola ARENA_LIBERA_DOPO_LOP: il robot rifà la ricerca libera delle palline, anche se le aveva già portate tutte.
  - *Esempio:* 23/11, V57: dopo la LoP il robot ha cercato palline che non c'erano per 69 s, prima di tornare all'uscita.
- **Cambialo se:** Il robot esce dall'arena dopo una LoP lasciando palline fuori dal triangolo.
- **Consiglio:** lascia ACCESO

### `SCARICO_GRADUALE`  ·  nel codice ACCESO  ·  FIX 181

(Gioele, V72) Si avvicina al triangolo guidato dal laser, con 1 cm di margine.

- 🟢 **ACCESO:** Non urta il bordo del triangolo.
  - *Esempio:* Davanti al triangolo il robot rallenta guardando il laser e si ferma a 9-11 cm dal bordo (15/12: nessun urto).
- 🔴 **SPENTO:** Come la V71 (avanza a tempo).
  - *Esempio:* Il robot avanza a tempo e a volte urta il bordo del triangolo.
- **Cambialo se:** La pallina cade fuori dal triangolo.
- **Consiglio:** lascia ACCESO (15/12: funziona)

### `ARENA_TEMPO_DA_SCARICO`  ·  nel codice ACCESO  ·  FIX 183

(Gioele, V72) In arena c'è un tempo massimo: se il robot passa 60 s senza portare palline, cambia strategia (ricerca libera, poi uscita). Questo interruttore decide DA QUANDO si contano i 60 s dopo la prima argento.

- 🟢 **ACCESO:** Il conto dei 60 s riparte quando il robot LASCIA la prima argento nel triangolo. Il tempo del viaggio fino al triangolo non viene tolto alla ricerca della seconda.
  - *Esempio:* Il robot prende la prima argento e impiega 25 s per portarla nel triangolo verde: per cercare la seconda argento ha ancora 60 s interi.
- 🔴 **SPENTO:** Come la V71: il conto parte da quando il robot ha PRESO la pallina, quindi il viaggio fino al triangolo consuma il tempo della ricerca.
  - *Esempio:* Stesso viaggio di 25 s: per la seconda argento restano solo 35 s, poi il robot passa alla ricerca libera e (simulatore, seme 2007) porta la nera prima della seconda argento.
- **Cambialo se:** Il robot resta troppo a lungo in arena senza trovare la seconda argento.
- **Consiglio:** lascia ACCESO

### `PALLINA_BORDO_RIPROVA`  ·  nel codice ACCESO  ·  FIX 119

Pallina tagliata dal bordo della foto: si gira e la riguarda prima di prenderla.

- 🟢 **ACCESO:** La prende al centro, al primo colpo.
  - *Esempio:* La pallina è a metà sul bordo della foto: il robot si gira verso di lei, la riguarda al centro e la prende.
- 🔴 **SPENTO:** Va verso la pallina anche se tagliata.
  - *Esempio:* 16/11, V50: presa mancata perché la pallina era tagliata dal bordo.
- **Cambialo se:** Gira troppo per niente.
- **Consiglio:** lascia ACCESO

### `AZZERA_CONTATORI_A_OGNI_AVVIO`  ·  nel codice ACCESO

Interruttore "generale" dell'accensione dello switch. Quando lo switch si riaccende, il programma fa i suoi conti: gara nuova o LoP? (vedi LOP_TIENE_LA_GARA). Questo interruttore decide se quei conti si fanno o no.

- 🟢 **ACCESO:** A ogni accensione dello switch il programma decide: gara nuova (azzera palline, arena, uscita) oppure LoP (rimisura la direzione delle piastrelle e applica le regole delle LoP: ARENA_LIBERA_DOPO_LOP, ARENA_RIENTRO_USCITA, LOP_RIFAI_ARENA).
  - *Esempio:* LoP dentro l'arena: il robot scrive "LoP dentro l'arena: quando rientro faccio la RICERCA LIBERA" e alla ripartenza la fa.
- 🔴 **SPENTO:** Quando lo switch si riaccende NON succede niente di speciale: niente gara nuova, ma anche NIENTE regole delle LoP (le altre tre regole non partono mai) e la direzione delle piastrelle non si rimisura. Il robot riparte come se lo switch non fosse mai stato spento.
  - *Esempio:* 15/12 09:06 era SPENTO: dopo una LoP in arena il robot avrebbe continuato il conto vecchio delle palline, senza ricerca libera. E per fare una gara nuova bisogna chiudere e riaprire il programma.
- **Cambialo se:** Mai in gara.
- **Consiglio:** lascia ACCESO (il 15/12 era SPENTO dal BIOS: rimettetelo come il codice, tasto C)

## Uscita dall'arena

### `PARETE_STIMA`  ·  nel codice ACCESO

Lungo i muri dell'arena capisce la direzione vera del muro dal laser laterale.

- 🟢 **ACCESO:** Segue i muri dritto anche se la bussola sbaglia un po'.
  - *Esempio:* La bussola sbaglia di 5 gradi: il laser laterale vede il muro che si avvicina e il robot corregge la direzione.
- 🔴 **SPENTO:** Si fida solo della bussola.
  - *Esempio:* Il robot segue la bussola sbagliata e va a sbattere piano contro il muro.
- **Cambialo se:** Si storce lungo i muri.
- **Consiglio:** lascia ACCESO

### `PARETE_ANGOLO_STALLO`  ·  nel codice ACCESO  ·  FIX 140

Muro davanti vicino che non si avvicina più: è un angolo, gira.

- 🟢 **ACCESO:** Non resta bloccato negli angoli.
  - *Esempio:* Muro davanti a 14 cm che non si avvicina da 4 s: il robot capisce che è un angolo e gira.
- 🔴 **SPENTO:** Può spingere nell'angolo.
  - *Esempio:* 23/11 12:45, V57: bloccato in un angolo cercando l'uscita, poi LoP.
- **Cambialo se:** Gira prima di arrivare al muro.
- **Consiglio:** lascia ACCESO

### `USCITA_DIRETTA`  ·  nel codice ACCESO  ·  FIX 182

(Gioele, V72) Dopo l'ultima pallina si stacca dal triangolo e cerca subito la porta.

- 🟢 **ACCESO:** Risparmia il giro di ricerca finale.
  - *Esempio:* 15/12: dopo la nera il robot scrive "Ultimo deposito: mi stacco e cerco la porta" e va subito all'uscita.
- 🔴 **SPENTO:** Come la V71.
  - *Esempio:* Dopo l'ultima pallina il robot fa ancora un giro di ricerca delle palline prima di uscire.
- **Cambialo se:** Esce con una pallina ancora in arena.
- **Consiglio:** lascia ACCESO (15/12: funziona)

### `USCITA_CONFERMA_RAPIDA`  ·  nel codice ACCESO  ·  FIX 182

(Gioele, V72) Per trovare l'uscita, il robot gira sul posto a passi di 45 gradi e guarda con la camera dell'arena (giro completo, circa 14 s). Questo interruttore gli permette di fermare il giro prima, se è SICURO di aver visto l'uscita.

- 🟢 **ACCESO:** Quando la camera vede l'uscita al centro dell'immagine con sicurezza alta (almeno 75%), il robot scatta una SECONDA foto da fermo. Se anche la seconda la vede nello stesso punto (e lì non c'è l'ingresso né una porta già scartata), ci va subito; il pavimento (striscia nera) resta il controllo finale.
  - *Esempio:* Al secondo passo di 45 gradi la camera vede l'uscita dritta davanti, la seconda foto lo conferma: il robot interrompe il giro e va verso la porta.
- 🔴 **SPENTO:** Come la V71: il robot finisce sempre il giro completo e poi sceglie la porta migliore fra tutte quelle viste.
  - *Esempio:* Stessa situazione: il robot gira ancora 6 volte (circa 10 s in più) prima di andare verso la stessa uscita.
- **Cambialo se:** Il robot va verso l'INGRESSO credendolo l'uscita (camera che confonde le due porte).
- **Consiglio:** lascia ACCESO

### `USCITA_DISCESA_FUORI`  ·  nel codice ACCESO  ·  FIX 150

Uscendo dall'arena, se il muso scende è già fuori.

- 🟢 **ACCESO:** Non torna dentro per un falso 'non avanzo'.
  - *Esempio:* Fuori dalla porta c'è una discesa: il muso scende e il robot capisce di essere già fuori.
- 🔴 **SPENTO:** Può tornare dentro uscendo in discesa.
  - *Esempio:* 26/11, V61: uscito in discesa, un falso "non avanzo" lo ha riportato dentro.
- **Cambialo se:** Crede di essere fuori quando non lo è.
- **Consiglio:** lascia ACCESO

### `USCITA_CORTA`  ·  nel codice ACCESO  ·  FIX 153

Uscendo, si ferma appena la striscia nera è passata e vede la linea.

- 🟢 **ACCESO:** Riparte dalla linea giusta.
  - *Esempio:* La striscia nera passa sotto la camera e si vede la linea: il robot si ferma e riparte col seguilinea.
- 🔴 **SPENTO:** Esce di 45 cm e può prendere un'altra linea.
  - *Esempio:* 01/12, V63: il robot è andato 45 cm oltre e ha preso la linea di un'altra piastrella.
- **Cambialo se:** Si ferma troppo presto, ancora nella porta.
- **Consiglio:** lascia ACCESO

### `USCITA_CAMERA_ESCI_BENE`  ·  nel codice ACCESO  ·  FIX 154

Se trova l'uscita con la camera, esce guardando il pavimento.

- 🟢 **ACCESO:** Nero = uscita, argento = era l'ingresso.
  - *Esempio:* La camera vede una porta: sotto il muso c'è nero, è l'uscita, il robot esce.
- 🔴 **SPENTO:** Esce senza controllare.
  - *Esempio:* La porta era l'ingresso (argento) ma il robot esce lo stesso.
- **Cambialo se:** Mai.
- **Consiglio:** lascia ACCESO

### `USCITA_GUARDA_PRIMA`  ·  nel codice ACCESO  ·  FIX 155

Per cercare l'uscita prima gira sul posto e guarda con la camera, poi (se serve) fa il giro dei muri.

- 🟢 **ACCESO:** Di solito trova l'uscita in pochi secondi.
  - *Esempio:* Il robot gira sul posto, la camera vede l'uscita al terzo passo: ci va dritto.
- 🔴 **SPENTO:** Solo il giro dei muri (anche 2 minuti).
  - *Esempio:* Solo il giro dei muri: 01/12 fino a 165 s per trovare l'uscita.
- **Cambialo se:** Confonde l'ingresso con l'uscita.
- **Consiglio:** lascia ACCESO

### `USCITA_IMMAGINE_FERMA`  ·  nel codice ACCESO  ·  FIX 159

Mentre il robot passa la porta per USCIRE dall'arena, controlla di andare davvero avanti guardando la camera della linea (quella verso il pavimento).

- 🟢 **ACCESO:** Se l'immagine della camera della linea non cambia per 1,2 s mentre le ruote spingono, il robot è incastrato contro lo stipite della porta: lo dice ("non avanzo"), arretra, si sposta di lato e riprova.
  - *Esempio:* Il robot entra nella porta un po' storto e il fianco tocca lo stipite: le ruote girano ma il pavimento sotto la camera è sempre uguale. Dopo 1,2 s arretra, si raddrizza e passa.
- 🔴 **SPENTO:** Il controllo non c'è: si accorge di essere bloccato solo con i laser o con il tempo massimo.
  - *Esempio:* Il robot spinge contro lo stipite per molti secondi senza muoversi, finché non scade il tempo del tentativo.
- **Cambialo se:** Il robot arretra mentre sta uscendo davvero (pavimento tutto uguale, senza disegni, che sembra fermo anche quando si muove).
- **Consiglio:** lascia ACCESO

## Arrivo

### `FERMO_DOPO_ARRIVO`  ·  nel codice ACCESO  ·  FIX 95

Arena fatta e linea rossa: resta fermo fino allo switch spento.

- 🟢 **ACCESO:** Gara finita, non riparte.
  - *Esempio:* Linea rossa dopo l'arena: il robot si ferma e non si muove più.
- 🔴 **SPENTO:** Dopo la linea rossa continua.
  - *Esempio:* Il robot supera la linea rossa e continua.
- **Cambialo se:** Mai in gara.
- **Consiglio:** lascia ACCESO

### `ARRIVO_SULLA_ROSSA`  ·  nel codice ACCESO  ·  FIX 127

Alla linea rossa ci va sopra e si ferma lì.

- 🟢 **ACCESO:** Si ferma con le ruote sopra la rossa.
  - *Esempio:* Il robot avanza finché la rossa è sotto le ruote e resta fermo 10 s.
- 🔴 **SPENTO:** Si ferma appena la vede (6 cm prima).
  - *Esempio:* 16/11: il robot si fermava con la rossa ancora 6 cm davanti al muso.
- **Cambialo se:** Supera la rossa.
- **Consiglio:** lascia ACCESO

### `FESTA`  ·  nel codice ACCESO  ·  FIX 32

Festeggiamento all'arrivo (luci, braccio).

- 🟢 **ACCESO:** Fa la festa.
  - *Esempio:* Fermo sulla rossa per 10 s, poi luci e braccio che si muove.
- 🔴 **SPENTO:** Si ferma e basta.
  - *Esempio:* Fermo sulla rossa e basta.
- **Cambialo se:** Quando volete.
- **Consiglio:** a piacere

## Arduino e sensori

### `SWITCH_CONFERMA`  ·  nel codice ACCESO  ·  FIX 117

Uno switch 'spento' per un attimo (disturbo) non cambia fase.

- 🟢 **ACCESO:** Ferma i motori ma aspetta 0,5 s prima di credere allo switch.
  - *Esempio:* Un disturbo fa leggere lo switch spento per 0,1 s: i motori si fermano un attimo ma la fase non cambia.
- 🔴 **SPENTO:** Un disturbo lo faceva saltare all'arena in mezzo alla pista.
  - *Esempio:* 16/11, V50: il programma è saltato all'arena in mezzo alla pista.
- **Cambialo se:** Mai.
- **Consiglio:** lascia ACCESO

### `BUSSOLA_STIMATA`  ·  nel codice ACCESO

Se il giroscopio si blocca o l'Arduino tace, stima la rotta dai motori.

- 🟢 **ACCESO:** Le rotazioni finiscono quasi giuste anche senza bussola.
  - *Esempio:* Il giroscopio si blocca: il robot stima la rotta dai motori e le rotazioni finiscono quasi giuste.
- 🔴 **SPENTO:** Senza bussola la rotta è 0 e le rotazioni non finiscono.
  - *Esempio:* Con il giroscopio bloccato le rotazioni non finiscono mai.
- **Cambialo se:** Mai.
- **Consiglio:** lascia ACCESO

### `ARDUINO_RICONNETTI`  ·  nel codice ACCESO  ·  FIX 151

Arduino staccato (errore USB): ferma i motori e riapre la porta.

- 🟢 **ACCESO:** Non guida alla cieca con dati vecchi.
  - *Esempio:* Il cavo USB dell'Arduino si stacca: motori fermi, la porta viene riaperta, poi "riconnesso".
- 🔴 **SPENTO:** Rischio di 45 s alla cieca (26/11).
  - *Esempio:* 26/11, V62: robot alla cieca per 45 s con i dati vecchi dei laser.
- **Cambialo se:** Mai.
- **Consiglio:** lascia ACCESO

### `ARDUINO_AVVIO_SENZA_ATTESA`  ·  nel codice ACCESO  ·  FIX 172

Il programma e la cabina partono anche se l'Arduino non c'è ancora.

- 🟢 **ACCESO:** Cabina subito, l'Arduino arriva con lo switch.
  - *Esempio:* Robot acceso con lo switch spento: la cabina c'è già, l'Arduino arriva quando si accende lo switch.
- 🔴 **SPENTO:** Il programma aspetta l'Arduino prima di partire.
  - *Esempio:* 10/12: la cabina partiva solo dopo aver acceso lo switch.
- **Cambialo se:** Mai.
- **Consiglio:** lascia ACCESO

### `LASER_ASPETTA_ARDUINO`  ·  nel codice ACCESO  ·  FIX 173

Arduino zitto o appena ripartito: prima di decidere aspetta dati veri (max 3 s).

- 🟢 **ACCESO:** Niente 'muro a 0 cm' finti.
  - *Esempio:* L'Arduino è appena ripartito: il robot aspetta 0,5 s di dati veri prima di guardare i laser.
- 🔴 **SPENTO:** Usa i laser anche quando valgono 0.
  - *Esempio:* 10/12: "muro a 0 cm" sulla striscia d'uscita, 2 minuti persi.
- **Cambialo se:** Mai.
- **Consiglio:** lascia ACCESO

### `LASER_ASPETTA_ARDUINO_ASSENTE`  ·  nel codice ACCESO  ·  FIX 189

Arduino scollegato (porta USB sparita): aspetta che torni (max 60 s).

- 🟢 **ACCESO:** Niente decisioni coi laser a zero.
  - *Esempio:* La porta USB sparisce per 7 s: il robot aspetta che torni prima di decidere.
- 🔴 **SPENTO:** Dopo 3 s usa gli zeri.
  - *Esempio:* 11/12: "muro a 0 cm" con l'Arduino scollegato.
- **Cambialo se:** Mai.
- **Consiglio:** lascia ACCESO

### `ARDUINO_RIALLINEA_ROTTA`  ·  nel codice ACCESO  ·  FIX 174

Dopo un riavvio dell'Arduino la rotta riparte da quella di prima.

- 🟢 **ACCESO:** Le direzioni salvate (porta, linea) restano valide.
  - *Esempio:* Dopo un riavvio dell'Arduino la bussola riparte da 0, ma il robot la riallinea alla rotta di prima.
- 🔴 **SPENTO:** La bussola ricomincia da un'altra rotta.
  - *Esempio:* Dopo il riavvio la direzione della porta salvata non è più giusta.
- **Cambialo se:** Mai.
- **Consiglio:** lascia ACCESO

### `BUSSOLA_TOGLI_SALTI`  ·  nel codice ACCESO  ·  FIX 149

Toglie i salti impossibili della bussola (es. +52 gradi in un istante).

- 🟢 **ACCESO:** Le svolte non si rovinano per un salto.
  - *Esempio:* La bussola salta di +52 gradi in un attimo: il salto viene tolto e la svolta si completa.
- 🔴 **SPENTO:** Si fida di ogni lettura.
  - *Esempio:* 26/11, V61: il verde a sinistra dopo l'altalena visto ma svolta rovinata dal salto.
- **Cambialo se:** Le svolte vanno storte senza motivo.
- **Consiglio:** lascia ACCESO

## Camere e luce

### `CAM_ARENA_RITARA_IN_ARENA`  ·  nel codice ACCESO  ·  FIX 134

Entrando nell'arena ritara la luce della camera arena.

- 🟢 **ACCESO:** Vede bene le palline con la luce dell'arena.
  - *Esempio:* Entrando nell'arena la camera si ritara: 10 ms invece dei 50 ms dell'avvio, le palline si vedono bene.
- 🔴 **SPENTO:** Tiene la taratura dell'avvio.
  - *Esempio:* 23/11, V56: camera bloccata a 48 ms, la nera sembrava argento.
- **Cambialo se:** Le foto dell'arena vengono scure o bruciate.
- **Consiglio:** lascia ACCESO

### `LUCE_AVVISI`  ·  nel codice ACCESO  ·  FIX 123

Avvisa in cabina se la luce è troppa o troppo poca.

- 🟢 **ACCESO:** Scrive 'LUCE: ...'.
  - *Esempio:* Pavimento troppo scuro: in cabina "LUCE: camera linea troppo SCURA".
- 🔴 **SPENTO:** Nessun avviso.
  - *Esempio:* Nessuna scritta: ci si accorge della luce solo guardando le camere.
- **Cambialo se:** Gli avvisi sono sbagliati.
- **Consiglio:** lascia ACCESO

### `CAM_ARENA_AUTOESPOSIZIONE`  ·  nel codice ACCESO

La camera arena regola da sola la luce all'avvio.

- 🟢 **ACCESO:** Esposizione automatica, poi bloccata.
  - *Esempio:* All'avvio la camera arena sceglie da sola la luce, poi la blocca.
- 🔴 **SPENTO:** Esposizione fissa.
  - *Esempio:* Luce della camera arena fissa: con luci diverse le foto sono scure o bruciate.
- **Cambialo se:** Solo dopo le misure della luce.
- **Consiglio:** non toccare

### `CAM_ARENA_BLOCCA_ESPOSIZIONE`  ·  nel codice ACCESO

Dopo l'assestamento blocca la luce della camera arena.

- 🟢 **ACCESO:** Foto tutte uguali, YOLO più sicuro.
  - *Esempio:* Luce della camera arena bloccata: tutte le foto delle palline sono uguali.
- 🔴 **SPENTO:** La luce cambia foto per foto.
  - *Esempio:* La luce cambia foto per foto e YOLO è meno sicuro.
- **Cambialo se:** Solo dopo le misure della luce.
- **Consiglio:** non toccare

### `CAM_VISTA_ABILITATA`  ·  nel codice ACCESO

Controllo VISTA all'avvio: le camere vedono bene?

- 🟢 **ACCESO:** Scrive 'VISTA OK' o 'ATTENZIONE' all'avvio.
  - *Esempio:* All'avvio in cabina "VISTA OK" oppure "ATTENZIONE: troppa luce".
- 🔴 **SPENTO:** Nessun controllo.
  - *Esempio:* Nessun controllo all'avvio.
- **Cambialo se:** Mai: è solo un controllo.
- **Consiglio:** lascia ACCESO

### `SALVA_FOTO`  ·  nel codice ACCESO

Salva le foto del percorso (per riaddestrare YOLO).

- 🟢 **ACCESO:** Foto in ~/OneDrive/Incroci (il robot non rallenta).
  - *Esempio:* Le foto degli incroci finiscono in ~/OneDrive/Incroci per riaddestrare YOLO.
- 🔴 **SPENTO:** Nessuna foto.
  - *Esempio:* Nessuna foto salvata.
- **Cambialo se:** Il disco si riempie.
- **Consiglio:** a piacere

### `BLOCCA_ESPOSIZIONE`  ·  nel codice SPENTO  ·  FIX 5

Taratura vecchia delle camere (prima della V46).

- 🟢 **ACCESO:** Blocca l'esposizione all'avvio.
  - *Esempio:* Taratura vecchia: blocca le camere all'avvio.
- 🔴 **SPENTO:** Non la blocca (la camera linea ha la sua taratura).
  - *Esempio:* La camera linea usa la sua taratura (CAM_LINEA_AUTOTARATURA).
- **Cambialo se:** Lasciatelo spento.
- **Consiglio:** non toccare

### `CAM_LINEA_AUTOTARATURA`  ·  nel codice ACCESO  ·  FIX 114

All'avvio la camera linea si tara da sola: LED accesi, luce bloccata, soglia del nero calcolata.

- 🟢 **ACCESO:** Soglia del nero adatta alla luce di quel momento.
  - *Esempio:* All'avvio: "CAMERA LINEA: soglia 121 (Otsu)", nero 58 e bianco 180.
- 🔴 **SPENTO:** Soglia fissa (110) e luce automatica.
  - *Esempio:* Soglia fissa 110 e luce automatica (16/11 12:00: arrivo a 391 s).
- **Cambialo se:** Il robot non vede la linea dopo l'avvio.
- **Consiglio:** lascia ACCESO

### `CAM_LINEA_RITARA_ALLO_SWITCH`  ·  nel codice ACCESO  ·  FIX 120

Se la taratura all'avvio è venuta male, la rifà quando si accende lo switch.

- 🟢 **ACCESO:** Seconda possibilità di taratura.
  - *Esempio:* Taratura venuta male all'avvio (robot in mano): "Rifaccio la taratura" quando parte la gara.
- 🔴 **SPENTO:** Resta quella dell'avvio.
  - *Esempio:* Resta la taratura sbagliata o quella di riserva.
- **Cambialo se:** Mai.
- **Consiglio:** lascia ACCESO

### `LUCE_SOCCORSO`  ·  nel codice ACCESO  ·  FIX 185

Se la camera della linea ha la luce bloccata e il pavimento diventa quasi nero (ombra) o bruciato (sole), la rimette in automatico.

- 🟢 **ACCESO:** Dopo 2 secondi di pavimento nero o bruciato la luce torna automatica e il robot continua a vedere la linea.
  - *Esempio:* Taratura fatta col sole, poi ombra: dopo 2 s "LUCE: ... SOCCORSO" e il robot vede di nuovo la linea.
- 🔴 **SPENTO:** La luce resta bloccata: col sole o all'ombra il robot può vedere tutto nero (15/12).
  - *Esempio:* 15/12 09:06: tutto nero per 259 s.
- **Cambialo se:** Scrive "SOCCORSO" quando la luce è normale.
- **Consiglio:** lascia ACCESO

### `CAM_LINEA_RITARA_DOPO_SOCCORSO`  ·  nel codice ACCESO  ·  FIX 186

Dopo un soccorso della luce, alla LoP successiva rifà la taratura della camera della linea.

- 🟢 **ACCESO:** Robot fermo 2,5 s sulla linea, poi luce di nuovo bloccata e giusta.
  - *Esempio:* Dopo il soccorso, alla LoP il robot si ferma 2,5 s sulla linea e rifà la taratura.
- 🔴 **SPENTO:** Resta la luce automatica fino alla fine della gara.
  - *Esempio:* Resta la luce automatica fino alla fine della gara.
- **Cambialo se:** La ritaratura dopo la LoP viene male o fa perdere tempo.
- **Consiglio:** lascia ACCESO

### `CAM_LINEA_FUOCO_MANUALE`  ·  nel codice ACCESO

Fuoco fisso della camera linea (8,3 cm dal pavimento).

- 🟢 **ACCESO:** Immagine sempre a fuoco sulla pista.
  - *Esempio:* La pista è sempre a fuoco, a 8,3 cm.
- 🔴 **SPENTO:** Autofocus (la camera può mettere a fuoco altro).
  - *Esempio:* L'autofocus a volte mette a fuoco male e la linea è sfocata.
- **Cambialo se:** Dopo aver cambiato lente o altezza della camera.
- **Consiglio:** non toccare

### `CAM_LINEA_BLOCCA_ESPOSIZIONE`  ·  nel codice ACCESO

Durante la taratura blocca la luce della camera linea.

- 🟢 **ACCESO:** Luce uguale per tutta la gara.
  - *Esempio:* Luce della camera linea uguale per tutta la gara: la soglia del nero resta giusta.
- 🔴 **SPENTO:** La luce cambia da sola.
  - *Esempio:* La luce cambia da sola e la soglia del nero può non andare più bene.
- **Cambialo se:** Solo con il prof.
- **Consiglio:** non toccare

### `CAM_ARENA_TEMPO_MAX`  ·  nel codice ACCESO  ·  FIX 158

Se la camera arena si blocca, il programma non si pianta.

- 🟢 **ACCESO:** Dopo 1,5 s scrive 'CAMERA ARENA FERMA' e cerca l'uscita lungo i muri.
  - *Esempio:* La camera arena si blocca: "CAMERA ARENA FERMA" e il robot cerca l'uscita lungo i muri.
- 🔴 **SPENTO:** Il programma può restare fermo (53 minuti il 3/12).
  - *Esempio:* 03/12: programma fermo 53 minuti.
- **Cambialo se:** Mai.
- **Consiglio:** lascia ACCESO

## Cabina e scatola nera

### `CABINA_ALTO_CONTRASTO`  ·  nel codice ACCESO  ·  FIX 144

Colori della cabina più chiari e leggibili.

- 🟢 **ACCESO:** Scritte bianche, colori accesi.
  - *Esempio:* Scritte bianche e colori accesi, leggibili anche da lontano.
- 🔴 **SPENTO:** Colori di prima.
  - *Esempio:* Colori più scuri, come prima.
- **Cambialo se:** A gusto.
- **Consiglio:** a piacere

### `PANNELLO`  ·  nel codice SPENTO  ·  FIX 42

Finestra vecchia 'ClaudeRob - STATO' oltre alla cabina.

- 🟢 **ACCESO:** Si apre anche la finestra (con le camere grandi).
  - *Esempio:* Si apre anche la finestra STATO con le camere grandi.
- 🔴 **SPENTO:** Solo la cabina nel terminale.
  - *Esempio:* Solo la cabina nel terminale.
- **Cambialo se:** Lasciatelo spento: rallenta.
- **Consiglio:** lascia SPENTO

### `FINESTRE_CAMERE`  ·  nel codice SPENTO  ·  FIX 51

Finestre vecchie di OpenCV con le camere.

- 🟢 **ACCESO:** Si aprono le finestre delle camere.
  - *Esempio:* Si aprono le finestre delle due camere.
- 🔴 **SPENTO:** Camere solo nella cabina.
  - *Esempio:* Le camere si vedono solo nella cabina.
- **Cambialo se:** Lasciatelo spento: si bloccavano.
- **Consiglio:** lascia SPENTO

### `UN_SOLO_PROGRAMMA`  ·  nel codice ACCESO  ·  FIX 110

Non fa partire un secondo programma del robot se uno sta già girando.

- 🟢 **ACCESO:** Due programmi non comandano gli stessi motori.
  - *Esempio:* Lanci il programma due volte: il secondo scrive l'avviso ed esce.
- 🔴 **SPENTO:** Pericoloso.
  - *Esempio:* Due programmi comandano gli stessi motori: il robot impazzisce.
- **Cambialo se:** Mai.
- **Consiglio:** non toccare

### `SCATOLA_NERA`  ·  nel codice ACCESO

Registra la gara nella scatola nera.

- 🟢 **ACCESO:** File run_... in ~/OneDrive/ScatolaNera.
  - *Esempio:* Ogni gara finisce in run_...jsonl e si può analizzare.
- 🔴 **SPENTO:** Niente registrazione: non si può capire cosa è successo.
  - *Esempio:* Dopo la gara non si sa cosa è successo.
- **Cambialo se:** Mai.
- **Consiglio:** lascia ACCESO

### `SCATOLA_FOTO`  ·  nel codice ACCESO

Nella scatola nera anche le foto piccole delle camere.

- 🟢 **ACCESO:** La moviola mostra cosa vedeva il robot.
  - *Esempio:* Nella moviola si vede cosa vedevano le camere.
- 🔴 **SPENTO:** File più piccoli, senza foto.
  - *Esempio:* File più piccoli, ma senza le immagini.
- **Cambialo se:** I file diventano troppo grandi da mandare.
- **Consiglio:** lascia ACCESO

### `CRUSCOTTO`  ·  nel codice ACCESO

Pagina web 3D del robot (http://IP-del-robot:8000).

- 🟢 **ACCESO:** Solo in laboratorio.
  - *Esempio:* In laboratorio dal PC: http://192.168.2.221:8000.
- 🔴 **SPENTO:** In gara: niente Wi-Fi.
  - *Esempio:* Niente pagina web (in gara il Wi-Fi non è permesso).
- **Cambialo se:** Sempre in gara (regolamento).
- **Consiglio:** solo laboratorio

### `DEBUG`  ·  nel codice SPENTO

Scrive tutto a ogni ciclo.

- 🟢 **ACCESO:** Molte scritte, il robot rallenta, la cabina non si vede.
  - *Esempio:* Scritte a ogni ciclo, utili solo per cercare un errore.
- 🔴 **SPENTO:** Normale.
  - *Esempio:* Programma normale.
- **Cambialo se:** Lasciatelo spento.
- **Consiglio:** lascia SPENTO

## SuperTeam

### `SQUADRA`  ·  nel codice SPENTO  ·  FIX 171

Comunicazione con il robot compagno (prove a squadre / SuperTeam).

- 🟢 **ACCESO:** Apre Wi-Fi e Bluetooth per parlare col compagno.
  - *Esempio:* Prova con la Justice League: i due robot si mandano messaggi.
- 🔴 **SPENTO:** Nessuna comunicazione (gare normali).
  - *Esempio:* Gara normale, nessuna comunicazione.
- **Cambialo se:** Sempre, tranne nelle prove a squadre.
- **Consiglio:** lascia SPENTO

### `SQUADRA_SPIKE_AVVIA`  ·  nel codice ACCESO  ·  FIX 176

Collegato a un LEGO SPIKE, fa partire il suo programma.

- 🟢 **ACCESO:** Lo SPIKE parte da solo.
  - *Esempio:* Il robot si collega allo SPIKE e fa partire il suo programma.
- 🔴 **SPENTO:** Il programma dello SPIKE va avviato a mano.
  - *Esempio:* Bisogna premere il tasto sullo SPIKE.
- **Cambialo se:** Il compagno vuole avviarlo lui.
- **Consiglio:** lascia ACCESO

### `SQUADRA_PARTI_DOPO_MAX`  ·  nel codice ACCESO  ·  FIX 171

Se il compagno non manda la parola in tempo, parte lo stesso.

- 🟢 **ACCESO:** Dopo l'attesa massima parte.
  - *Esempio:* Il compagno non manda "GO": dopo l'attesa il robot parte lo stesso.
- 🔴 **SPENTO:** Resta fermo.
  - *Esempio:* Il robot resta fermo ad aspettare.
- **Cambialo se:** Le regole della prova dicono di aspettare.
- **Consiglio:** lascia ACCESO
