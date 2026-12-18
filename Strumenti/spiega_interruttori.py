#!/usr/bin/env python3
"""LA PAGINA DEGLI INTERRUTTORI SPIEGATI (17/12, del robot a ruote, chiesta da Battista; portata il 17/12 per il cingolato): le stesse spiegazioni che il BIOS mostra
(Raspberry/interruttori_spiegati.json), in una pagina da leggere su GitHub o al computer, divise come nel BIOS.

    python3 Strumenti/spiega_interruttori.py                       (ultima versione, scrive INTERRUTTORI_SPIEGATI.md)
    python3 Strumenti/spiega_interruttori.py Cingoli_V7

Si rifà ogni volta che cambia interruttori_spiegati.json o arriva un interruttore nuovo.
"""
import os
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "Raspberry"))
os.environ["CASA_ROBOT"] = RADICE
import bios                                                    # noqa: E402  (stessa lettura degli interruttori del BIOS)

LOP = """## Prima di tutto: le regole delle LoP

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
"""


def main():
    nome = sys.argv[1] if len(sys.argv) > 1 else bios.versioni()[0]
    elenco = bios.leggi_interruttori(nome)
    righe = [f"# Gli interruttori spiegati ({nome})", "",
             "Le stesse spiegazioni del BIOS (menu **2 Interruttori**, tasto **I** per la spiegazione intera). Il testo sta in "
             "[`Raspberry/interruttori_spiegati.json`](Raspberry/interruttori_spiegati.json): se una frase non si capisce, "
             "si corregge lì e si rifà questa pagina con `python3 Strumenti/spiega_interruttori.py`. "
             "L'elenco tecnico (righe del codice, FIX) è in [`INTERRUTTORI.md`](INTERRUTTORI.md).", "", LOP]
    gruppo = None
    for v in elenco:
        if v["gruppo"] != gruppo:
            gruppo = v["gruppo"]
            righe += [f"## {gruppo}", ""]
        sp = v.get("semplice") or {}
        titolo = f"### `{v['nome']}`  ·  nel codice {'ACCESO' if v['codice'] else 'SPENTO'}"
        if v["fix"]:
            titolo += f"  ·  FIX {v['fix']}"
        righe += [titolo, ""]
        if not sp.get("cosa"):
            righe += [v["descr"], ""]
            continue
        righe += [sp["cosa"], ""]
        for etichetta, chiave in (("🟢 **ACCESO:**", "acceso"), ("    *Esempio:*", "esempio_acceso"),
                                  ("🔴 **SPENTO:**", "spento"), ("    *Esempio:*", "esempio_spento"),
                                  ("**Cambialo se:**", "spegni_se"), ("**Consiglio:**", "consiglio")):
            if sp.get(chiave):
                righe.append(f"- {etichetta.strip()} {sp[chiave]}" if not etichetta.startswith("    ")
                             else f"  - {etichetta.strip()} {sp[chiave]}")
        righe.append("")
    uscita = os.path.join(RADICE, "INTERRUTTORI_SPIEGATI.md")
    with open(uscita, "w", encoding="utf-8") as f:
        f.write("\n".join(righe))
    print(f"Scritto {os.path.relpath(uscita, RADICE)}: {len(elenco)} interruttori di {nome}")


if __name__ == "__main__":
    main()
