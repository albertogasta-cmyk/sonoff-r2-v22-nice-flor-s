#!/usr/bin/env python3
"""Ascolta la scheda Sonoff tramite l'FT232 e spiega quello che arriva.

    ~/esphome/bin/python ascolta.py                ascolto dall'accensione
    ~/esphome/bin/python ascolta.py --salva        appena la scheda e' in programmazione, salva l'originale
    ~/esphome/bin/python ascolta.py --prova-cavi   arancione e giallo uniti, senza scheda

Aspetta l'FT232, si riaggancia se viene staccato e registra tutto in ascolto.log.
Non scrive nulla verso la scheda (tranne in --prova-cavi). Si esce con Ctrl+C.
"""
import argparse
import glob
import os
import re
import subprocess
import sys
import time

import serial

VELOCITA = 74880  # quella dei messaggi di avvio dell'ESP8266/ESP8285
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ascolto.log")
ORIGINALE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "originale.bin")
GRANDEZZA = 0x100000  # 1 MB
AVVIO = re.compile(rb"boot mode:\s*\((\d+),")


def leggibile(dati):
    return "".join(chr(b) if 32 <= b < 127 else "\n" if b == 10 else "" if b == 13 else f"<{b:02X}>" for b in dati)


def spiega(dati):
    """Cosa vuol dire quello che e' arrivato, oppure None se non c'e' niente da dire."""
    m = AVVIO.search(dati)
    if m:
        # Conta solo la combinazione dei piedini GPIO15/0/2: 1 = programmazione, 3 = normale.
        modo = int(m.group(1)) & 7
        if modo == 1:
            return "programmazione", "MODALITA' PROGRAMMAZIONE ATTIVA. Lascia tutto fermo, premi Ctrl+C e lancia flash-id."
        if modo == 3:
            return "normale", "LA SCHEDA PARLA: avvio normale. Il filo giallo e il GND funzionano. Ora riprova tenendo premuto il pulsante."
        return "altro", f"La scheda parla, ma con una modalita' di avvio insolita ({m.group(1).decode()})."
    if len(dati) >= 8 and not any(dati):
        return "zeri", "Arrivano solo zeri: la linea e' tenuta bassa. Scheda spenta o filo giallo sul foro sbagliato."
    if len(dati) >= 40:
        strani = sum(not (32 <= b < 127 or b in (9, 10, 13)) for b in dati)
        if strani > len(dati) * 0.3:
            return "strani", "Arrivano dati ma illeggibili: il filo tocca. Dopo l'avvio e' normale, conta la riga 'boot mode'."
    return None


class Uscita:
    def __init__(self, percorso=LOG):
        self.f = open(percorso, "a", encoding="utf-8")
        self.a_capo = True

    def scrivi(self, testo):
        print(testo, end="", flush=True)
        self.f.write(testo)
        self.f.flush()
        if testo:
            self.a_capo = testo.endswith("\n")

    def nota(self, testo):
        self.scrivi(("" if self.a_capo else "\n") + time.strftime("[%H:%M:%S] ") + testo + "\n")


def trova_porta():
    porte = sorted(glob.glob("/dev/cu.usbserial*"))
    return porte[0] if porte else None


def apri(porta, velocita):
    s = serial.Serial()
    s.port, s.baudrate, s.timeout = porta, velocita, 0.2
    s.exclusive = True  # due programmi sulla stessa porta si ruberebbero i dati
    s.dtr = s.rts = False
    s.open()
    return s


def ascolta(s, out, fine=lambda: False, fermati_in_programmazione=False):
    """Legge finche' la porta esiste. Solleva SerialException/OSError se viene staccata.
    Ritorna True se si e' fermata perche' la scheda e' in modalita' programmazione."""
    blocco, gia_detto, ultimo, avviso = b"", None, time.monotonic(), time.monotonic()
    while not fine():
        dati = s.read(max(1, s.in_waiting))
        ora = time.monotonic()
        if not dati:
            if ora - max(ultimo, avviso) > 10:
                avviso = ora
                out.nota("ancora nulla: la linea e' muta")
            continue
        if ora - ultimo > 1.5:  # una pausa separa un'accensione dall'altra
            blocco, gia_detto = b"", None
            out.nota("arrivano dati:")
        ultimo = ora
        blocco = (blocco + dati)[-4096:]
        out.scrivi(leggibile(dati))
        esito = spiega(blocco)
        if esito and esito[0] != gia_detto and gia_detto not in ("programmazione", "normale", "altro"):
            gia_detto = esito[0]
            if fermati_in_programmazione and gia_detto == "programmazione":
                out.nota(">>> MODALITA' PROGRAMMAZIONE ATTIVA. NON MUOVERE NULLA.")
                return True
            out.nota(">>> " + esito[1])
    return False


