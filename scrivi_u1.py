#!/usr/bin/env python3
"""Sostituisce il firmware di U1 (il chip radio della Sonoff) con "passthrough", usando l'FT232.

    sudo python3 scrivi_u1.py                        # SOLO CONTROLLO: chiede a U1 lo stato, non cambia nulla
    sudo python3 scrivi_u1.py --cancella-e-scrivi    # CANCELLA PER SEMPRE il firmware di fabbrica e scrive
    sudo python3 scrivi_u1.py --continua             # dopo una cancellazione: NON cancella, scrive se U1 e' vuoto

Fili:  CTS -> 3V3    TXD -> SDA    RXD -> SCL    GND -> GND    (corrente dalla micro-USB)

Comandi dal progetto OnbrightFlasher e dalle registrazioni del programmatore ufficiale (mightymos/msm9066_capture):
02 = stato (CC o DC protetto; FC libero, EC sulla nostra dopo la cancellazione), 03 = cancella tutto, 05/06 = scrivi/leggi memoria,
08/09 = scrivi/leggi configurazione. Mentre lavora, U1 tiene basso SCL (67 ms per cancellare):
per questo alla fine di ogni messaggio SCL viene lasciato libero e si aspetta che risalga.
"""
import hashlib
import os
import sys
import time

import bussa_ft232 as b
import identifica_u1 as i
from bussa_ft232 import CORRENTE, SCL, SDA, dice

FIRMWARE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "firmware_u1", "passthrough_main_OB38S003.hex")
IMPRONTA = "a5bbf81388f02a7c839fbbd60a054704d14bbd177bb8f73c912b1ad0aa25d6b7"  # v0.4.16
MEMORIA = 8192
STATO, CANCELLA, SCRIVI, LEGGI, SCRIVI_CONF, LEGGI_CONF = 0x02, 0x03, 0x05, 0x06, 0x08, 0x09
# Stati visti: CC e FC nelle registrazioni ufficiali, DC sulla nostra Sonoff (come CC rifiuta la lettura).
PROTETTI, LIBERO = (0xCC, 0xDC), 0xFC
CONFIGURAZIONI = 64
VELOCITA = (2, 3, 4)  # campioni per stato: da 10 a 20 microsecondi
CONF_RESET, VALORE_RESET = 0x12, 0xF9  # piedino di reset usato come reset: "setfuse 18 249" del progetto


CONTROLLA, DAVVERO, CONTINUA = "", "--cancella-e-scrivi", "--continua"


class Fermo(Exception):
    """Qualcosa non torna: ci si ferma."""


def carica_hex(testo):
    """Intel HEX -> {indirizzo: byte}, controllando somme, doppioni e limiti."""
    dati, finito = {}, False
    for n, riga in enumerate(testo.split(), 1):
        if finito or riga[0] != ":":
            raise Fermo(f"firmware: riga {n} non valida")
        r = bytes.fromhex(riga[1:])
        if len(r) != r[0] + 5 or sum(r) & 0xFF:
            raise Fermo(f"firmware: riga {n} rovinata")
        base = r[1] << 8 | r[2]
        if r[3] == 1:
            finito = True
        elif r[3] == 0:
            for k, v in enumerate(r[4:-1]):
                if base + k in dati or base + k >= MEMORIA:
                    raise Fermo(f"firmware: indirizzo {base + k:04X} doppio o fuori memoria")
                dati[base + k] = v
        else:
            raise Fermo(f"firmware: riga {n} di tipo sconosciuto")
    if not finito or 0 not in dati:
        raise Fermo("firmware incompleto")
    return dati


