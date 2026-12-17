// =====================================================================================
//  InoSensorCingoli_V3 - Arduino Nano ESP32 del ROBOT COI CINGOLI (Justice League, RoboCup Junior Rescue Line)
//  V3 (17/12, Cingoli V6, FIX 190): le correzioni dello sketch V6 del robot a ruote (scatole nere del 14/12: con gli
//  sketch V4/V5 bussola SEMPRE a 0 e uno STOP ogni 1,2 s, perché il controllo "il BNO055 risponde?" lo dava per morto e
//  lo riavviava ogni 0,5 s, e durante il riavvio non partivano righe). La V2 di questo sketch veniva dalla V4: stesso
//  difetto. Segnate [CINGOLI V3 n]:
//  [CINGOLI V3 1] BNO055 come la V3 del robot a ruote (che sul robot funzionava): modo NDOF di base (BNO_MODO), "morto" solo
//                 se rotta, rollio e beccheggio sono TUTTI esattamente 0 per 0,5 s (niente prova dell'indirizzo a ogni
//                 lettura, niente accelerometro). Per riprovare IMUPLUS: BNO_MODO = OPERATION_MODE_IMUPLUS.
//  [CINGOLI V3 2] un BNO055 che resta "morto" si riprova sempre più di rado: 5, 10, 20, poi ogni 30 s.
//  [CINGOLI V3 3] durante un riavvio dei sensori le righe CONTINUANO (con gli ultimi valori): niente STOP finti. Le
//                 righe si fermano solo se i sensori sono bloccati da più di 1,5 s (bus I2C inchiodato).
//  Il laser sinistro resta su D7 (sul robot a ruote è passato a D8 solo perché il loro morsetto D7 è rotto).
//  --- V2 (10/12) ---
//  10/12/2026, Claude. Parte dallo sketch "InoSensorRobusto2 ESP32 V4" del robot a ruote (Robocassano27, V68):
//  due nuclei, 50 righe al secondo, BNO055 in modo IMUPLUS, watchdog (vedi le note [V4 n] qui sotto, uguali).
//  In più, per il robot coi cingoli (segnate [CINGOLI n]):
//  [CINGOLI 1] QUARTO LASER, dentro il cuoppo (XSHUT D4, indirizzo 0x33, modo Short, in MILLIMETRI): pallina presa?
//  [CINGOLI 2] GY-511 DI RISERVA (accelerometro 0x19 + magnetometro 0x1E, letti senza librerie): se il BNO055 manca,
//              il Raspberry calcola la rotta dalla bussola + motori (Cingoli V1-V4). Se il GY-511 non c'è, mandiamo 0.
//  [CINGOLI 3] BNO055 SOLO A 0x28. ATTENZIONE: 0x29 è l'indirizzo che OGNI laser VL53L1X ha all'accensione, prima che
//              lo sketch gli dia il suo: un BNO055 a 0x29 confonde l'accensione dei laser. Sulla scheda WCMCU-055 il pin
//              COM3 / I2C-SEL deve andare a GND (0x28). Se lo sketch lo trova a 0x29 lo scrive ("BNO055 SU 0x29").
//  [CINGOLI 4] RIGA DI 16 VALORI (Cingoli V5, FIX 178):
//     laser_sx,laser_fr,laser_dx (cm),laser_cuoppo (mm),rotta,rollio,beccheggio (BNO055; -999 = manca),
//     ax,ay,az (mg),mx,my,mz (GY-511 grezzo; 0 = manca),switch1,switch2,riavvii
//
//  Collegamenti: SDA A4, SCL A5, sensori a 3,3 V; XSHUT laser sinistro D7, davanti D6, destro D5, CUOPPO D4;
//  switch D2, D3. ALIMENTAZIONE: la Nano ESP32 SOLO dal cavo USB del Raspberry (dal robot a ruote, 10/12: alimentata
//  attraverso lo switch, a ogni LoP la porta USB spariva e la scheda ripartiva).
//  IDE: scheda "Arduino Nano ESP32", Pin Numbering "By Arduino pin (default)";
//  librerie VL53L1X (Pololu), Adafruit BNO055, Adafruit Unified Sensor. Prova del BNO055 da solo: ProvaBNO055.
//
//  --- note dello sketch V4 del robot a ruote (valgono anche qui) ---
//  InoSensorRobusto2 ESP32 V4 - Arduino Nano ESP32 (RoboCassano, RoboCup Junior Rescue Line)
//  Partito dalla V3 (10/12, Claude, a sua volta dalla V2 di Gioele). Novità del 10/12 segnate con [V4 n].
//  Va con ClaudeRob V68 (FIX 172-174), ma anche con le versioni prima: la riga mandata è la stessa.
//  
//  Riga mandata al Raspberry, ora 50 volte al secondo a 230400 baud (il programma del robot NON va cambiato):
//  laser SINISTRO, laser DAVANTI, laser DESTRO (cm), rotta, rollio, beccheggio, switch1, switch2, riavvii, urto
//  
//  [V4 1] DUE NUCLEI. La Nano ESP32 ha due processori (core 0 e core 1); la Nano classica uno solo.
//  Core 0: un compito ("taskSensori") legge SOLO i sensori I2C (3 laser + BNO055), senza fermarsi.
//  Core 1: loop() manda la riga al Raspberry ogni 20 ms con gli ultimi valori.
//  Prima, mentre un laser veniva riacceso (fino a ~0,2 s), non partiva niente: il Raspberry dopo 0,3 s di
//  silenzio ferma i motori e scrive "STOP / LoP" (scatola nera 10/12 11:09: uno STOP ogni 10,3 s con la V2).
//  Ora le righe continuano a partire. Se però i sensori sono fermi da più di 0,3 s (bus I2C bloccato) la riga
//  NON parte: meglio il silenzio (il Raspberry si ferma) che valori vecchi (robot alla cieca, 26/11 16:39).
//  [V4 2] LASER PIÙ VELOCI: tempo di misura 33 ms ogni 35 ms (prima 50 ms ogni 60): circa 28 misure al secondo per
//  laser invece di 16, sempre in modalità Long (fino a ~4 m). Un po' più di rumore: lo filtra già il Raspberry
//  (FrontaleFiltrato, mediana). Per tornare come prima: LASER_BUDGET_US 50000, LASER_PERIODO_MS 60.
//  [V4 3] BNO055 SENZA MAGNETOMETRO (modo IMUPLUS: giroscopio + accelerometro). I "salti della bussola" (+52 gradi in un
//  pacchetto alla svolta dopo l'altalena, FIX 149; -120/-128 dopo i riavvii del 10/12) vengono dalla fusione col
//  magnetometro, disturbata da motori, ferro e magneti. Il programma del robot usa solo DIFFERENZE di rotta
//  (gira di 90, torna alla rotta di prima), mai il nord: la rotta senza magnetometro va benissimo e non salta.
//  Parte da 0 all'accensione. Per tornare come prima: BNO_MODO OPERATION_MODE_NDOF.
//  [V4 4] BNO055 letto 100 volte al secondo (la sua fusione esce a 100 Hz); prima una volta per riga (20 al secondo).
//  [V4 5] BNO055 "morto" solo se non risponde sul bus o se rotta, rollio, beccheggio E accelerometro sono tutti a zero:
//  in IMUPLUS, fermo e in piano, rotta 0 e beccheggio 0 sono normali (la V3 lo avrebbe riavviato ogni 0,5 s).
//  [V4 6] Il watchdog (3 s) controlla tutti e due i compiti: se uno si pianta la scheda si riavvia da sola e il
//  Raspberry (V63, FIX 151) riapre la porta; dalla V68 la rotta riparte da dove era (FIX 174).
//  
//  Collegamenti (come V2/V3): SDA A4, SCL A5, sensori a 3,3 V; XSHUT laser sinistro D7, davanti D6, destro D5;
//  switch D2, D3. ALIMENTAZIONE: la Nano ESP32 va alimentata SOLO dal cavo USB del Raspberry; il filo dai 5 V del robot
//  a VIN/VBUS va staccato (con lo switch spento la porta USB spariva e la scheda si riavviava a ogni LoP).
//  IDE: scheda "Arduino Nano ESP32", Pin Numbering "By Arduino pin (default)";
//  librerie VL53L1X (Pololu), Adafruit BNO055, Adafruit Unified Sensor.
// =====================================================================================
#include <Wire.h>
#include <VL53L1X.h>
#include <Adafruit_BNO055.h>
#include <Adafruit_Sensor.h>
#include <esp_task_wdt.h>

