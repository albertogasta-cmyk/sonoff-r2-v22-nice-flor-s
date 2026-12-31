#!/usr/bin/env python3
"""Si aggancia a U1 (il chip radio della Sonoff) con l'FT232 e ne LEGGE il tipo. Non cancella e non scrive.

    sudo python3 identifica_u1.py

Stessi fili di bussa_ft232.py:  CTS -> 3V3    TXD -> SDA    RXD -> SCL    GND -> GND
Sequenza presa dal progetto OnbrightFlasher: 7C, 7D, 2D, lettura da 7E; dopo 120 ms
"leggi configurazione 0" (byte 09 00), che per un OB38S003 vale 0x0A.
09 (leggi) e' l'unico comando che esiste in questo file.
"""
import sys
import time

import bussa_ft232 as b
from bussa_ft232 import CORRENTE, SCL, SDA

COMANDO, DATI = 0x7E, 0x7F
LEGGI_CONFIGURAZIONE, TIPO = 0x09, 0x00
OB38S003 = 0x0A

INIZIO, FINE = [SDA | SCL, SCL, 0], [0, SCL, SDA | SCL]


def bit(v, ultimo=0):
    stati = []
    for i in range(7, ultimo - 1, -1):
        d = SDA if v >> i & 1 else 0
        stati += [d, d | SCL, d]
    return stati + [0]


class Fili(b.Fili):
    def _byte(self, v, prima=()):
        """Manda un byte. Se l'ultimo bit e' 1 lo fa con SDA libera: appena il clock scende
        il chip puo' gia' tirarla bassa per rispondere, e i due non devono spingersi contro."""
        self.uscite(SDA | SCL)
        if v & 1:
            self.onda([*prima, *bit(v, 1)])
            self.uscite(SCL)
            self.onda([0, 0, SCL, 0])
        else:
            self.onda([*prima, *bit(v)])

    def _risposta(self):
        """Lascia SDA al chip per un colpo di clock. SDA resta libera."""
        self.uscite(SCL)
        return not self.onda([0, SCL, SCL, 0])[2] & SDA

    def _stop(self):
        self.uscite(SDA | SCL)
        self.onda(FINE)

    def manda(self, indirizzo, dati):
        """Indirizzo e dati, fermandosi al primo rifiuto. Restituisce le risposte."""
        self._byte(indirizzo << 1, INIZIO)
        risposte = [self._risposta()]
        for d in dati:
            if not risposte[-1]:
                break
            self._byte(d)
            risposte.append(self._risposta())
        self._stop()
        return risposte

    def _dati(self):
        letti = self.onda([0, SCL, SCL] * 8 + [0])
        self.onda([0, SCL, SCL, 0])  # SDA libera = "basta cosi'"
        self._stop()
        return sum(bool(letti[3 * i + 2] & SDA) << 7 - i for i in range(8))

    def leggi(self, indirizzo):
        self._byte(indirizzo << 1 | 1, INIZIO)
        return self._risposta(), self._dati()

    def _veloce(self, stati):
        """Come onda, ma 5 microsecondi per stato e senza guardare cosa torna."""
        self.usb.scrivi(stati)
        attesi, limite = len(stati), time.monotonic() + 0.3
        while attesi > 0:
            attesi -= len(self.usb.leggi())
            if time.monotonic() > limite:
                raise OSError("l'FT232 non restituisce i campioni")

    def bussa_vero(self):
        """7C: None se tace, altrimenti dice se SDA torna libera dopo la risposta.
        Una risposta vera finisce col colpo di clock; un disturbo tiene bassa SDA anche dopo."""
        self._byte(0x7C << 1, INIZIO)
        self.uscite(SCL)
        letti = self.onda([0, SCL, SCL, 0, 0])
        if letti[2] & SDA:
            self._stop()
            return None
        return bool(letti[4] & SDA)

    def veloce(self):
        """7D, 2D e lettura da 7E in un colpo solo. A 7D e 2D U1 non risponde (visto con bussa_ft232):
        SDA va lasciata ALTA in quel momento, bassa sembrerebbe la risposta di un altro chip."""
        stati = list(FINE)
        for a in (0x7D, 0x2D):
            stati += INIZIO + bit(a << 1) + [SDA, SDA | SCL, SDA] + FINE
        self.uscite(SDA | SCL)
        self._veloce(stati + INIZIO + bit(COMANDO << 1 | 1, 1))
        self.uscite(SCL)
        self.onda([0, 0, SCL, 0])  # ottavo bit: 1 = lettura
        return self._risposta(), self._dati()

    def lento(self):
        """Lo stesso, un indirizzo alla volta e con SDA davvero libera durante le risposte."""
        self._stop()
        self.indirizzo(0x7D)
        self.indirizzo(0x2D)
        return self.leggi(COMANDO)


