// =====================================================================================
//  InoSensorCingoli.ino  -  ARDUINO NANO ESP32 del robot COI CINGOLI (RoboCup Junior Rescue Line)
//  IISS "Erodoto di Thurii" - 09/12/2026, partendo da InoSensorRobusto2.ino (robot a ruote, 28/11)
//
//  COSA FA: legge 4 laser VL53L1X (sinistro, davanti, destro e quello DENTRO IL CUOPPO), il GY-511
//  (LSM303DLHC: accelerometro + magnetometro) e i 2 switch, e manda al Raspberry, 20 volte al
//  secondo, una riga con 13 valori separati da virgole (230400 baud):
//
//     laser_sx,laser_fr,laser_dx,laser_cuoppo,ax,ay,az,mx,my,mz,switch1,switch2,riavvii
//
//   - laser_sx, laser_fr, laser_dx in cm (come prima), 0 = nessuna misura;
//   - laser_cuoppo in MILLIMETRI (la pallina e' a pochi cm: servono i mm), 0 = nessuna misura;
//   - ax, ay, az: accelerometro in mg (1000 = 1 g), assi della scheda GY-511;
//   - mx, my, mz: magnetometro GREZZO (assi della scheda). I conti (beccheggio, rollio, rotta con la
//     taratura) li fa il Raspberry (ViennaGY511.py): cosi' la taratura si cambia senza ricaricare la Nano;
//   - switch1, switch2: stessa codifica di prima;
//   - riavvii: quante volte i sensori sono ripartiti dall'accensione (diagnosi, come InoSensorRobusto2).
//
//  IL GY-511 NON HA IL GIROSCOPIO: la rotta viene dalla bussola, corretta e "fusa" con i comandi
//  dei motori sul Raspberry (FIX 162 e 163 in ViennaClsRobot.py).
//
//  Quello che c'era gia' resta: tempo massimo su I2C (25 ms), laser che non aspettano, nessun ciclo
//  infinito, sensori rimessi in piedi se l'I2C si blocca, laser fermo -> riavvio dei laser.
//  NUOVO: GY-511 che non risponde o che manda sempre gli stessi numeri -> si riavvia.
//
//  SCHEDA: Arduino NANO ESP32 (va bene anche una Nano classica: lo sketch si adatta da solo).
//   - IDE di Arduino: Strumenti > Scheda > "Arduino Nano ESP32" (pacchetto "Arduino ESP32 Boards").
//   - Strumenti > Pin Numbering: "By Arduino pin (default)". IMPORTANTE: con "By GPIO number" il
//     numero 4 non e' piu' il pin D4 e i laser non si accendono.
//   - La Nano ESP32 lavora a 3,3 V: i moduli GY-511 e VL53L1X vanno alimentati a 3,3 V oppure da
//     VIN/5 V SOLO se hanno il regolatore sulla scheda (quasi tutti i GY-511 e i VL53L1X Pololu lo hanno).
//     I pin della Nano ESP32 NON sopportano 5 V.
//   - Sul Raspberry compare come /dev/ttyACM0 (la Nano classica come /dev/ttyUSB0): il programma del
//     robot le cerca tutte e due. La velocita' (230400) con la Nano ESP32 non conta: e' USB nativa.
//  COLLEGAMENTI (da confermare con la squadra):
//   - I2C: A4 = SDA, A5 = SCL. GY-511: VIN, GND, SDA, SCL.
//   - XSHUT dei laser: sinistro D7, davanti D6, destro D5, CUOPPO D4.
//   - switch: D2 e D3 verso GND (pull-up interno).
//  Librerie: solo VL53L1X (Pololu). Il GY-511 si legge senza librerie.
// =====================================================================================
#include <Wire.h>
#include <VL53L1X.h>
#if defined(ARDUINO_ARCH_AVR)
#include <avr/wdt.h>
#endif

// -------------------- IMPOSTAZIONI --------------------
// WATCHDOG: solo Nano classica col bootloader NUOVO (vedi InoSensorRobusto2). Sulla Nano ESP32 per ora
// non c'e' (da aggiungere dopo le prime prove). 0 = spento.
#define USA_WATCHDOG 0

// -------------------- PIN --------------------
#define SW1_PIN 2
#define SW2_PIN 3
#define XSHUT_1 7     // sinistro
#define XSHUT_2 6     // davanti
#define XSHUT_3 5     // destro
#define XSHUT_4 4     // dentro il cuoppo

// -------------------- GY-511 (LSM303DLHC) --------------------
#define ACC_ADDR 0x19          // accelerometro
#define MAG_ADDR 0x1E          // magnetometro
#define CTRL_REG1_A 0x20
#define CTRL_REG4_A 0x23
#define OUT_X_L_A 0x28
#define CRA_REG_M 0x00
#define CRB_REG_M 0x01
#define MR_REG_M 0x02
#define OUT_X_H_M 0x03
#define IRA_REG_M 0x0A         // registro di identificazione: deve valere 'H' (0x48)

