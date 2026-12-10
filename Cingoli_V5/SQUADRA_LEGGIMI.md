# Comunicazione col robot compagno (SuperTeam) – [FIX 171] + [FIX 176-177] (LEGO SPIKE, BIOS)

Nelle prove a squadre il nostro robot viene abbinato a caso a un robot di un'altra squadra e i due si mandano un segnale
("ho finito, parti tu"). Il nostro robot **ascolta e parla in quattro modi insieme**: Wi-Fi UDP, Wi-Fi TCP, pagina web,
Bluetooth. Il compagno ne usa uno, quello che sa fare il suo robot. I messaggi sono **parole semplici, una per riga**:
`GO`, `DONE`, `ARENA`, `EXIT`... (maiuscole o minuscole, non importa).

## In gara, passo per passo
1. **Conoscete il compagno**: chiedete cosa sa fare il suo robot (Wi-Fi? Bluetooth? che scheda?) e che parola manda.
   Dategli la **parte in inglese** qui sotto (o fategli fotografare questa pagina).
2. **Stessa rete Wi-Fi** (se usate il Wi-Fi): o la rete della gara, o il nostro Raspberry fa da rete (vedi sotto).
3. Chiudete il programma di gara e lanciate `python3 ProvaSquadra.py`: scrive i nostri IP. Provate i messaggi nei due
   versi finché arrivano. Dal telefono: `http://<nostro IP>:8080/` mostra i messaggi e ha i pulsanti.
4. In `ViennaDataConf.py`:
   - `SQUADRA = True`
   - `SQUADRA_ASPETTA_PARTENZA = "GO"` se il nostro robot deve partire DOPO il compagno (la parola che manda lui);
   - `SQUADRA_EVENTI`: cosa mandiamo e quando (es. `DONE` all'arrivo, `ARENA` entrando nell'arena);
   - se serve: `SQUADRA_COMPAGNO_IP`, `SQUADRA_COMPAGNO_URL`, `SQUADRA_BT_MAC`.
5. Gara: acceso lo switch, il robot aspetta la parola (anche se è arrivata prima), al massimo `SQUADRA_ASPETTA_MAX_S`
   secondi; quando arriva suona e parte. Nella scatola nera: "Squadra: ricevuto 'GO' (udp 192.168...)".
6. **Dopo la prova: `SQUADRA = False`** (nelle gare normali il regolamento non vuole comunicazioni radio).

## Il nostro Raspberry come rete Wi-Fi (se non c'è una rete per tutti e due)
```
sudo nmcli device wifi hotspot ifname wlan0 ssid ROBOCASSANO password robocassano
```
Il compagno si collega alla rete `ROBOCASSANO` (password `robocassano`); il nostro IP è di solito `10.42.0.1`.
Per spegnerla: `sudo nmcli connection down Hotspot`. ATTENZIONE: intanto il Raspberry non è più sulla rete della scuola.

## Bluetooth
- **Il compagno ha un modulo HC-05/HC-06 o un ESP32 classico** (lui aspetta, noi ci colleghiamo):
  ```
  bluetoothctl
    power on
    agent on
    scan on            (aspettate il nome del modulo, es. HC-05, e copiate il suo MAC)
    pair 98:D3:31:F5:12:34     (PIN di solito 1234 o 0000)
    trust 98:D3:31:F5:12:34
    quit
  ```
  poi `SQUADRA_BT_MAC = "98:D3:31:F5:12:34"` (oppure `sudo rfcomm bind 0 98:D3:31:F5:12:34 1`, che crea
  `/dev/rfcomm0`).
- **Il compagno si collega a noi** (telefono, ESP32 come "master"): `sudo rfcomm watch hci0 1` crea `/dev/rfcomm0`
  quando si collega (DA PROVARE: su alcuni sistemi serve `bluetoothd --compat`).
- Il **Bluetooth "BLE"** di un ESP32-S3/C3 per ora NON c'è: con quei robot si usa il Wi-Fi.