const uint8_t XSHUT[] = {D7, D6, D5, D4}; // laser 1, 2, 3, 4 = sinistro, davanti, destro, CUOPPO [CINGOLI 1]
const uint8_t ADDR[] = {0x30, 0x31, 0x32, 0x33};
const int NL = 4;                          // [CINGOLI 1] quanti laser
const uint8_t BNO_ADDR = 0x28;             // [CINGOLI 3]
const uint8_t ACC_ADDR = 0x19, MAG_ADDR = 0x1E;   // [CINGOLI 2] GY-511
const uint8_t SW1_PIN = D2;
const uint8_t SW2_PIN = D3;
const bool LEGGI_URTI = false;

const unsigned long INVIO_MS = 20;              // [V4 1] una riga ogni 20 ms = 50 al secondo (prima 50 ms)
const unsigned long SENSORI_FERMI_MS = 1500;    // [CINGOLI V3 3] sensori fermi da più di così = niente righe (V2: 300,
                                                // ma un riavvio del BNO055 dura ~0,7 s: STOP finti ogni 1,2 s)
const uint32_t LASER_BUDGET_US = 33000;         // [V4 2] tempo di misura dei laser (minimo 33 ms in Long)
const uint32_t LASER_PERIODO_MS = 35;           // [V4 2] una misura ogni 35 ms
const unsigned long BNO_OGNI_MS = 10;           // [V4 4] BNO055 letto ogni 10 ms
const adafruit_bno055_opmode_t BNO_MODO = OPERATION_MODE_NDOF;      // [CINGOLI V3 1] come la V3/V6 del robot a ruote
                                                // (IMUPLUS, senza magnetometro: da riprovare, vedi sopra)