def valido(percorso):
    """Una copia intera: 1 MB esatto e inizio di un programma ESP8266 (0xE9)."""
    try:
        with open(percorso, "rb") as f:
            return f.read(1) == b"\xe9" and os.path.getsize(percorso) == GRANDEZZA
    except OSError:
        return False


def salva_originale(porta, out, esegui=subprocess.call, destinazione=ORIGINALE):
    """Legge tutta la memoria della scheda. Non scrive nulla sulla scheda."""
    parziale = destinazione + ".parziale"
    out.nota("Leggo il firmware originale: circa 2 minuti.")
    codice = esegui([sys.executable, "-m", "esptool", "--port", porta, "--before", "no-reset", "--after", "no-reset",
                     "read-flash", "0", hex(GRANDEZZA), parziale])
    if codice == 0 and valido(parziale):
        os.chmod(parziale, 0o600)
        os.replace(parziale, destinazione)
        out.nota(">>> ORIGINALE SALVATO in " + destinazione)
        return True
    if codice == 0:
        out.nota(">>> Lettura finita ma il contenuto non convince: resta in " + parziale)
    else:
        out.nota(">>> Lettura non riuscita. Se non si e' nemmeno collegato, l'arancione non tocca il foro RX.")
    return False


def prova_cavi(s, out, fine=lambda: False, pausa=0.7):
    """Manda una scritta ogni secondo circa e dice quando l'esito cambia. Si muovono i cavetti e si guarda."""
    messaggio, prima, visto = b"PROVA-CAVI-123", None, False
    testi = {
        "ok": "CAVI A POSTO: quello che esce da TXD (arancione) torna da RXD (giallo).",
        "rovinato": "Torna qualcosa ma rovinato: contatto incerto.",
        "niente": "Non torna nulla: unisci arancione e giallo. Continuo a provare...",
    }
    while not fine():
        s.reset_input_buffer()
        s.write(messaggio)
        ricevuto, limite = b"", time.monotonic() + 0.5
        while len(ricevuto) < len(messaggio) and time.monotonic() < limite:
            ricevuto += s.read(max(1, s.in_waiting))
        esito = "ok" if ricevuto == messaggio else "rovinato" if ricevuto else "niente"
        visto = visto or esito == "ok"
        if esito != prima:
            out.nota(testi[esito])
            prima = esito
        time.sleep(pausa)
    return visto


def main():
    p = argparse.ArgumentParser(description="Ascolta la scheda Sonoff tramite l'FT232.")
    p.add_argument("--porta", help="di norma la trova da solo")
    p.add_argument("--velocita", type=int, default=VELOCITA)
    p.add_argument("--prova-cavi", action="store_true")
    p.add_argument("--salva", action="store_true")
    a = p.parse_args()
    out = Uscita()
    if a.salva and os.path.exists(ORIGINALE):
        out.nota("originale.bin esiste gia': non lo sovrascrivo.")
        return 0
    attesa_detta = False
    try:
        while True:
            porta = a.porta if a.porta and os.path.exists(a.porta) else (None if a.porta else trova_porta())
            if not porta:
                if not attesa_detta:
                    out.nota("Aspetto l'FT232: collegalo al Mac.")
                    attesa_detta = True
                time.sleep(0.3)
                continue
            attesa_detta = False
            try:
                with apri(porta, a.velocita) as s:
                    if a.prova_cavi:
                        out.nota("PROVA CAVI: connettore staccato dalla scheda. Ctrl+C per finire.")
                        prova_cavi(s, out)
                    out.nota(f"IN ASCOLTO su {porta} a {a.velocita}. Ora dai corrente alla scheda (micro-USB)"
                             + (" CON IL PULSANTE PREMUTO." if a.salva else "."))
                    pronta = ascolta(s, out, fermati_in_programmazione=a.salva)
                if pronta:
                    if salva_originale(porta, out):
                        return 0
                    out.nota("Riprovo: stacca la micro-USB e riattaccala con il pulsante premuto.")
            except (serial.SerialException, OSError) as e:
                if os.path.exists(porta):
                    out.nota(f"Non riesco a usare la porta, forse e' aperta altrove: {e}")
                    time.sleep(2)
                else:
                    out.nota("FT232 staccato.")
                time.sleep(0.5)
    except KeyboardInterrupt:
        out.nota("Fine ascolto. Tutto salvato in ascolto.log")
        return 0


if __name__ == "__main__":
    sys.exit(main())
