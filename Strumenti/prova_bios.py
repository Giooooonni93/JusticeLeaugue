"""Prova del BIOS (V69): fa girare Raspberry/bios.py in un terminale finto 120 x 40 (pyte), con una "casa" finta del Raspberry
(versioni V64, V65, V68, V69 copiate dal repository, modelli YOLO finti, due scatole nere finte), preme i tasti e salva le
schermate in PNG. Alla fine stampa impostazioni.json della V69 (deve esserci USCITA_DISCESA_FUORI false).

Uso:  pip install pyte pillow
      python3 prova_bios.py [cartella dove salvare le schermate]     (di base: ./anteprima_bios)
"""
import os, pty, sys, time, select, json, shutil
import pyte
from PIL import Image, ImageDraw, ImageFont

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "anteprima_bios")
os.makedirs(OUT, exist_ok=True)
CASA = os.path.join(OUT, "casa_finta")
shutil.rmtree(CASA, ignore_errors=True)
os.makedirs(os.path.join(CASA, "OneDrive", "ScatolaNera"))
for v in ("Cingoli_V5", "Cingoli_V6", "Cingoli_V7"):
    os.makedirs(os.path.join(CASA, v))
    for f in os.listdir(os.path.join(REPO, v)):
        if f.endswith(".py") or f == "avvia.sh":
            shutil.copy(os.path.join(REPO, v, f), os.path.join(CASA, v, f))
    if v != "Cingoli_V5":
        for m in ("best_ncnn_model_Cross3", "best_ncnn_model_PalCol3", "best_ncnn_model_TrianFull3", "best_ncnn_model_Exit3"):
            os.makedirs(os.path.join(CASA, v, m))
            with open(os.path.join(CASA, v, m, "model.ncnn.bin"), "wb") as f: f.truncate(2_000_000)
            with open(os.path.join(CASA, v, m, "model.ncnn.param"), "wb") as f: f.truncate(5000)
with open(os.path.join(CASA, "Cingoli_V7", "impostazioni.json"), "w") as f:
    json.dump({"OST_SEGUI_CONTORNO": True}, f)
# scatole nere di esempio (solo intestazione e qualche campione)
for nome, imp, dur, lop in (("run_2026-12-10_12-09-58_V64.jsonl", None, 643.2, 9), ("run_2026-12-11_10-15-02_V69.jsonl", {"OST_SEGUI_CONTORNO": [False, True]}, 412.6, 3)):
    with open(os.path.join(CASA, "OneDrive", "ScatolaNera", nome), "w") as f:
        testa = {"tipo": "intestazione", "versione": "x"}
        if imp is not None: testa["impostazioni"] = imp
        f.write(json.dumps(testa) + "\n" + json.dumps({"tipo": "c", "t": dur, "lop": lop}) + "\n")

COL, RIG = 120, 40
class Schermo(pyte.Screen):
    """(BIOS 1.6) pyte non conosce CSI n S / CSI n T (scorri su / giu' nella regione), che ncurses usa: senza, alcune
    righe restavano quelle di prima solo nell'anteprima (sul terminale vero no)."""
    def scroll_up(self, n=1, *a, **k):
        x, y = self.cursor.x, self.cursor.y
        alto, basso = self.margins or pyte.screens.Margins(0, self.lines - 1)
        self.cursor.y = basso
        for _ in range(max(1, n or 1)):
            self.index()
        self.cursor.x, self.cursor.y = x, y
    def scroll_down(self, n=1, *a, **k):
        x, y = self.cursor.x, self.cursor.y
        alto, basso = self.margins or pyte.screens.Margins(0, self.lines - 1)
        self.cursor.y = alto
        for _ in range(max(1, n or 1)):
            self.reverse_index()
        self.cursor.x, self.cursor.y = x, y
pyte.ByteStream.csi = dict(pyte.ByteStream.csi, S="scroll_up", T="scroll_down")
schermo = Schermo(COL, RIG); flusso = pyte.ByteStream(schermo)
pid, fd = pty.fork()
if pid == 0:
    os.environ.update(CASA_ROBOT=CASA, TERM="xterm", LANG="C.UTF-8", LC_ALL="C.UTF-8", COLUMNS=str(COL), LINES=str(RIG))
    os.execvp("python3", ["python3", os.path.join(REPO, "Raspberry", "bios.py"), "--secondi", "8"])
