#!/usr/bin/env python3
"""Bussa a U1 (il chip radio della Sonoff) usando l'FT232, e guarda se risponde.

    sudo python3 bussa_ft232.py

Manda SOLO indirizzi, mai un byte di comando: qui non esiste codice che cancelli o scriva.
Serve libusb (brew install libusb) e sudo, perche' il Mac deve lasciare libero l'FT232.

Fili:  FT232 CTS -> 3V3    FT232 TXD -> SDA    FT232 RXD -> SCL    FT232 GND -> GND
CTS e' solo un ingresso: sente quando la scheda si accende. La corrente arriva dalla micro-USB.
"""
import ctypes
import ctypes.util
import os
import sys
import time

SDA, SCL, CORRENTE = 0x01, 0x02, 0x08  # TXD, RXD, CTS dell'FT232
INGRESSI = 0x00
CAMPIONI = 3  # quante volte si ripete ogni stato: a 200 kHz fa 15 microsecondi
INDIRIZZI = (0x7C, 0x7D, 0x2D)  # dal progetto OnbrightFlasher
VUOTO = 0x50  # qui non deve rispondere nessuno


class Usb:
    """Il minimo di libusb per parlare con un FT232R."""

    def __init__(self):
        nome = next((p for p in ("/opt/homebrew/lib/libusb-1.0.dylib", "/usr/local/lib/libusb-1.0.dylib")
                     if os.path.exists(p)), None) or ctypes.util.find_library("usb-1.0")
        if not nome:
            raise SystemExit("Manca libusb. Installala con:  brew install libusb")
        self.l = ctypes.CDLL(nome)
        self.l.libusb_open_device_with_vid_pid.restype = ctypes.c_void_p
        self.l.libusb_open_device_with_vid_pid.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16]
        self.l.libusb_error_name.restype = ctypes.c_char_p
        for f in ("libusb_set_auto_detach_kernel_driver", "libusb_claim_interface", "libusb_release_interface"):
            getattr(self.l, f).argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.l.libusb_close.argtypes = [ctypes.c_void_p]
        self.l.libusb_control_transfer.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint16,
                                                   ctypes.c_uint16, ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint]
        self.l.libusb_bulk_transfer.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_void_p, ctypes.c_int,
                                                ctypes.POINTER(ctypes.c_int), ctypes.c_uint]
        self._ok(self.l.libusb_init(None), "avvio di libusb")
        self.h = self.l.libusb_open_device_with_vid_pid(None, 0x0403, 0x6001)
        if not self.h:
            raise OSError("FT232 non trovato")
        self.l.libusb_set_auto_detach_kernel_driver(self.h, 1)
        try:
            self._ok(self.l.libusb_claim_interface(self.h, 0), "prendere l'FT232")
        except OSError:
            self.l.libusb_close(self.h)
            raise

    def _ok(self, r, cosa):
        if r < 0:
            raise OSError(f"{cosa}: {self.l.libusb_error_name(r).decode()}")
        return r

    def comando(self, richiesta, valore):
        self._ok(self.l.libusb_control_transfer(self.h, 0x40, richiesta, valore, 0, None, 0, 500), "comando")

    def piedini(self):
        b = (ctypes.c_uint8 * 1)()
        self._ok(self.l.libusb_control_transfer(self.h, 0xC0, 0x0C, 0, 0, b, 1, 500), "lettura piedini")
        return b[0]

    def scrivi(self, dati):
        n, b = ctypes.c_int(), (ctypes.c_uint8 * len(dati))(*dati)
        self._ok(self.l.libusb_bulk_transfer(self.h, 0x02, b, len(dati), ctypes.byref(n), 500), "invio")

    def leggi(self):
        n, b = ctypes.c_int(), (ctypes.c_uint8 * 64)()
        self._ok(self.l.libusb_bulk_transfer(self.h, 0x81, b, 64, ctypes.byref(n), 500), "lettura")
        return bytes(b[2:n.value])  # i primi due byte sono lo stato, non dati

    def chiudi(self):
        self.l.libusb_release_interface(self.h, 0)
        self.l.libusb_close(self.h)