class Fili(i.Fili):
    paziente = False  # durante l'aggancio conta la velocita', dopo conta aspettare U1
    attesa_ms = 0

    def _stop(self):
        if not self.paziente:
            return super()._stop()
        self.uscite(SDA | SCL)  # qui l'uscita vale 0: tutti e due bassi
        self.uscite(SDA)        # SCL libero: risale quando U1 ha finito
        inizio = time.monotonic()
        while not self.usb.piedini() & SCL:
            if time.monotonic() - inizio > 3:
                self.libera()
                raise Fermo("U1 tiene basso SCL da 3 secondi")
        self.attesa_ms = round((time.monotonic() - inizio) * 1000)
        self.libera()  # SDA risale con SCL alto: fine del messaggio
        self.onda([SDA | SCL])  # prepara le uscite alte, senza pilotarle

    def _tutto(self, indirizzo, dati):
        r = self.manda(indirizzo, dati)
        return len(r) == len(dati) + 1 and all(r)

    def chiedi(self, *comando):
        """Comando di lettura e byte di risposta, None se U1 rifiuta."""
        if not self._tutto(i.COMANDO, comando):
            return None
        ok, v = self.leggi(i.DATI)
        return v if ok else None

    def imposta(self, comando, v):
        return self._tutto(i.COMANDO, comando) and self._tutto(i.DATI, [v])

    def stato(self):
        """Letto 24 volte a tre velocita'. Restituisce quante volte e' uscito ogni valore."""
        normale, conta = b.CAMPIONI, {}
        try:
            for b.CAMPIONI in VELOCITA:
                for _ in range(8):
                    v = self.chiedi(STATO)
                    conta[v] = conta.get(v, 0) + 1
        finally:
            b.CAMPIONI = normale
        return conta

    def leggi_memoria(self, a):
        return self.chiedi(LEGGI, a >> 8, a & 0xFF)


def controlla(fili, dice):
    conta = fili.stato()
    dice("Stato di U1: " + ", ".join(f"{'nessuna risposta' if v is None else f'0x{v:02X}'} {n} volte"
                                     for v, n in sorted(conta.items(), key=lambda x: -x[1])))
    if len(conta) > 1:
        raise Fermo("le letture non sono tutte uguali: contatti o tempi incerti. Non ho cambiato nulla.")
    stato, = conta
    if stato not in (*PROTETTI, LIBERO):
        raise Fermo("e' uno stato che non conosco. Non ho cambiato nulla.")
    leggibile = fili.chiedi(LEGGI_CONF, 0) == i.OB38S003
    if leggibile != (stato == LIBERO):
        raise Fermo("lo stato non va d'accordo con la prova di lettura. Non ho cambiato nulla.")
    dice("U1 dialoga bene: " + ("LIBERO, gia' cancellato." if leggibile else "PROTETTO, firmware presente."))


def esamina(fili, firmware, dice):
    """Prove dirette che U1 e' cancellato: il tipo si legge e la memoria e' vuota. Non cambia nulla."""
    conta = fili.stato()
    dice("    stato: " + ", ".join(f"{'nessuna risposta' if v is None else f'0x{v:02X}'} {n} volte" for v, n in conta.items()))
    tipi = [fili.chiedi(LEGGI_CONF, 0) for _ in range(5)]
    dice("    tipo di chip: " + " ".join("rifiutato" if t is None else f"0x{t:02X}" for t in tipi))
    if set(tipi) != {i.OB38S003}:
        raise Fermo("U1 non si lascia leggere come un chip cancellato: non scrivo.")
    conf = [fili.chiedi(LEGGI_CONF, a) for a in range(CONFIGURAZIONI)]
    dice("    configurazione: " + " ".join("--" if v is None else f"{v:02X}" for v in conf))
    dice("    controllo che la memoria sia vuota...")
    punti = sorted(set(firmware) | set(range(0, MEMORIA, 64)) | {MEMORIA - 1})
    pieni = {a: v for a in punti if (v := fili.leggi_memoria(a)) != 0xFF}
    if pieni:
        esempi = " ".join(f"{a:04X}={'--' if v is None else f'{v:02X}'}" for a, v in list(pieni.items())[:16])
        raise Fermo(f"memoria non vuota in {len(pieni)} punti su {len(punti)} ({esempi}): non scrivo.")
    dice(f"    vuota in tutti i {len(punti)} punti letti: U1 e' cancellato e leggibile.")


def cancella(fili, dice):
    dice("Cancello...")
    accettato = fili._tutto(i.COMANDO, [CANCELLA])
    dice(f"    comando {'accettato' if accettato else 'RIFIUTATO'}, U1 ha lavorato per {fili.attesa_ms} ms")


