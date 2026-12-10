# JusticeLeaugue
Progetto dei ragazzi "Justice League" (Michele, Vincenzo, Giuseppe, Samuele) del robot cingolato: RoboCup Junior
Rescue Line, squadra RoboCassano, IISS "Erodoto di Thurii" di Cassano allo Ionio.

Versione attuale: **Cingoli V5** (FIX 178), provata nel simulatore coi cingoli; da provare sul robot dopo le tarature.

## Cosa c'è qui
- `Cingoli_V5/`: il programma del robot (Raspberry Pi 5). Si parte da `LEGGIMI_CINGOLI.md` (primo avvio e tarature).
  Le cartelle `Cingoli_V1/` ... `Cingoli_V4/` sono le versioni prima. Prove a squadre: `Cingoli_V5/SQUADRA_LEGGIMI.md`.
- `Simulatore_Cingoli_V2/`: il simulatore del robot coi cingoli, col BNO055 (gare virtuali sul PC, senza robot).
- `Raspberry/`: il BIOS del robot (schermata all'accensione: versione, interruttori, prova a squadre).
- `Arduino/InoSensorCingoli_V2/`: lo sketch dell'Arduino Nano ESP32 (4 laser, BNO055, GY-511 di riserva, switch);
  `Arduino/ProvaBNO055/`: la prova del BNO055 al banco.
- `Meccanica_STL/`: i pezzi stampati in 3D (la base del robot coi cingoli).
- `INTERRUTTORI.md`: tutti i `True` / `False` che i ragazzi possono cambiare, con cosa fanno (Cingoli V5).
- `Strumenti/`: il controllo automatico delle versioni e l'analisi delle scatole nere.
- `CLAUDE.md`: com'è fatto il robot e le regole di lavoro (lo legge anche Claude Code a ogni sessione).
- `RIASSUNTO_ROBOT_A_RUOTE.md`: cosa abbiamo imparato col robot a ruote (repository `Giooooonni93/Robocassano27`).