def aggancia(fili, modo, secondi=3.0, orologio=time.monotonic):
    """Bussa dall'accensione. Alla prima risposta vera completa la sequenza una volta sola.
    Restituisce una riga di spiegazione, oppure None se U1 non ha mai risposto."""
    inizio = orologio()
    while orologio() - inizio < secondi:
        vera = fili.bussa_vero()
        if vera is None:
            continue
        ms = round((orologio() - inizio) * 1000)
        ok, v = getattr(fili, modo)()
        return (f"7C a {ms} ms, {'risposta vera' if vera else 'SDA BLOCCATA BASSA'}; "
                f"7E {'SN'[not ok]}, letto 0x{v:02X}, dopo altri {round((orologio() - inizio) * 1000) - ms} ms")
    return None


def identifica(fili, attesa=time.sleep):
    """Tre letture del tipo di chip, poi un controllo a un indirizzo dove non c'e' nessuno."""
    attesa(0.12)
    letture = [(fili.manda(COMANDO, [LEGGI_CONFIGURAZIONE, TIPO]), *fili.leggi(DATI)) for _ in range(3)]
    return letture, fili.indirizzo(b.VUOTO)


def giudizio(letture, finta):
    valori = {v for _, _, v in letture}
    if finta:
        return "RISPOSTE FINTE: SDA e' in corto o tenuto basso."
    if valori == {OB38S003}:
        return "IDENTIFICATO: U1 e' un OB38S003 (0x0A), letto tre volte uguale."
    if any(r[0] or ok for r, ok, _ in letture):
        return "U1 agganciato, ma la lettura non e' quella attesa."
    return "U1 risponde a 7C, ma rifiuta la lettura."


def sessione(usb, dice):
    fili, modi = Fili(usb), ["veloce", "lento"]
    dice("FT232 pronto. Questo programma legge soltanto: non cancella e non scrive.")
    try:
        while True:
            if usb.piedini() & CORRENTE:
                dice("Scheda accesa. Staccale la corrente.")
                b.aspetta(usb, False, 0.5)
            dice("Scheda spenta. Ridalle corrente...")
            b.aspetta(usb, True)
            modo = modi[0]
            modi.reverse()  # un'accensione per modo: basta una serie sola per confrontarli
            nota = aggancia(fili, modo)
            if nota is None:
                dice(f"[{modo}] Nessuna risposta.")
            else:
                letture, finta = identifica(fili)
                dice(f"[{modo}] {giudizio(letture, finta)}")
                dice("    " + nota)
                dice("    letture " + ", ".join(
                    f"0x{v:02X} (comando {''.join('SN'[not x] for x in r)}, dati {'SN'[not ok]})" for r, ok, v in letture))
            fili.libera()
    finally:
        try:
            fili.fine()
        except OSError:
            pass


if __name__ == "__main__":
    if len(sys.argv) > 1:
        sys.exit(__doc__)
    sys.exit(b.main(sessione=sessione))