def confronta(fili, firmware):
    return [a for a in sorted(firmware) if fili.leggi_memoria(a) != firmware[a]]


def scrivi(fili, firmware, dice):
    for _ in range(2):  # due volte, come il programmatore ufficiale
        fili.imposta([SCRIVI_CONF, CONF_RESET], VALORE_RESET)
    if fili.chiedi(LEGGI_CONF, CONF_RESET) != VALORE_RESET:
        raise Fermo("La configurazione non e' stata accettata. Togli corrente e rilancia.")
    dice(f"Scrivo {len(firmware)} byte...")
    mancano = sorted(firmware)
    for giro in range(3):
        for a in mancano:
            fili.imposta([SCRIVI, a >> 8, a & 0xFF], firmware[a])
        dice("Rileggo tutto per verifica...")
        mancano = confronta(fili, firmware)
        if not mancano:
            return
        dice(f"    {len(mancano)} byte diversi, li riscrivo.")
    raise Fermo(f"{len(mancano)} byte restano sbagliati. Togli corrente e rilancia: ricomincia dalla cancellazione.")


def lavora(fili, firmware, modo, dice):
    if modo != CONTINUA:
        controlla(fili, dice)
    if modo == CONTROLLA:
        dice("CONTROLLO SUPERATO. Non ho cancellato ne' scritto nulla.")
        return
    if modo == DAVVERO:
        cancella(fili, dice)
    dice("Esamino U1...")
    esamina(fili, firmware, dice)
    scrivi(fili, firmware, dice)
    dice("RIUSCITO: tutti i byte riletti sono giusti. Togli e ridai corrente alla Sonoff.")


def sessione(usb, firmware, modo):
    fili = Fili(usb)
    try:
        while True:
            if usb.piedini() & CORRENTE:
                dice("Scheda accesa. Staccale la corrente.")
                b.aspetta(usb, False, 0.5)
            dice("Scheda spenta. Ridalle corrente e NON toccare piu' i fili...")
            b.aspetta(usb, True)
            fili.paziente = False
            nota = i.aggancia(fili, "veloce")
            if nota and "risposta vera; 7E S" in nota:
                break
            fili.libera()
            dice("Aggancio non riuscito, riproviamo.")
        dice("Agganciato.")
        time.sleep(0.12)
        fili.paziente = True
        lavora(fili, firmware, modo, dice)
    finally:
        try:
            fili.libera()
            fili.fine()
        except OSError:
            pass


def main(argomenti):
    modo = argomenti[0] if len(argomenti) == 1 else CONTROLLA
    if len(argomenti) > 1 or modo not in (CONTROLLA, DAVVERO, CONTINUA):
        raise SystemExit(__doc__)
    with open(FIRMWARE, "rb") as f:
        contenuto = f.read()
    if hashlib.sha256(contenuto).hexdigest() != IMPRONTA:
        raise SystemExit("Il file del firmware non e' quello previsto: mi fermo.")
    firmware = carica_hex(contenuto.decode("ascii"))
    if os.geteuid() != 0:
        raise SystemExit("Va lanciato con sudo, altrimenti il Mac non cede l'FT232.")
    if modo == DAVVERO:
        print("ATTENZIONE: il firmware di fabbrica di U1 verra' cancellato PER SEMPRE. Non esiste una copia.")
        if input("Per continuare scrivi CANCELLA: ").strip() != "CANCELLA":
            raise SystemExit("Annullato: non ho toccato nulla.")
    elif modo == CONTINUA:
        dice("Ripresa: non cancello nulla, scrivo solo se U1 risulta vuoto.")
    else:
        dice("Solo controllo: non cancello e non scrivo.")
    usb = None
    try:
        usb = b.Usb()
        sessione(usb, firmware, modo)
        return 0
    except Fermo as e:
        dice(f"MI FERMO: {e}")
    except OSError as e:
        dice(f"Problema con l'FT232: {e}. Ricollegalo e rilancia.")
    except KeyboardInterrupt:
        dice("Interrotto.")
    finally:
        if usb:
            usb.chiudi()
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