const unsigned long LASER_RIPROVA_MS = 30000;   // laser assente: si riprova ogni 30 s
const unsigned long LASER_FERMO_MS = 1000;      // laser che non dà misure nuove da 1 s = bloccato
const unsigned long BNO_RIPROVA_MS = 30000;     // BNO055 assente: begin() blocca a lungo, si riprova ogni 30 s
const unsigned long BNO_MORTO_MS = 500;         // BNO055 che non risponde (o tutto a zero) da 0,5 s = si riavvia
const uint32_t WATCHDOG_S = 3;                  // un compito fermo più di 3 s = la scheda si riavvia da sola

VL53L1X laser[NL];
Adafruit_BNO055 bno(55, BNO_ADDR);
bool laserOk[NL] = {};
unsigned long ultimaMisura[NL] = {};
unsigned long ultimoTentativo[NL] = {};
bool gyOk = false;                          // [CINGOLI 2]
unsigned long ultimoTentativoGy = 0;
bool avvisoBno29 = false;                   // [CINGOLI 3]
bool bnoOk = false;
unsigned long ultimoTentativoBno = 0, bnoMortoDa = 0, ultimaLetturaBno = 0;

// [V4 1] valori condivisi tra i due nuclei: si scrivono e si leggono dentro la "sezione critica"
portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;
struct Valori {
  int distanza[NL];          // [CINGOLI 1] l'ultimo (cuoppo) in mm
  int acc[3], mag[3];        // [CINGOLI 2] GY-511 grezzo
  int heading, roll, pitch;
  unsigned int riavvii;
  int urto;
  unsigned long giro;      // millis() dell'ultimo giro completo del compito dei sensori
  bool pronto;             // false finché i sensori non sono stati accesi la prima volta
};
volatile Valori condivisi = {};
Valori locali = {};        // copia di lavoro del compito dei sensori

void spegni(uint8_t pin) {
  digitalWrite(pin, LOW);
  pinMode(pin, OUTPUT);
}

bool presente(uint8_t addr) {
  Wire.beginTransmission(addr);
  return Wire.endTransmission() == 0;
}

