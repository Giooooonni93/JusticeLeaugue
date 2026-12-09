#!/usr/bin/env python3
"""ELENCO DEGLI INTERRUTTORI (True / False) di una versione del robot, per i ragazzi.

    python3 Strumenti/elenco_interruttori.py Cingoli_V4                 (stampa l'elenco)
    python3 Strumenti/elenco_interruttori.py Cingoli_V4 INTERRUTTORI.md (lo scrive nel file)

Legge ViennaDataConf.py della cartella e, per ogni riga NOME = True / False, prende la spiegazione scritta nel
commento (sulla riga, sulle righe sotto che continuano il commento, o se manca sulla riga sopra) e i numeri dei FIX.
Li divide per argomento. Funziona anche per le versioni del robot a ruote (ClaudeRob_V<n>).
"""
import os
import re
import sys

RIGA = re.compile(r"^([A-Z_][A-Z0-9_]*)\s*=\s*(True|False)\b\s*(?:#\s?(.*))?$")

# argomento -> parole nel nome (il primo che corrisponde vince)
ARGOMENTI = [
    ("Robot coi cingoli: trazione, GY-511, cuoppo", ["CINGOLI", "GY511", "ROTTA_FUSA", "CUOPPO", "SCARICO_DI_SCHIENA",
                                                      "PRESA_COL_LASER"]),
    ("Prove a squadre (SuperTeam)", ["SQUADRA"]),
    ("Suoni", ["SUONI"]),
    ("Ostacolo", ["OST_", "ARGENTO_OGGETTO"]),
    ("Rampe, altalena, robot sul muso", ["IMPENNATA", "ALTALENA", "FINE_SALITA", "VERDE_SALITA", "VERDE_DISCESA",
                                          "ROLLIO"]),
    ("Seguilinea, verdi, incroci, interruzioni", ["VERDE", "DIETRO", "OSCILLA", "INCROCI", "GAP_", "RECUPERO",
                                                   "SVOLT"]),
    ("Uscita dall'arena e arrivo", ["USCITA", "ARRIVO", "FERMO_DOPO", "FESTA"]),
    ("Arena: ingresso, palline, triangoli, muri", ["ARENA", "PALLINA", "RICERCA", "PARETE", "ENTRATA", "INGRESSO"]),
    ("Camere e luce", ["CAM_", "BLOCCA_ESPOSIZIONE", "LUCE", "FINESTRE_CAMERE"]),
    ("Sensori, Arduino, bussola", ["ARDUINO", "BUSSOLA", "GIRO", "LASER"]),
    ("Gara, switch e LoP", ["LOP", "SWITCH", "AZZERA", "UN_SOLO"]),
    ("Scatola nera, cabina, laboratorio", ["SCATOLA", "CABINA", "PANNELLO", "CRUSCOTTO", "DEBUG", "SALVA_FOTO"]),
]

# spiegazioni per gli interruttori che nel codice non hanno un commento vicino
SPIEGAZIONI = {
    "ROLLIO_POSITIVO_A_DESTRA": "verso del rollio: inclinate il robot a mano verso DESTRA e guardate la cabina; se scrive "
                                "\"verso sinistra\", cambiatelo",
    "CAM_ARENA_AUTOESPOSIZIONE": "camera arena con l'esposizione automatica (False = esposizione fissa)",
    "CAM_ARENA_BLOCCA_ESPOSIZIONE": "all'avvio e all'ingresso nell'arena la camera arena misura la luce e poi BLOCCA "
                                    "esposizione e guadagno (se c'è abbastanza luce): le palline si vedono sempre uguali",
    "CAM_VISTA_ABILITATA": "controlli dell'avvio delle camere (luce, nero visto, \"VISTA OK / ATTENZIONE\"): solo "
                           "avvisi, non impediscono la partenza",
    "CAM_LINEA_FUOCO_MANUALE": "camera linea a fuoco FISSO a CAM_LINEA_FUOCO_CM (8,3 cm, la distanza dal pavimento); "
                               "False = autofocus",
}

# consigli in più (cose che è facile sbagliare)
ATTENZIONE = {
    "DEBUG": "in gara deve restare False (stampa a ogni ciclo: il robot rallenta)",
    "CRUSCOTTO": "solo in laboratorio (in gara niente comunicazioni)",
    "SQUADRA": "True SOLO nelle prove a squadre; nelle gare normali False",
    "CINGOLI": "sul robot coi cingoli sempre True (False solo per il vecchio simulatore)",
    "CUOPPO": "sul robot coi cingoli sempre True",
    "SCATOLA_NERA": "lasciatela sempre True: ogni correzione nasce dalla scatola nera",
    "CINGOLI_FERMO_SENZA_SEGNALE": "True solo se TaraCingoli.py (prova s) ha visto che i servo si fermano senza segnale",
    "OST_SEGUI_CONTORNO": "da provare sul robot prima di metterlo True in gara",
}


