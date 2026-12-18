"""Prova dello SWITCH SPENTO DURANTE L'INGRESSO (FIX 188 del cingolato = FIX 178 del robot a ruote V71, foto della cabina 11/12 09:12).

Appena il robot scrive "Verificata entrata" (sta per passare la porta dell'arena), lo switch viene spento per alcuni
secondi e poi riacceso (una LoP; nel simulatore il robot non viene spostato). Prima il programma continuava l'ingresso a
motori fermi e alla fine scriveva "Trovata Fine Linea" = "Sono entrato nell'arena" anche se il robot era ancora fuori.
Il simulatore non si tocca: lo switch si spegne solo dentro questo script.

Uso: python3 prova_lop_ingresso.py <cartella versione> [secondi di switch spento, es. 6] [scenario] [quale ingresso: 1]
"""
import json
import os
import subprocess
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
SIM = max((os.path.join(QUI, "..", d) for d in os.listdir(os.path.join(QUI, ".."))
           if d.startswith("Simulatore_Cingoli_V")), key=lambda d: int(d.rsplit("_V", 1)[1]))

GARA = r'''
import sys, json
sys.path.insert(0, sys.argv[1])
import mondo, esegui
durata, quale = float(sys.argv[5]), int(sys.argv[6])
stato = {"visti": 0, "da": None}
log_vero = mondo.Mondo.scrivi_log
def scrivi_log(self, testo):
    log_vero(self, testo)
    if "Verificata entrata" in testo:
        stato["visti"] += 1
        if stato["visti"] == quale and stato["da"] is None:
            stato["da"] = self.t
            self.switch_avvio = False
mondo.Mondo.scrivi_log = scrivi_log
passo_vero = mondo.Mondo.passo
def passo(self, dt):
    passo_vero(self, dt)
    if stato["da"] is not None and self.t >= stato["da"] + durata and not self.switch_avvio and not stato.get("riacceso"):
        self.switch_avvio = True
        stato["riacceso"] = True
mondo.Mondo.passo = passo
r = esegui.esegui(sys.argv[2], sys.argv[3], 480, {"seme": 1}, sys.argv[4])
chiavi = ("Verificata entrata", "Trovata Fine Linea", "Ingresso interrotto", "AVVIO ARENA", "Switch spento",
          "Uscita confermata", "GARA FINITA", "Laser: ")
righe = [f"{t:6.1f} {m[:110]}" for t, m in r["log"] if any(k in m for k in chiavi)]
print("RISULTATO " + json.dumps({"fine": r["fine"], "durata": r["durata"], "spento_da": stato["da"],
                                 "eventi": [e["testo"] for e in r["eventi"]][:12], "righe": righe[:14]}))
'''


def main():
    cartella = os.path.abspath(sys.argv[1])
    durata = sys.argv[2] if len(sys.argv) > 2 else "6"
    scenario = sys.argv[3] if len(sys.argv) > 3 else "scuola"
    quale = sys.argv[4] if len(sys.argv) > 4 else "1"
    nome = "lop_ingresso_" + os.path.basename(cartella)
    out = subprocess.run([sys.executable, "-c", GARA, SIM, cartella, nome, scenario, durata, quale], cwd=SIM,
                         capture_output=True, text=True, timeout=1800)
    riga = [l for l in out.stdout.splitlines() if l.startswith("RISULTATO ")]
    if not riga:
        print(out.stdout[-2000:], out.stderr[-3000:])
        sys.exit(1)
    r = json.loads(riga[0][10:])
    print(f"== {os.path.basename(cartella)}: switch spento per {durata} s da {r['spento_da']} s, fine: {r['fine']} "
          f"dopo {r['durata']} s")
    for x in r["righe"]:
        print("   ", x)
    print("   eventi del simulatore:", "; ".join(r["eventi"]))


if __name__ == "__main__":
    main()