void contaRiavvio() { if (locali.riavvii < 999) locali.riavvii++; }

// Accende SOLO il laser i e gli dà il suo indirizzo (gli altri restano ai loro indirizzi 0x30-0x32).
bool avviaLaser(int i) {
  esp_task_wdt_reset();
  spegni(XSHUT[i]);
  delay(10);
  pinMode(XSHUT[i], INPUT);                  // XSHUT rilasciato (resistenza della schedina verso 3,3 V)
  unsigned long t0 = millis();
  while (!presente(0x29) && millis() - t0 < 50) delay(2);
  laser[i] = VL53L1X();
  laser[i].setTimeout(100);
  ultimoTentativo[i] = millis();
  if (!presente(0x29) ||
      laser[i].readReg16Bit(VL53L1X::IDENTIFICATION__MODEL_ID) != 0xEACC ||
      !laser[i].init()) {
    spegni(XSHUT[i]);
    return false;
  }
  laser[i].setAddress(ADDR[i]);
  bool cuoppo = (i == 3);                    // [CINGOLI 1] il laser del cuoppo vede a pochi cm: modo Short
  if (!presente(ADDR[i]) || presente(0x29) ||
      !laser[i].setDistanceMode(cuoppo ? VL53L1X::Short : VL53L1X::Long) ||
      !laser[i].setMeasurementTimingBudget(cuoppo ? 20000 : LASER_BUDGET_US)) {     // [V4 2]
    spegni(XSHUT[i]);
    return false;
  }
  laser[i].startContinuous(cuoppo ? 25 : LASER_PERIODO_MS);        // [V4 2]
  ultimaMisura[i] = millis();
  return true;
}

void initVL53() {                            // solo all'accensione: tutti spenti, poi uno alla volta
  for (int i = 0; i < NL; i++) { spegni(XSHUT[i]); locali.distanza[i] = 0; laserOk[i] = false; }
  delay(20);
  if (presente(0x29) && !avvisoBno29) {      // [CINGOLI 3] con tutti i laser spenti 0x29 dovrebbe essere libero
    avvisoBno29 = true;
    Serial.println("BNO055 SU 0x29: spostatelo a 0x28 (COM3 / I2C-SEL a GND), altrimenti i laser non si accendono bene");
  }
  for (int i = 0; i < NL; i++) laserOk[i] = avviaLaser(i);
}

void leggiLaser(int i) {
  if (!laserOk[i]) { locali.distanza[i] = 0; return; }
  if (laser[i].dataReady()) {
    uint16_t mm = laser[i].read(false);
    if (!laser[i].timeoutOccurred() && laser[i].last_status == 0) {
      ultimaMisura[i] = millis();
      bool valida = laser[i].ranging_data.range_status == VL53L1X::RangeValid;
      locali.distanza[i] = valida ? (i == 3 ? mm : mm / 10) : 0;      // [CINGOLI 1] cuoppo in mm
    }
  }
  if (millis() - ultimaMisura[i] > LASER_FERMO_MS) locali.distanza[i] = 0;
}

void controllaLaser() {
  // al massimo UN laser riavviato per giro, così il giro resta corto
  for (int i = 0; i < NL; i++) {
    bool fermo = laserOk[i] && millis() - ultimaMisura[i] > LASER_FERMO_MS;
    bool assente = !laserOk[i];
    unsigned long attesa = assente ? LASER_RIPROVA_MS : 10000;
    if ((fermo || assente) && millis() - ultimoTentativo[i] >= attesa) {
      contaRiavvio();
      laserOk[i] = avviaLaser(i);
      return;
    }
  }
}

void initBNO() {
  esp_task_wdt_reset();
  bnoOk = bno.begin(BNO_MODO);               // [V4 3]
  ultimoTentativoBno = millis();
  bnoMortoDa = 0;
  if (bnoOk) {
    delay(100);
    bno.setExtCrystalUse(true);              // (rimette il modo scelto dopo aver impostato il quarzo)
  }
  esp_task_wdt_reset();
}

