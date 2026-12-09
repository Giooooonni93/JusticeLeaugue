import time
import smbus2
from gpiozero import LED
import threading
import serial
import glob

# =========================================================
#   FUNZIONI ANGOLARI
# =========================================================
def normalize_angle(angle):
    angle = angle % 360
    if angle < 0:
        angle += 360
    return angle

def angle_difference(target, current):
    return (target - current + 540) % 360 - 180


# =========================================================
#   CLASSE ROBOT COMPLETA (CON LETTURA ARDUINO ROBUSTA)
# =========================================================
class Robot:

    def __init__(self, bus_num=1, address=0x40, arduino_port=None):
        self.running = True

        # PCA9685
        self.bus = smbus2.SMBus(bus_num)
        self.address = address
        self._init_pca9685()

        # Motori
        self.ruota_avanti_sx = 15
        self.ruota_avanti_dx = 0
        self.servo_braccio = 7
        # Se hai la pinza, definisci il canale:
        #self.servo_pinza = 8

        # LED
        self.linee = {
            'Luce1': LED(12),
            'Luce2': LED(25),
        }

        # Stato sensori (da Arduino)
        self._lock = threading.Lock()
        self._last_distances = (0, 0, 0, 0)
        self._last_imu = (0.0, 0.0, 0.0)
        self._last_switch = False

        # Avvia lettura Arduino
        self.arduino = None
        self._serial_buffer = ""
        self._init_arduino(arduino_port)

        # PID
        self.pid_kp = 1.8
        self.pid_ki = 0.05
        self.pid_kd = 0.4
        self.pid_integrale = 0.0
        self.pid_errore_prec = 0.0

        self.linee['Luce1'].value = 0
        self.linee['Luce2'].value = 0

    # ---------------------------------------------------------
    #   RICERCA PORTA ARDUINO
    # ---------------------------------------------------------
    def _find_arduino_port(self):
        ports = glob.glob("/dev/ttyUSB*") + glob.glob("/dev/ttyACM*")
        if not ports:
            return None
        return ports[0]

    # ---------------------------------------------------------
    #   ARDUINO SERIAL INIT ROBUSTO
    # ---------------------------------------------------------
    def _init_arduino(self, port=None):
        print("Ricerca porta Arduino...")

        if port is None:
            port = self._find_arduino_port()

        if port is None:
            print("Nessuna porta Arduino trovata. Riprovo tra 2 secondi...")
            time.sleep(2)
            return self._init_arduino()

        for tentativo in range(5):
            try:
                print(f"Tentativo {tentativo+1}: apro {port}...")
                self.arduino = serial.Serial(port, 230400, timeout=0)
                self.arduino.reset_input_buffer()
                print(f"Arduino connesso su {port}")
                break
            except Exception as e:
                print(f"Errore apertura {port}: {e}")
                time.sleep(1)
        else:
            print("Impossibile aprire la porta Arduino. Riprovo...")
            time.sleep(2)
            return self._init_arduino()

        self._serial_buffer = ""
        threading.Thread(target=self._arduino_reader, daemon=True).start()
        print("Lettura Arduino avviata")

    # ---------------------------------------------------------
    #   ARDUINO SERIAL READER ROBUSTO
    # ---------------------------------------------------------
    def _arduino_reader(self):
        while self.running:
            try:
                if self.arduino is None:
                    time.sleep(0.1)
                    continue

                n = self.arduino.in_waiting
                if n > 0:
                    data = self.arduino.read(n).decode(errors="ignore")
                    self._serial_buffer += data

                    while "\n" in self._serial_buffer:
                        line, self._serial_buffer = self._serial_buffer.split("\n", 1)
                        line = line.strip()
                        if not line:
                            continue

                        parts = line.split(",")
                        # D1,D2,D3,D4,HD,RL,PT,SW1
                        if len(parts) != 8:
                            continue

                        try:
                            d1, d2, d3, d4 = map(int, parts[:4])
                            hd, rl, pt = map(float, parts[4:7])
                            sw1 = parts[7] == "1"
                        except ValueError:
                            continue

                        with self._lock:
                            self._last_distances = (d1, d2, d3, d4)
                            # ordine coerente: (pitch, roll, heading)
                            self._last_imu = (pt, rl, hd)
                            self._last_switch = sw1

                time.sleep(0.005)  # ritmo stabile, evita stress USB

            except serial.SerialException as e:
                print("⚠️  Arduino disconnesso! Tentativo di riconnessione...", e)
                try:
                    if self.arduino:
                        self.arduino.close()
                except:
                    pass
                self.arduino = None
                time.sleep(1)
                self._init_arduino()
                return

            except Exception as e:
                print("Errore lettura Arduino:", e)
                time.sleep(0.05)

    # ---------------------------------------------------------
    #   PCA9685
    # ---------------------------------------------------------
    def _init_pca9685(self):
        for tentativo in range(5):
            try:
                self.bus.write_byte_data(self.address, 0x00, 0x20)
                self.bus.write_byte_data(self.address, 0x01, 0x04)
                self.set_pwm_freq(50)
                print("PCA9685 inizializzato correttamente")
                return
            except OSError as e:
                print(f"[PCA9685] Errore I2C ({e}), tentativo {tentativo+1}/5")
                time.sleep(0.2)
        print("PCA9685 NON RISPONDE. Fermare il robot.")

    def set_pwm_freq(self, freq):
        prescale = int(round(25000000.0 / (4096 * freq)) - 1)
        old_mode = self.bus.read_byte_data(self.address, 0x00)
        self.bus.write_byte_data(self.address, 0x00, (old_mode & 0x7F) | 0x10)
        self.bus.write_byte_data(self.address, 0xFE, prescale)
        self.bus.write_byte_data(self.address, 0x00, old_mode)
        time.sleep(0.005)
        self.bus.write_byte_data(self.address, 0x00, old_mode | 0xa1)

    def _set_pwm(self, channel, on, off):
        data = [on & 0xFF, on >> 8, off & 0xFF, off >> 8]
        for _ in range(4):
            try:
                self.bus.write_i2c_block_data(self.address, 0x06 + 4 * channel, data)
                return
            except OSError:
                time.sleep(0.1)
        print("[WARN] PCA9685 non risponde (I2C Err 121) - canale:", channel)

    def _map_speed_to_pulse(self, speed_percent):
        pulse = 307 + int((speed_percent / 100) * 102)
        return max(204, min(409, pulse))

    def _set_motor(self, channel, speed_percent):
        pulse = self._map_speed_to_pulse(speed_percent)
        self._set_pwm(channel, 0, pulse)

    def stop_motors(self):
        self._set_motor(self.ruota_avanti_sx, 0)
        self._set_motor(self.ruota_avanti_dx, 0)

    def _set_servo_angle(self, channel, angle):
        PulseMin = 110
        PulseMax = 530
        pulse = int((PulseMax - (angle / 180.0) * (PulseMax - PulseMin)))
        self._set_pwm(channel, 0, pulse)

    # ---------------------------------------------------------
    #   LETTURE PUBBLICHE (DA ARDUINO)
    # ---------------------------------------------------------
    def Distanze(self):
        with self._lock:
            return self._last_distances

    def GetGyro(self):
        with self._lock:
            return self._last_imu

    def GetSwitch(self):
        with self._lock:
            return {'sw_Sf': self._last_switch}

    def GetSensori(self):
        with self._lock:
            return {
                'distanze': self._last_distances,
                'imu': self._last_imu,
                'switch': self._last_switch
            }

    # ---------------------------------------------------------
    #   LED
    # ---------------------------------------------------------
    def GetOnLed1(self):
        self.linee['Luce1'].value = 0
        time.sleep(0.5)

    def GetOnLed2(self):
        self.linee['Luce2'].value = 0
        time.sleep(0.5)

    def GetOffLed1(self):
        self.linee['Luce1'].value = 1
        time.sleep(0.5)

    def GetOffLed2(self):
        self.linee['Luce2'].value = 1
        time.sleep(0.5)

    # ---------------------------------------------------------
    #   STERZO E MOVIMENTO
    # ---------------------------------------------------------
    def Sterzo(self, velocità, sterzo):
        velocità = max(-100, min(100, velocità))
        sterzo = max(-100, min(100, sterzo))

        if sterzo < 0:
            sinistra = 0.95 - 2*abs(sterzo) / 100
            destra = 1.05
        elif sterzo > 0:
            sinistra = 0.95
            destra = 1.05 - 2*abs(sterzo) / 100
        else:
            if velocità > 0:
                sinistra = 0.95
                destra = 1.05
            else:
                sinistra = 1.05
                destra = 0.95

        if velocità <= 20:
            velocità_sinistra = int(velocità/1.5 * sinistra)
            velocità_destra = int(velocità/1.5 * destra)
        elif velocità <= 35:
            velocità_sinistra = int(velocità/1.4 * sinistra)
            velocità_destra = int(velocità/1.4 * destra)
        elif velocità <= 55:
            velocità_sinistra = int(velocità/1.4 * sinistra)
            velocità_destra = int(velocità/1.4 * destra)
        elif velocità <= 65:
            velocità_sinistra = int(velocità/1.2 * sinistra)
            velocità_destra = int(velocità/1.2 * destra)
        elif velocità <= 80:
            velocità_sinistra = int(velocità/0.8 * sinistra)
            velocità_destra = int(velocità/0.8 * destra)
        elif velocità <= 90:
            velocità_sinistra = int(velocità/1.2 * sinistra)
            velocità_destra = int(velocità/1.2 * destra)
        else:
            velocità_sinistra = int(velocità/1.8 * sinistra)
            velocità_destra = int(velocità/1.8 * destra)

        self._set_motor(self.ruota_avanti_sx, -velocità_sinistra)
        self._set_motor(self.ruota_avanti_dx, velocità_destra)

    def Stop(self):
        self.stop_motors()

    # ---------------------------------------------------------
    #   FILTRI E MOVIMENTI AVANZATI
    # ---------------------------------------------------------
    def filtro_heading(self, heading, alpha=0.98):
        if not hasattr(self, "_heading_filtrato"):
            self._heading_filtrato = heading
        self._heading_filtrato = alpha * self._heading_filtrato + (1 - alpha) * heading
        return self._heading_filtrato

    def _rotation_speed_profile(self, errore, velocita_base):
        errore = abs(errore)
        if errore > 30:
            return velocita_base
        else:
            return max(30, int(velocita_base * 0.7))

    def Gira(self, gradi, velocita=30):
        _, _, start_heading = self.GetGyro()
        start_heading = normalize_angle(start_heading)

        target = normalize_angle(start_heading + gradi)
        direction = 1 if gradi > 0 else -1

        if abs(gradi) == 360:
            target = start_heading
            completed_full_turn = False

        while True:
            _, _, heading = self.GetGyro()
            heading = normalize_angle(heading)
            errore = angle_difference(target, heading)

            if abs(gradi) == 360:
                if not completed_full_turn and abs(angle_difference(start_heading, heading)) > 180:
                    completed_full_turn = True
                if completed_full_turn and abs(errore) < 2:
                    break
            else:
                if abs(errore) < 2:
                    break

            vel = self._rotation_speed_profile(errore, velocita)
            if direction > 0:
                self.Sterzo(vel, 100)
            else:
                self.Sterzo(vel, -100)

            time.sleep(0.05)

        self.Stop()

    def _pid(self, errore, dt):
        self.pid_integrale += errore * dt
        derivata = 0
        if dt > 0:
            derivata = (errore - self.pid_errore_prec) / dt
        output = (
            self.pid_kp * errore +
            self.pid_ki * self.pid_integrale +
            self.pid_kd * derivata
        )
        self.pid_errore_prec = errore
        return output

    def GiraPID(self, gradi, velocita=40):
        _, _, start_heading = self.GetGyro()
        start_heading = normalize_angle(start_heading)

        target = normalize_angle(start_heading + gradi)
        direction = 1 if gradi > 0 else -1

        full_turn = abs(gradi) == 360
        passed_half = False

        self.pid_integrale = 0
        self.pid_errore_prec = 0
        last_time = time.time()

        while True:
            _, _, heading = self.GetGyro()
            heading = normalize_angle(heading)
            errore = angle_difference(target, heading)

            if full_turn:
                if not passed_half and abs(angle_difference(start_heading, heading)) > 180:
                    passed_half = True
                if passed_half and abs(errore) < 2:
                    break
            else:
                if abs(errore) < 2:
                    break

            now = time.time()
            dt = now - last_time
            last_time = now

            pid_output = self._pid(errore, dt)
            vel = self._rotation_speed_profile(errore, velocita)
            sterzo = 100 if direction > 0 else -100
            vel = max(20, min(vel, abs(pid_output)))

            self.Sterzo(vel, sterzo)
            time.sleep(0.02)

        self.Stop()

    def Dritto(self, velocita=40, durata=2.0):
        _, _, heading_ref = self.GetGyro()
        heading_ref = normalize_angle(heading_ref)

        start = time.time()
        self.pid_integrale = 0
        self.pid_errore_prec = 0
        last_time = time.time()

        while time.time() - start < durata:
            _, _, heading = self.GetGyro()
            heading = normalize_angle(heading)
            heading = self.filtro_heading(heading)

            errore = angle_difference(heading_ref, heading)
            heading_ref += errore * 0.01
            heading_ref = normalize_angle(heading_ref)

            now = time.time()
            dt = now - last_time
            last_time = now

            correzione = self._pid(errore, dt)
            correzione = max(-100, min(100, correzione))

            if velocita < 0:
                correzione = -correzione

            self.Sterzo(velocita, correzione)
            time.sleep(0.02)

        self.Stop()

    # ---------------------------------------------------------
    #   BRACCIO E PINZA
    # ---------------------------------------------------------
    def Braccio(self, angolo):
        self._set_servo_angle(self.servo_braccio, angolo)

    def Pinza(self, angolo):
        self._set_servo_angle(self.servo_pinza, angolo)

    # ---------------------------------------------------------
    #   STOP PULITO
    # ---------------------------------------------------------
    def StopLetture(self):
        print("Chiusura Robot...")
        self.running = False
        time.sleep(0.2)
        try:
            if self.arduino:
                self.arduino.close()
        except:
            pass
        self.stop_motors()
        print("Robot fermato correttamente.")