## LEGO SPIKE (V70, FIX 176)
Il compagno ha un hub **LEGO SPIKE Prime / Essential** (o Robot Inventor). Funziona con il firmware **Pybricks** (con il
firmware dell'app SPIKE di LEGO no):
1. sul computer, https://code.pybricks.com (Chrome o Edge): "Install Pybricks firmware" sull'hub (si torna indietro con
   l'app SPIKE quando si vuole);
2. si apre `spike_compagno.py` (in questa cartella), si collega l'hub e lo si carica; la squadra dello SPIKE mette in
   `parola_arrivata` cosa fare quando arriva una parola, e usa `print("GO")` per mandarne una;
3. si scollega l'hub dal computer (resta acceso): il nostro robot lo cerca per nome (`SQUADRA_SPIKE_NOME`, "" = il primo hub
   Pybricks), si collega e fa partire il programma;
4. sul Raspberry, una volta sola: `sudo apt install python3-bleak`.
Prova: tasto sinistro dell'hub (Essential: il tasto) = GO; le parole del nostro robot si vedono sullo schermo dell'hub.

## Dal BIOS (V70, FIX 177)
All'accensione, nel BIOS: **7 SuperTeam** -> la versione -> Comunicazione ACCESO, i canali, la parola per partire, l'IP del
compagno, il nome dello SPIKE... -> **S** (salva) -> **P** (prova di collegamento: si scrivono le parole e si vede cosa
arriva). Non serve più cambiare `ViennaDataConf.py`. Dopo la prova a squadre: Comunicazione SPENTO.

---

# Partner robot kit (English) – how to talk to our robot

Our robot listens on **all** these channels at the same time. Use the one your robot can do.
Messages are **plain words, one per line** (`GO`, `DONE`, ...), not case sensitive. Ask us which word we wait for and
which word we send.

| Channel | To send us a word | To receive our words |
|---|---|---|
| **Wi-Fi UDP** | send `GO\n` to our IP, port **5005** | listen on UDP port **5005** (we broadcast, each word 3 times) |
| **Wi-Fi TCP** | connect to our IP, port **5005**, write `GO\n` | stay connected: we write our words on the same connection |
| **Web (HTTP)** | open `http://<our IP>:8080/GO` | poll `http://<our IP>:8080/ultimo` (last word we sent) |
| **Bluetooth classic (SPP)** | we connect to your HC-05/HC-06/ESP32: just `Serial.println("GO")` | read lines from your Bluetooth serial |
| **LEGO SPIKE (Pybricks firmware)** | load our `spike_compagno.py` with code.pybricks.com, then `print("GO")` | words arrive on stdin, one per line (see `parola_arrivata`) |

From a phone: open `http://<our IP>:8080/` to see the messages and press buttons.

### Arduino + HC-05 / HC-06 (Bluetooth)
```cpp
#include <SoftwareSerial.h>
SoftwareSerial bt(10, 11);                 // RX, TX of the HC-05
void setup() { bt.begin(9600); }
void loop() {
  // when your robot has finished its task:
  //   bt.println("DONE");
  if (bt.available()) {
    String w = bt.readStringUntil('\n'); w.trim();
    if (w == "GO") { /* start your robot */ }
  }
}
```

### ESP32 (Wi-Fi UDP)
```cpp
#include <WiFi.h>
#include <WiFiUdp.h>
WiFiUDP udp;
IPAddress robot(10, 42, 0, 1);             // our IP (we tell you)
void setup() {
  WiFi.begin("ROBOCASSANO", "robocassano"); // or the event network
  while (WiFi.status() != WL_CONNECTED) delay(200);
  udp.begin(5005);
}
void manda(const char *w) { udp.beginPacket(robot, 5005); udp.print(w); udp.print("\n"); udp.endPacket(); }
void loop() {
  // when finished: manda("DONE");
  if (udp.parsePacket()) {
    char b[41] = {0}; udp.read(b, 40);
    if (strncmp(b, "GO", 2) == 0) { /* start */ }
  }
}
```

### Python (Raspberry Pi, PC)
```python
import socket
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.sendto(b"DONE\n", ("10.42.0.1", 5005))          # send a word
r = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); r.bind(("", 5005))
print(r.recvfrom(64))                              # wait for our word
```