// [CINGOLI 2] GY-511 (LSM303DLHC), letto senza librerie, come nello sketch InoSensorCingoli
bool scriviReg(uint8_t a, uint8_t r, uint8_t v) {
  Wire.beginTransmission(a); Wire.write(r); Wire.write(v);
  return Wire.endTransmission() == 0;
}
bool leggiReg(uint8_t a, uint8_t r, uint8_t *b, uint8_t n) {
  Wire.beginTransmission(a); Wire.write(r);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(a, n) != n) return false;
  for (uint8_t i = 0; i < n; i++) b[i] = Wire.read();
  return true;
}
void initGY() {
  ultimoTentativoGy = millis();
  uint8_t id = 0;
  gyOk = leggiReg(MAG_ADDR, 0x0A, &id, 1) && id == 0x48
      && scriviReg(ACC_ADDR, 0x20, 0x57) && scriviReg(ACC_ADDR, 0x23, 0x08)
      && scriviReg(MAG_ADDR, 0x00, 0x18) && scriviReg(MAG_ADDR, 0x01, 0x20) && scriviReg(MAG_ADDR, 0x02, 0x00);
}
void leggiGY() {
  if (!gyOk) {
    for (int k = 0; k < 3; k++) { locali.acc[k] = 0; locali.mag[k] = 0; }
    if (millis() - ultimoTentativoGy >= 30000) initGY();   // assente: si riprova ogni 30 s (di solito non c'è)
    return;
  }
  uint8_t b[6];
  if (!leggiReg(ACC_ADDR, 0x28 | 0x80, b, 6)) { gyOk = false; contaRiavvio(); return; }
  for (int k = 0; k < 3; k++) locali.acc[k] = ((int16_t)(b[2 * k] | (b[2 * k + 1] << 8))) >> 4;
  if (!leggiReg(MAG_ADDR, 0x03, b, 6)) { gyOk = false; contaRiavvio(); return; }
  locali.mag[0] = (int16_t)((b[0] << 8) | b[1]);
  locali.mag[2] = (int16_t)((b[2] << 8) | b[3]);
  locali.mag[1] = (int16_t)((b[4] << 8) | b[5]);
}

uint8_t readBNOInterrupt() {
  Wire.beginTransmission(BNO_ADDR);
  Wire.write(0x37);
  if (Wire.endTransmission(false) != 0) return 0;
  if (Wire.requestFrom(0x28, 1) == 1) return Wire.read();
  return 0;
}

unsigned long bnoAttesa = 5000;                  // [CINGOLI V3 2] attesa prima del prossimo riavvio di un BNO055 "morto"

void leggiBNO() {
  if (!bnoOk) {
    locali.heading = locali.roll = locali.pitch = -999;   // [CINGOLI 4] -999 = BNO055 assente (il Raspberry usa il GY-511)
    if (millis() - ultimoTentativoBno >= BNO_RIPROVA_MS) { contaRiavvio(); pubblica(); initBNO(); }
    return;
  }
  if (millis() - ultimaLetturaBno < BNO_OGNI_MS) return;
  ultimaLetturaBno = millis();
  sensors_event_t ev = {};
  bno.getEvent(&ev, Adafruit_BNO055::VECTOR_EULER);
  // [CINGOLI V3 1] "morto" solo se le tre letture sono tutte esattamente 0 per BNO_MORTO_MS
  if (ev.orientation.x == 0 && ev.orientation.y == 0 && ev.orientation.z == 0) {
    if (!bnoMortoDa) bnoMortoDa = millis();
    else if (millis() - bnoMortoDa >= BNO_MORTO_MS && millis() - ultimoTentativoBno >= bnoAttesa) {
      contaRiavvio();
      pubblica();                              // [CINGOLI V3 3] le righe continuano durante il riavvio
      initBNO();
      bnoAttesa = min(bnoAttesa * 2, BNO_RIPROVA_MS);   // [CINGOLI V3 2] 5, 10, 20, 30 s
    }
  } else {
    bnoMortoDa = 0;
    bnoAttesa = 5000;
  }
  locali.heading = int(ev.orientation.x);
  locali.roll = int(ev.orientation.z - 2);
  locali.pitch = int(ev.orientation.y - 2);
  locali.urto = LEGGI_URTI ? ((readBNOInterrupt() >> 4) & 1) : 0;
}