// -------------------- SENSORI --------------------
VL53L1X laser[4];
const uint8_t XSHUT[4] = {XSHUT_1, XSHUT_2, XSHUT_3, XSHUT_4};
const uint8_t INDIRIZZO[4] = {0x30, 0x31, 0x32, 0x33};
bool laserOk[4] = {false, false, false, false};
int  distanza[4] = {0, 0, 0, 0};             // laser 0-2 in cm, laser 3 (cuoppo) in mm
unsigned long ultimaMisura[4] = {0, 0, 0, 0};

bool gyOk = false;
unsigned long ultimoTentativoGy = 0;
int acc[3] = {0, 0, 0};
int mag[3] = {0, 0, 0};
int precedente[6] = {0, 0, 0, 0, 0, 0};
unsigned long ugualeDa = 0;                  // da quando il GY-511 manda sempre gli stessi numeri

unsigned long lastSend = 0;
const unsigned long SEND_INTERVAL_MS = 50;   // 20 Hz
unsigned int riavvii = 0;

const unsigned long GY_UGUALE_MS = 500;      // stessi numeri per mezzo secondo = bloccato
const unsigned long LASER_FERMO_MS = 1000;
const unsigned long LASER_RIAVVIO_OGNI_MS = 10000;
unsigned long ultimoRiavvioLaser = 0;

// -------------------- I2C con tempo massimo --------------------
void avviaI2C() {
  Wire.begin();
  Wire.setClock(100000);                     // 100 kHz: piu' lento ma piu' resistente ai disturbi
#if defined(ARDUINO_ARCH_AVR)
  Wire.setWireTimeout(25000, true);          // comunicazione oltre 25 ms: interrotta e bus resettato
#else
  Wire.setTimeOut(25);                       // Nano ESP32 e altre schede
#endif
}

bool i2cBloccato() {
#if defined(ARDUINO_ARCH_AVR)
  if (Wire.getWireTimeoutFlag()) { Wire.clearWireTimeoutFlag(); return true; }
#endif
  return false;
}

bool scriviRegistro(uint8_t ind, uint8_t reg, uint8_t val) {
  Wire.beginTransmission(ind);
  Wire.write(reg);
  Wire.write(val);
  return Wire.endTransmission() == 0;
}

// legge n byte a partire dal registro reg; false se qualcosa non va (niente attese infinite)
bool leggiRegistri(uint8_t ind, uint8_t reg, uint8_t *buf, uint8_t n) {
  Wire.beginTransmission(ind);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(ind, n) != n) return false;
  for (uint8_t i = 0; i < n; i++) buf[i] = Wire.read();
  return true;
}

// -------------------- LASER VL53L1X --------------------
bool avviaLaser(uint8_t i) {
  digitalWrite(XSHUT[i], HIGH);
  delay(10);
  laser[i].setTimeout(100);
  if (!laser[i].init()) return false;
  laser[i].setAddress(INDIRIZZO[i]);
  if (i == 3) {
    laser[i].setDistanceMode(VL53L1X::Short);  // cuoppo: la pallina e' a pochi cm
    laser[i].setMeasurementTimingBudget(20000);
    laser[i].startContinuous(25);
  } else {
    laser[i].setDistanceMode(VL53L1X::Long);   // come prima
    laser[i].setMeasurementTimingBudget(33000);
    laser[i].startContinuous(33);
  }
  return true;
}

void initVL53() {
  for (uint8_t i = 0; i < 4; i++) {
    pinMode(XSHUT[i], OUTPUT);
    digitalWrite(XSHUT[i], LOW);               // tutti spenti: poi uno alla volta, ognuno col suo indirizzo
  }
  delay(10);
  for (uint8_t i = 0; i < 4; i++) {
    laserOk[i] = avviaLaser(i);
    ultimaMisura[i] = millis();
    if (!laserOk[i]) { Serial.print("VL53L1X #"); Serial.print(i + 1); Serial.println(" FAIL"); }
  }
}

void leggiLaser(uint8_t i) {
  if (!laserOk[i]) { distanza[i] = 0; return; }
  if (laser[i].dataReady()) {
    int mm = laser[i].read(false);
    distanza[i] = (i == 3) ? mm : mm / 10;     // cuoppo in mm, gli altri in cm come prima
    ultimaMisura[i] = millis();
  }
}

// -------------------- GY-511 --------------------
void initGY() {
  ultimoTentativoGy = millis();
  ugualeDa = 0;
  uint8_t id = 0;
  gyOk = leggiRegistri(MAG_ADDR, IRA_REG_M, &id, 1) && id == 0x48
      && scriviRegistro(ACC_ADDR, CTRL_REG1_A, 0x57)     // accelerometro 100 Hz, assi X Y Z accesi
      && scriviRegistro(ACC_ADDR, CTRL_REG4_A, 0x08)     // +-2 g, alta risoluzione (1 mg per unita')
      && scriviRegistro(MAG_ADDR, CRA_REG_M, 0x18)       // magnetometro 75 Hz
      && scriviRegistro(MAG_ADDR, CRB_REG_M, 0x20)       // +-1,3 gauss
      && scriviRegistro(MAG_ADDR, MR_REG_M, 0x00);       // misura continua
  if (!gyOk) Serial.println("GY-511 FAIL");
}