import fcntl, termios, struct
fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", RIG, COL, 0, 0))

def leggi(sec):
    fine = time.time() + sec
    while time.time() < fine:
        r, _, _ = select.select([fd], [], [], 0.05)
        if r:
            try: flusso.feed(os.read(fd, 65536))
            except OSError: return

COLORI = {"black": (0, 0, 0), "red": (170, 0, 0), "green": (0, 170, 0), "brown": (170, 170, 0), "yellow": (255, 255, 85),
          "blue": (0, 0, 170), "magenta": (170, 0, 170), "cyan": (0, 170, 170), "white": (200, 200, 200), "default": None}
font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 15)
fontb = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 15)
CW, CH = 9, 19
def foto(nome):
    img = Image.new("RGB", (COL * CW, RIG * CH), (0, 0, 0)); d = ImageDraw.Draw(img)
    for y in range(RIG):
        riga = schermo.buffer[y]
        for x in range(COL):
            c = riga[x]
            fg = COLORI.get(c.fg) or (200, 200, 200); bg = COLORI.get(c.bg) or (0, 0, 0)
            if c.bold and c.fg in ("red", "green", "brown"): fg = {"red": (255, 85, 85), "green": (85, 255, 85), "brown": (255, 255, 85)}[c.fg]
            if c.bold and c.fg == "white": fg = (255, 255, 255)
            if c.fg == "white" and not c.bold: fg = (230, 230, 230)
            if c.reverse: fg, bg = bg, fg
            d.rectangle([x * CW, y * CH, (x + 1) * CW - 1, (y + 1) * CH - 1], fill=bg)
            if c.data.strip():
                d.text((x * CW, y * CH + 1), c.data, font=fontb if c.bold else font, fill=fg)
    img.save(os.path.join(OUT, nome))
    print("salvata", nome)

def tasto(s, attesa=0.6):
    os.write(fd, s.encode() if isinstance(s, str) else s); leggi(attesa)

SU, GIU, DX, SX, INVIO, ESC = "\x1bOA", "\x1bOB", "\x1bOC", "\x1bOD", "\r", "\x1b"
leggi(3.0); foto("1_accensione.png")
tasto(" ", 1.0); foto("2_menu.png")
tasto("1", 1.0); foto("3_versioni.png")
tasto(ESC, 0.8)
tasto("2", 1.0); tasto(INVIO, 1.0); foto("4_interruttori_ostacolo.png")
tasto(DX); tasto(DX); tasto(DX); tasto(DX); tasto(GIU); tasto(GIU); foto("5_interruttori_uscita.png")
tasto("i", 0.8); foto("5b_spiegazione_intera.png"); tasto(" ", 0.6)   # (1.8) tasto I
tasto(INVIO); foto("6_interruttore_cambiato.png")
tasto("s", 0.8); foto("7_salvato.png")
tasto(ESC); tasto("5", 1.0); foto("8_scatole_nere.png")
tasto(ESC); tasto("4", 4.0); foto("9_controllo_pezzi.png")
tasto(ESC); tasto("7", 1.0); tasto(INVIO, 2.0); foto("10_superteam.png")
tasto(INVIO)                                             # SQUADRA acceso
for _ in range(7): tasto(GIU, 0.2)
tasto(INVIO, 0.5); tasto("GO", 0.3); tasto(INVIO)       # parola per partire = GO
for _ in range(3): tasto(GIU, 0.2)
tasto(INVIO, 0.5); tasto("192.168.4.1", 0.3); tasto(INVIO)   # IP del compagno
for _ in range(6): tasto(GIU, 0.2)
tasto(INVIO, 0.5); tasto("JusticeHub", 0.3); tasto(INVIO)    # nome dello SPIKE
tasto("s", 0.8); foto("11_superteam_salvato.png")
tasto("p", 4.0); tasto("GO\r", 2.0); foto("12_prova_collegamento.png")
tasto("q\r", 2.0); foto("13_ritorno.png")
tasto(ESC); tasto("q", 1.0)
print(open(os.path.join(CASA, "Cingoli_V7", "impostazioni.json")).read())
