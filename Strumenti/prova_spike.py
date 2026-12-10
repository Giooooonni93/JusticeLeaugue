"""Prova del canale "spike" (FIX 176, V70): il nostro robot e un hub LEGO SPIKE con Pybricks, in Bluetooth BLE.

Niente hub vero e niente Bluetooth: si sostituisce la libreria "bleak" con un hub FINTO che si comporta come Pybricks
(servizio c5f50001..., comando 0x06 = testo verso lo stdin del programma, evento 0x01 = testo stampato dal programma).
Si prova:
  1. firmware Pybricks nuovo: il robot trova l'hub per nome, si collega, fa partire il programma (comando 0x01);
     l'hub stampa "GO" -> il robot riceve GO; il robot manda DONE -> l'hub riceve 0x06 "DONE\\n";
  2. firmware Pybricks vecchio (UART Nordic): stessa cosa senza i byte dei comandi;
  3. senza la libreria bleak: il canale lo dice e gli altri non si fermano.

Uso: python3 prova_spike.py <cartella versione>      (es. ../Cingoli_V5)
"""
import asyncio
import os
import sys
import time
import types

PYB_SRV = "c5f50001-8280-46da-89f4-6d8051e4aeef"
PYB_CAR = "c5f50002-8280-46da-89f4-6d8051e4aeef"
NUS_SRV = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
NUS_RX = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"
NUS_TX = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"


class HubFinto:
    def __init__(self, nome, nuovo=True):
        self.nome, self.nuovo = nome, nuovo
        self.scritti = []                 # quello che il robot ha scritto all'hub
        self.notifica = None
        self.programma_partito = False

    def stampa(self, testo):              # l'hub fa print(testo)
        dati = (testo + "\n").encode()
        self.notifica(None, bytearray(([0x01] if self.nuovo else []) + list(dati)))


def bleak_finto(hub):
    m = types.ModuleType("bleak")

    class Dev:
        name = hub.nome
        address = "AA:BB:CC:DD:EE:FF"

    class Adv:
        local_name = hub.nome
        service_uuids = [PYB_SRV if hub.nuovo else NUS_SRV]

    class Scanner:
        @staticmethod
        async def find_device_by_filter(f, timeout=5.0):
            await asyncio.sleep(0.1)
            return Dev() if f(Dev(), Adv()) else None

        @staticmethod
        async def find_device_by_address(a, timeout=5.0):
            return Dev() if a == Dev.address else None

    class Car:
        def __init__(self, u):
            self.uuid = u

    class Srv:
        def __init__(self, u, cars):
            self.uuid, self.characteristics = u, [Car(c) for c in cars]

    class Client:
        def __init__(self, dev, timeout=10.0):
            self.is_connected = True
            self.services = ([Srv(PYB_SRV, [PYB_CAR])] if hub.nuovo else [Srv(NUS_SRV, [NUS_RX, NUS_TX])])

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            self.is_connected = False

        async def start_notify(self, car, cb):
            hub.notifica = cb

        async def write_gatt_char(self, car, dati, response=False):
            dati = bytes(dati)
            if hub.nuovo and dati == b"\x01":
                hub.programma_partito = True
                return
            hub.scritti.append((car, dati))

    m.BleakScanner, m.BleakClient = Scanner, Client
    return m


def aspetta(cond, sec=5.0):
    t0 = time.time()
    while time.time() - t0 < sec:
        if cond():
            return True
        time.sleep(0.02)
    return False


def prova(VS, nuovo):
    hub = HubFinto("JusticeHub", nuovo)
    sys.modules["bleak"] = bleak_finto(hub)
    eventi = []
    S = VS.Squadra(annuncia=eventi.append, squadra=True, squadra_modi=["spike"], squadra_spike_nome="justicehub")
    ok = aspetta(lambda: S._spike_pronto)
    print(f"   collegato: {'SI' if ok else 'NO'} ({S.stato_modi.get('spike')})"
          + (f", programma dell'hub fatto partire: {'SI' if hub.programma_partito else 'NO'}" if nuovo else ""))
    hub.stampa("go")
    print(f"   l'hub stampa 'go' -> il robot ha ricevuto GO: {'SI' if aspetta(lambda: S.ricevuto('GO')) else 'NO'}")
    S.manda("DONE")
    atteso = (PYB_CAR, b"\x06DONE\n") if nuovo else (NUS_RX, b"DONE\n")
    arrivato = aspetta(lambda: atteso in hub.scritti)
    print(f"   il robot manda DONE -> l'hub riceve {atteso[1]!r} su {atteso[0][:8]}: {'SI' if arrivato else 'NO'} {hub.scritti}")
    print("   eventi:", [e for e in eventi])
    return ok and arrivato


def main():
    cartella = os.path.abspath(sys.argv[1])
    sys.path.insert(0, cartella)
    import ViennaSquadra as VS
    print("1. SPIKE con Pybricks 3.3 e dopo (servizio Pybricks)")
    a = prova(VS, True)
    print("2. SPIKE con Pybricks più vecchio (UART Nordic)")
    b = prova(VS, False)
    print("3. senza la libreria bleak")
    sys.modules["bleak"] = None                      # import bleak -> ImportError
    S = VS.Squadra(squadra=True, squadra_modi=["spike", "udp"], squadra_porta=5077)
    time.sleep(0.5)
    print("  ", S.stato_modi)
    print("RISULTATO:", "OK" if a and b and "bleak" in S.stato_modi.get("spike", "") else "PROBLEMA")


if __name__ == "__main__":
    main()