bool leggiGY() {
  uint8_t b[6];
  if (!leggiRegistri(ACC_ADDR, OUT_X_L_A | 0x80, b, 6)) return false;   // 0x80 = indirizzo che avanza da solo
  for (uint8_t i = 0; i < 3; i++) {
    int16_t v = (int16_t)(b[2 * i] | (b[2 * i + 1] << 8));
    acc[i] = v >> 4;                           // 12 bit allineati a sinistra -> mg
  }
  if (!leggiRegistri(MAG_ADDR, OUT_X_H_M, b, 6)) return false;          // ordine: X, Z, Y (alto, basso)
  mag[0] = (int16_t)((b[0] << 8) | b[1]);
  mag[2] = (int16_t)((b[2] << 8) | b[3]);
  mag[1] = (int16_t)((b[4] << 8) | b[5]);
  return true;
}

void riavviaSensori() {
  if (riavvii < 999) riavvii++;
  Wire.end();
  avviaI2C();
  initVL53();
  initGY();
}

// -------------------- SETUP --------------------
void setup() {
#if defined(ARDUINO_ARCH_AVR)
  MCUSR = 0;
  wdt_disable();
#endif
  Serial.begin(230400);
  avviaI2C();
  pinMode(SW1_PIN, INPUT_PULLUP);
  pinMode(SW2_PIN, INPUT_PULLUP);
  initVL53();
  initGY();
  Serial.println("READY CINGOLI");
#if USA_WATCHDOG && defined(ARDUINO_ARCH_AVR)
  wdt_enable(WDTO_1S);
#endif
}

// -------------------- LOOP --------------------
void loop() {
#if USA_WATCHDOG && defined(ARDUINO_ARCH_AVR)
  wdt_reset();
#endif
  if (i2cBloccato()) riavviaSensori();
  if (!gyOk && millis() - ultimoTentativoGy > 2000) initGY();   // non c'era: si riprova ogni 2 s

  if (millis() - lastSend < SEND_INTERVAL_MS) return;
  lastSend = millis();

  for (uint8_t i = 0; i < 4; i++) leggiLaser(i);
  for (uint8_t i = 0; i < 4; i++) {
    if (laserOk[i] && millis() - ultimaMisura[i] > LASER_FERMO_MS
        && millis() - ultimoRiavvioLaser > LASER_RIAVVIO_OGNI_MS) {
      Serial.print("LASER #"); Serial.print(i + 1); Serial.println(" FERMO: riavvio i laser");
      ultimoRiavvioLaser = millis();
      if (riavvii < 999) riavvii++;
      initVL53();
      break;
    }
  }

  if (gyOk) {
    if (!leggiGY()) {
      Serial.println("GY-511 NON RISPONDE: lo riavvio");
      if (riavvii < 999) riavvii++;
      initGY();
      for (uint8_t i = 0; i < 3; i++) { acc[i] = 0; mag[i] = 0; }
    } else {
      // sempre gli stessi 6 numeri per mezzo secondo = bloccato (un sensore vivo cambia sempre un poco)
      bool uguale = true;
      int ora[6] = {acc[0], acc[1], acc[2], mag[0], mag[1], mag[2]};
      for (uint8_t i = 0; i < 6; i++) { if (ora[i] != precedente[i]) uguale = false; precedente[i] = ora[i]; }
      if (!uguale) ugualeDa = 0;
      else if (ugualeDa == 0) ugualeDa = millis();
      else if (millis() - ugualeDa > GY_UGUALE_MS) {
        Serial.println("GY-511 BLOCCATO: lo riavvio");
        if (riavvii < 999) riavvii++;
        initGY();
      }
    }
  } else {
    for (uint8_t i = 0; i < 3; i++) { acc[i] = 0; mag[i] = 0; }
  }

  int sw1 = (digitalRead(SW1_PIN) == LOW) ? 1 : 0;   // stessa codifica di prima
  int sw2 = (digitalRead(SW2_PIN) == LOW) ? 1 : 0;

  for (uint8_t i = 0; i < 4; i++) { Serial.print(distanza[i]); Serial.print(","); }
  for (uint8_t i = 0; i < 3; i++) { Serial.print(acc[i]); Serial.print(","); }
  for (uint8_t i = 0; i < 3; i++) { Serial.print(mag[i]); Serial.print(","); }
  Serial.print(sw1); Serial.print(",");
  Serial.print(sw2); Serial.print(",");
  Serial.println(riavvii);
}
