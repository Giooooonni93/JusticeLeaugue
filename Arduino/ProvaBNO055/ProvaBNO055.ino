// =====================================================================================
//  ProvaBNO055 - prova AL BANCO della scheda WCMCU-055 (BNO055) prima di montarla sul robot coi cingoli.
//  10/12/2026, Claude (Cingoli V5, FIX 178). Serve SOLO la Nano ESP32 e il BNO055: niente laser, niente robot.
//
//  Collegamenti: VCC -> 3,3 V, GND -> GND, SDA -> A4, SCL -> A5. COM3 / I2C-SEL -> GND (indirizzo 0x28).
//  IDE: scheda "Arduino Nano ESP32"; librerie Adafruit BNO055 e Adafruit Unified Sensor.
//  Monitor seriale a 115200.
//
//  Cosa fa:
//   1. SCANSIONE I2C: elenca gli indirizzi che rispondono (deve esserci 0x28; 0x29 = spostare COM3 a GND!).
//   2. Controlla che sia un BNO055 vero (registro 0x00 = 0xA0) e lo accende in modo IMUPLUS col quarzo esterno.
//   3. Stampa 5 volte al secondo: rotta, rollio, beccheggio, taratura (sistema/giro/acc 0-3), temperatura,
//      secondi dall'accensione. Comandi dal monitor seriale: z = la rotta di adesso diventa 0 (per le prove).
//
//  LE DUE PROVE (scrivete i risultati, servono per decidere se la scheda e le saldature sono buone):
//   A. GIRI A SQUADRA: appoggiate la scheda contro una squadra, z, giratela di 90 gradi contro la squadra e tornate
//      indietro, 10 volte. Alla fine deve tornare a 0 entro 1-2 gradi. Fate anche un giro di 360.
//   B. FERMA 5 MINUTI: z, poi non toccatela. Dopo 5 minuti la rotta deve essersi spostata di pochi gradi.
//   Se la rotta salta, si blocca o la scheda sparisce dalla scansione: saldature o fili (rifateli prima di montarla).
// =====================================================================================
#include <Wire.h>
#include <Adafruit_BNO055.h>
#include <Adafruit_Sensor.h>

// 17/12: NDOF (con il magnetometro) come lo sketch V6 del robot a ruote, che sul robot funziona; IMUPLUS (senza
// magnetometro) da riprovare: cambiate qui e rifate le prove A e B, poi mandate i numeri a Claude.
const adafruit_bno055_opmode_t MODO = OPERATION_MODE_NDOF;
uint8_t indirizzo = 0x28;
Adafruit_BNO055 *bno = nullptr;
float zero = 0;

bool presente(uint8_t a) {
  Wire.beginTransmission(a);
  return Wire.endTransmission() == 0;
}

uint8_t leggiReg(uint8_t a, uint8_t r) {
  Wire.beginTransmission(a);
  Wire.write(r);
  if (Wire.endTransmission(false) != 0) return 0xFF;
  if (Wire.requestFrom(a, (uint8_t)1) != 1) return 0xFF;
  return Wire.read();
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Wire.begin();
  Wire.setClock(100000);
  Wire.setTimeOut(25);
  Serial.println("\n=== ProvaBNO055 ===");
  Serial.print("Scansione I2C: ");
  int trovati = 0;
  for (uint8_t a = 1; a < 127; a++) {
    if (presente(a)) { Serial.print("0x"); Serial.print(a, HEX); Serial.print(" "); trovati++; }
  }
  Serial.println(trovati ? "" : "NIENTE (fili? alimentazione?)");
  if (presente(0x28)) indirizzo = 0x28;
  else if (presente(0x29)) {
    indirizzo = 0x29;
    Serial.println("ATTENZIONE: il BNO055 e' a 0x29. Sul robot DEVE stare a 0x28 (0x29 e' l'indirizzo dei laser");
    Serial.println("all'accensione): collegate COM3 / I2C-SEL a GND. Per questa prova vado avanti a 0x29.");
  } else {
    Serial.println("Nessun BNO055 (ne' 0x28 ne' 0x29). Controllate VCC, GND, SDA, SCL e le saldature.");
    return;
  }
  uint8_t id = leggiReg(indirizzo, 0x00);
  Serial.print("Chip ID: 0x"); Serial.print(id, HEX);
  Serial.println(id == 0xA0 ? " -> e' un BNO055 vero" : " -> NON e' 0xA0: non e' un BNO055 o non risponde bene");
  bno = new Adafruit_BNO055(55, indirizzo);
  if (!bno->begin(MODO)) {
    Serial.println("begin() fallito: il BNO055 non parte. Saldature e alimentazione.");
    bno = nullptr;
    return;
  }
  delay(100);
  bno->setExtCrystalUse(true);
  Serial.println(MODO == OPERATION_MODE_NDOF ? "BNO055 acceso in NDOF (con la bussola), quarzo esterno."
                                             : "BNO055 acceso in IMUPLUS (senza bussola), quarzo esterno.");
  Serial.println("tempo_s  rotta  rollio  beccheggio  taratura(sis/giro/acc)  temp  (z = azzera la rotta)");
}

void loop() {
  if (!bno) { delay(1000); return; }
  if (Serial.available()) {
    char c = Serial.read();
    if (c == 'z' || c == 'Z') {
      sensors_event_t e;
      bno->getEvent(&e, Adafruit_BNO055::VECTOR_EULER);
      zero = e.orientation.x;
      Serial.println("--- rotta azzerata ---");
    }
  }
  static unsigned long ultimo = 0;
  if (millis() - ultimo < 200) return;
  ultimo = millis();
  if (!presente(indirizzo)) { Serial.println("IL BNO055 NON RISPONDE (filo staccato? saldatura?)"); return; }
  sensors_event_t e;
  bno->getEvent(&e, Adafruit_BNO055::VECTOR_EULER);
  float rotta = e.orientation.x - zero;
  while (rotta < -180) rotta += 360;
  while (rotta > 180) rotta -= 360;
  uint8_t sis, giro, acc, mag;
  bno->getCalibration(&sis, &giro, &acc, &mag);
  Serial.printf("%7.1f  %6.1f  %6.1f  %10.1f   %u/%u/%u   %3d C\n", millis() / 1000.0, rotta,
                e.orientation.z, e.orientation.y, sis, giro, acc, bno->getTemp());
}