class Fili:
    """SDA e SCL mossi con l'FT232 in modalita' bit-bang sincrona."""

    def __init__(self, usb):
        self.usb = usb
        usb.comando(0x00, 0)      # azzera
        usb.comando(0x09, 1)      # risposta entro 1 ms
        usb.comando(0x03, 240)    # 12500 baud = circa 200 mila campioni al secondo
        self.uscite(INGRESSI)
        usb.comando(0x00, 1)      # svuota le code
        usb.comando(0x00, 2)

    def uscite(self, maschera):
        self.usb.comando(0x0B, 0x04 << 8 | maschera)

    def libera(self):
        self.uscite(INGRESSI)

    def fine(self):
        self.usb.comando(0x0B, 0)  # torna un normale adattatore seriale

    def onda(self, stati):
        """Mette sui fili una serie di stati e restituisce cosa si leggeva alla fine di ciascuno."""
        dati = [s for s in stati for _ in range(CAMPIONI)]
        dati.append(dati[-1])  # la lettura e' in ritardo di un campione
        self.usb.scrivi(dati)
        letti, limite = b"", time.monotonic() + 0.3
        while len(letti) < len(dati):
            letti += self.usb.leggi()
            if time.monotonic() > limite:
                raise OSError("l'FT232 non restituisce i campioni")
        return [letti[(i + 1) * CAMPIONI] for i in range(len(stati))]

    def indirizzo(self, a):
        """START, indirizzo in scrittura, lettura della risposta, STOP. Mai altri byte."""
        stati = [SDA | SCL, SCL, 0]
        for i in range(7, -1, -1):
            bit = SDA if (a << 1) >> i & 1 else 0
            stati += [bit, bit | SCL, bit]
        stati.append(0)
        self.uscite(SDA | SCL)
        self.onda(stati)
        self.uscite(SCL)  # SDA lasciata libera: ora tocca al chip
        letti = self.onda([0, SCL, SCL, 0])
        self.uscite(SDA | SCL)
        self.onda([0, SCL, SDA | SCL])
        return not letti[2] & SDA


def bussa(fili, secondi=3.0, orologio=time.monotonic):
    """Bussa per qualche secondo. Restituisce quante prove e quante risposte per indirizzo."""
    esito = {"prove": 0, "finte": 0, "7E": 0, "quando": [], **{a: 0 for a in INDIRIZZI}}
    inizio = orologio()
    limite = inizio + secondi
    while orologio() < limite:
        esito["7E"] += fili.indirizzo(0x7E)
        for _ in range(10):
            esito["prove"] += 1
            if fili.indirizzo(0x7C):
                esito[0x7C] += 1
                esito["quando"].append(round((orologio() - inizio) * 1000))
                for a in INDIRIZZI[1:]:
                    esito[a] += fili.indirizzo(a)
                esito["finte"] += fili.indirizzo(VUOTO)
                if not esito["finte"]:  # basta 7C: anche col programmatore pubblico 7D e 2D non rispondono
                    fili.libera()
                    return esito
                break
    fili.libera()
    return esito


def giudizio(e):
    if e["finte"]:
        return "RISPOSTE FINTE: risponde anche dove non c'e' nessuno. SDA e' in corto o tenuto basso."
    if e[0x7C]:
        return "U1 RISPONDE! L'FT232 riesce a parlarci."
    return "Nessuna risposta."


def aspetta(usb, accesa, stabile=0.0):
    """Attende che la scheda sia accesa o spenta, leggendo il filo su 3V3."""
    da = None
    while True:
        if bool(usb.piedini() & CORRENTE) == accesa:
            da = da or time.monotonic()
            if time.monotonic() - da >= stabile:
                return
        else:
            da = None
        time.sleep(0.0005)


def sessione(usb, dice):
    fili = Fili(usb)
    dice("FT232 pronto. Questo programma bussa soltanto: non cancella e non scrive.")
    try:
        while True:
            if usb.piedini() & CORRENTE:
                dice("Scheda accesa. Staccale la corrente.")
                aspetta(usb, False, 0.5)
            dice("Scheda spenta. Ridalle corrente...")
            aspetta(usb, True)
            e = bussa(fili)
            dice(f"{giudizio(e)}   ({e['prove']} prove; risposte 7E={e['7E']} 7C={e[0x7C]} 7D={e[0x7D]} "
                 f"2D={e[0x2D]} finte={e['finte']})")
            if e["quando"]:
                dice("    risposta a 7C dopo " + ", ".join(f"{q} ms" for q in e["quando"][:8]) + " dall'accensione")
    finally:
        try:
            fili.fine()
        except OSError:
            pass  # gia' scollegato: non c'e' nulla da rimettere a posto


def dice(testo):
    print(time.strftime("[%H:%M:%S] ") + testo, flush=True)


def main(apri=Usb, dice=dice, pausa=1.0, sessione=sessione):
    if apri is Usb and os.geteuid() != 0:
        raise SystemExit("Va lanciato con sudo, altrimenti il Mac non cede l'FT232.")
    detto = None
    while True:
        usb = None
        try:
            usb = apri()
            detto = None
            sessione(usb, dice)
        except KeyboardInterrupt:
            dice("Fine.")
            return 0
        except OSError as e:
            if str(e) != detto:
                detto = str(e)
                dice(f"FT232 perso o assente ({e}). Controlla la sua spina USB: riprovo da solo.")
            try:
                time.sleep(pausa)
            except KeyboardInterrupt:
                return 0
        finally:
            if usb:
                usb.chiudi()


if __name__ == "__main__":
    sys.exit(main())