void pubblica() {
  locali.giro = millis();
  portENTER_CRITICAL(&mux);
  for (int i = 0; i < NL; i++) condivisi.distanza[i] = locali.distanza[i];
  for (int k = 0; k < 3; k++) { condivisi.acc[k] = locali.acc[k]; condivisi.mag[k] = locali.mag[k]; }
  condivisi.heading = locali.heading;
  condivisi.roll = locali.roll;
  condivisi.pitch = locali.pitch;
  condivisi.riavvii = locali.riavvii;
  condivisi.urto = locali.urto;
  condivisi.giro = locali.giro;
  condivisi.pronto = locali.pronto;
  portEXIT_CRITICAL(&mux);
}

// [V4 1] COMPITO DEI SENSORI, sul core 0: l'unico che usa il bus I2C
void taskSensori(void *) {
  esp_task_wdt_add(NULL);                    // [V4 6]
  for (int i = 0; i < NL; i++) spegni(XSHUT[i]);
  Wire.begin();                              // A4 = SDA, A5 = SCL
  Wire.setClock(100000);                     // 100 kHz: cavi lunghi vicino ai motori, meglio non correre
  Wire.setTimeOut(25);
  initVL53();
  initBNO();
  initGY();                                  // [CINGOLI 2]
  locali.pronto = true;
  for (;;) {
    esp_task_wdt_reset();
    for (int i = 0; i < NL; i++) leggiLaser(i);
    controllaLaser();
    leggiBNO();
    leggiGY();                               // [CINGOLI 2]
    pubblica();
    delay(1);                                // lascia respirare il core 0 (e il suo watchdog)
  }
}

void setup() {
  Serial.begin(230400);
#if ESP_IDF_VERSION_MAJOR >= 5
  esp_task_wdt_config_t wdt = {.timeout_ms = WATCHDOG_S * 1000, .idle_core_mask = 0, .trigger_panic = true};
  esp_task_wdt_reconfigure(&wdt);
#else
  esp_task_wdt_init(WATCHDOG_S, true);
#endif
  esp_task_wdt_add(NULL);                    // loop() (core 1)
  pinMode(SW1_PIN, INPUT_PULLUP);
  pinMode(SW2_PIN, INPUT_PULLUP);
  xTaskCreatePinnedToCore(taskSensori, "sensori", 8192, NULL, 2, NULL, 0);
  Serial.println("READY CINGOLI V3");        // il Raspberry scarta questa riga (non ha 16 numeri)
}

void loop() {
  esp_task_wdt_reset();
  static unsigned long ultimoInvio = 0;
  if (millis() - ultimoInvio < INVIO_MS) { delay(1); return; }
  ultimoInvio = millis();
  Valori v;
  portENTER_CRITICAL(&mux);
  for (int i = 0; i < NL; i++) v.distanza[i] = condivisi.distanza[i];
  for (int k = 0; k < 3; k++) { v.acc[k] = condivisi.acc[k]; v.mag[k] = condivisi.mag[k]; }
  v.heading = condivisi.heading;
  v.roll = condivisi.roll;
  v.pitch = condivisi.pitch;
  v.riavvii = condivisi.riavvii;
  v.urto = condivisi.urto;
  v.giro = condivisi.giro;
  v.pronto = condivisi.pronto;
  portEXIT_CRITICAL(&mux);
  // [V4 1] sensori non ancora accesi o fermi: niente riga (il Raspberry lo vede come "Arduino zitto" e si ferma)
  if (!v.pronto || millis() - v.giro > SENSORI_FERMI_MS) return;
  int sw1 = digitalRead(SW1_PIN) == LOW;
  int sw2 = digitalRead(SW2_PIN) == LOW;
  // [CINGOLI 4] 16 valori
  Serial.printf("%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%u\n",
                v.distanza[0], v.distanza[1], v.distanza[2], v.distanza[3], v.heading, v.roll, v.pitch,
                v.acc[0], v.acc[1], v.acc[2], v.mag[0], v.mag[1], v.mag[2], sw1, sw2, v.riavvii);
}
