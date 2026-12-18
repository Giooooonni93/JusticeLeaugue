# JusticeLeaugue
Progetto dei ragazzi "Justice League" (Michele, Vincenzo, Giuseppe, Samuele) del robot cingolato: RoboCup Junior
Rescue Line, squadra RoboCassano, IISS "Erodoto di Thurii" di Cassano allo Ionio.

Versione attuale: **Cingoli V7** (FIX 180-190), provata nel simulatore coi cingoli; da provare sul robot dopo le tarature.

## Cosa c'è qui
- `Cingoli_V7/`: il programma del robot (Raspberry Pi 5). Si parte da `LEGGIMI_CINGOLI.md` (primo avvio e tarature).
  Le cartelle `Cingoli_V1/` ... `Cingoli_V6/` sono le versioni prima. Prove a squadre: `Cingoli_V7/SQUADRA_LEGGIMI.md`.
- `ISTRUZIONI_PROVE.md`: come si fa una prova del robot, in una pagina.
- `Simulatore_Cingoli_V3/`: il simulatore del robot coi cingoli, col BNO055 in NDOF (gare virtuali sul PC, senza robot).
- `Raspberry/`: il BIOS del robot (schermata all'accensione: versione, interruttori, prova a squadre).
- `Arduino/InoSensorCingoli_V3/`: lo sketch dell'Arduino Nano ESP32 (4 laser, BNO055, GY-511 di riserva, switch);
  `Arduino/ProvaBNO055/`: la prova del BNO055 al banco.
- `Meccanica_STL/`: i pezzi stampati in 3D (la base del robot coi cingoli).
- `INTERRUTTORI.md`: tutti i `True` / `False` che i ragazzi possono cambiare, con cosa fanno (Cingoli V7).
- `INTERRUTTORI_SPIEGATI.md`: gli stessi interruttori in parole semplici, con un esempio da ACCESO e uno da SPENTO
  (come nel BIOS, tasto I).
- `Strumenti/`: il controllo automatico delle versioni e l'analisi delle scatole nere.
- `CLAUDE.md`: com'è fatto il robot e le regole di lavoro (lo legge anche Claude Code a ogni sessione).
- `RIASSUNTO_ROBOT_A_RUOTE.md`: cosa abbiamo imparato col robot a ruote (repository `Giooooonni93/Robocassano27`).