def leggi(percorso):
    righe = open(percorso, encoding="utf-8").read().splitlines()
    out = []
    for i, r in enumerate(righe):
        m = RIGA.match(r)
        if not m:
            continue
        nome, valore, commento = m.group(1), m.group(2) == "True", (m.group(3) or "").strip()
        testo = [commento] if commento else []
        j = i + 1
        while j < len(righe) and re.match(r"^\s+#", righe[j]):          # commento che continua sotto
            testo.append(righe[j].strip().lstrip("#").strip())
            j += 1
        if not testo:                                                   # nessun commento: quello sopra
            k = i - 1
            sopra = []
            while k >= 0 and righe[k].startswith("#") and not righe[k].startswith("# ----") and len(sopra) < 3:
                sopra.insert(0, righe[k].lstrip("#").strip())
                k -= 1
            testo = sopra
        frase = " ".join(t for t in testo if t)
        if nome in SPIEGAZIONI:
            frase = SPIEGAZIONI[nome] + (" " + " ".join(re.findall(r"\[FIX \d+\]", frase)) if "FIX" in frase else "")
        fix = sorted({int(x) for x in re.findall(r"FIX (\d+)", frase)})
        frase = re.sub(r"\[FIX \d+\]\s*", "", frase)
        frase = re.sub(r"^interruttore:?\s*", "", frase, flags=re.I).strip()
        if len(frase) > 260:                                            # la prima parte basta
            taglio = max(frase.rfind(". ", 0, 260), frase.rfind("; ", 0, 260))
            frase = frase[:taglio + 1] if taglio > 80 else frase[:257] + "..."
        out.append({"nome": nome, "valore": valore, "testo": frase or "(senza spiegazione nel codice)",
                    "fix": fix, "riga": i + 1})
    return out


def argomento(nome):
    for titolo, parole in ARGOMENTI:
        if any(p in nome for p in parole):
            return titolo
    return "Altro"


def scrivi(cartella, voci):
    vers = os.path.basename(os.path.abspath(cartella))
    righe = [f"# Gli interruttori del robot ({vers})", "",
             f"Tutti i `True` / `False` che si possono cambiare in `{vers}/ViennaDataConf.py`, {len(voci)} in tutto, "
             "divisi per argomento. Elenco creato da `" + os.path.basename(os.path.dirname(os.path.abspath(__file__)))
             + f"/elenco_interruttori.py {vers} INTERRUTTORI.md` (rifatelo a ogni versione nuova).",
             "",
             "**Come si usano:** si apre `ViennaDataConf.py`, si cerca il nome (Notepad++: Cerca), si cambia `True` in "
             "`False` o il contrario, si salva e si riavvia il programma. Ogni idea nuova ha il suo interruttore: se in "
             "gara va peggio, si spegne in 10 secondi senza fare una versione nuova. Il numero di riga può cambiare da "
             "una versione all'altra; il nome no.",
             "",
             "**Regola della squadra:** se un interruttore cambia per sempre, si scrive nel CHANGELOG (e la volta dopo "
             "diventa una versione nuova). La scatola nera scrive quale versione ha girato, non gli interruttori "
             "cambiati a mano: annotate cosa avete cambiato!", ""]
    gruppi = {}
    for v in voci:
        gruppi.setdefault(argomento(v["nome"]), []).append(v)
    ordine = [t for t, _ in ARGOMENTI] + ["Altro"]
    for titolo in ordine:
        if titolo not in gruppi:
            continue
        righe += [f"## {titolo}", "", "| Interruttore | Ora | Cosa fa | FIX |", "|---|---|---|---|"]
        for v in gruppi[titolo]:
            testo = v["testo"].replace("|", "/")
            if v["nome"] in ATTENZIONE:
                testo += f" ⚠️ **{ATTENZIONE[v['nome']]}**"
            stato = "✅ True" if v["valore"] else "⬜ False"
            fix = ", ".join(str(x) for x in v["fix"]) or "-"
            righe.append(f"| `{v['nome']}` (riga {v['riga']}) | {stato} | {testo} | {fix} |")
        righe.append("")
    return "\n".join(righe) + "\n"


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    cartella = sys.argv[1]
    voci = leggi(os.path.join(cartella, "ViennaDataConf.py"))
    testo = scrivi(cartella, voci)
    if len(sys.argv) > 2:
        with open(sys.argv[2], "w", encoding="utf-8") as f:
            f.write(testo)
        print(f"Scritto {sys.argv[2]}: {len(voci)} interruttori")
    else:
        print(testo)


if __name__ == "__main__":
    main()
