#!/usr/bin/env python3
"""Mostra sul Mac cosa manda il telecomando Nice, sentito dalla Sonoff con ascolto.yaml.

    python3 ascolta_telecomando.py

Si esce con Ctrl+C. Le pressioni riconosciute finiscono in catture.jsonl (dati privati:
contengono l'identita' del telecomando).
"""
import base64
import http.client
import json
import os
import re
import subprocess
import sys
import time

from nice import Nice
from prepara import QUI, leggi_segreti

CATTURE = os.path.join(QUI, "catture.jsonl")
RIGA_NICE = re.compile(r"NICE pin=(\d+) bit=(\d+) trame=(\d+) dati=([0-9A-F]{13}) coda=([0-9A-F]{5})")
RIGA_STATO = re.compile(r"STATO su=(\d+) g3=(\d+)/([01])/(\d+)")


class Ascolto:
    def __init__(self, nice, scrivi=print, salva=None, suona=lambda nome: None):
        self.nice, self.scrivi, self.salva, self.suona = nice, scrivi, salva, suona
        self.avvisato, self.acceso, self.riepilogo, self.pressioni = 0, 0, 0, []
        self.ultima = (None, 0)

    def nota(self, testo):
        self.scrivi(time.strftime("[%H:%M:%S] ") + testo)

    def riga(self, testo):
        m = RIGA_NICE.search(testo)
        if m:
            return self.pressione(int(m[1]), int(m[2]), int(m[3]), int(m[4], 16), int(m[5], 16))
        m = RIGA_STATO.search(testo)
        if m:
            return self.stato(*map(int, m.groups()))

    def stato(self, acceso, fronti, _livello, bit):
        if acceso < self.acceso:
            self.nota("  la Sonoff si e' riaccesa.")
        self.acceso = acceso
        if time.monotonic() - self.riepilogo > 30:
            self.riepilogo = time.monotonic()
            self.nota(f"  dalla radio: {fronti} fronti in un secondo"
                      + ("" if fronti else " (normale se nessuno trasmette; se premi e resta 0, U1 non ha il passthrough)"))
        if bit >= 20 and time.monotonic() - self.avvisato > 3:
            self.avvisato = time.monotonic()
            self.nota(f"  sento un telecomando ma la trama e' disturbata ({bit} bit letti di fila). Riprova.")

    def pressione(self, pin, bit, trame, dati, coda):
        d = self.nice.decifra(dati)
        chi = (d["seriale"], d["contatore"])
        if self.pressioni and chi == self.ultima[0] and time.monotonic() - self.ultima[1] < 2:
            return  # la stessa pressione, spezzata in due da un disturbo
        self.ultima = (chi, time.monotonic())
        self.suona("Hero")
        self.nota(f">>> TELECOMANDO: {bit} bit, seriale 0x{d['seriale']:07X}, tasto {d['tasto']}, "
                  f"contatore {d['contatore']}, {trame} trame")
        self.pressioni.append(d)
        if self.salva:
            self.salva({"ora": time.strftime("%Y-%m-%d %H:%M:%S"), "pin": pin, "bit": bit, "trame": trame,
                        "dati": f"{dati:013X}", "coda": f"{coda:05X}", **d})
        self.giudizio()

    def giudizio(self):
        """Tre pressioni con seriale uguale e contatore che sale: i calcoli sono giusti."""
        ultime = self.pressioni[-3:]
        if len(ultime) < 3 or len({p["seriale"] for p in ultime}) > 1:
            return
        passi = [b["contatore"] - a["contatore"] & 0xFFFF for a, b in zip(ultime, ultime[1:])]
        if all(0 < p < 100 for p in passi):
            self.nota("    CONFERMATO: seriale sempre uguale e contatore che sale. I calcoli sono giusti.")


def eventi(ip, seg):
    """Righe di log in arrivo dalla pagina web della scheda."""
    c = http.client.HTTPConnection(ip, 80, timeout=45)
    chiave = base64.b64encode(f"{seg['web_utente']}:{seg['web_password']}".encode()).decode()
    c.request("GET", "/events", headers={"Authorization": "Basic " + chiave, "Accept": "text/event-stream"})
    r = c.getresponse()
    if r.status != 200:
        raise OSError(f"la scheda risponde {r.status}")
    try:
        while True:
            riga = r.readline()
            if not riga:
                raise OSError("collegamento chiuso")
            if riga.startswith(b"data:"):
                yield riga[5:].decode("utf-8", "replace").strip()
    finally:
        c.close()


def salva_su_file(voce):
    fd = os.open(CATTURE, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as f:
        f.write(json.dumps(voce) + "\n")


def suona(nome):
    subprocess.Popen(["afplay", f"/System/Library/Sounds/{nome}.aiff"], stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)


def main():
    with open(os.path.join(QUI, "config.json"), encoding="utf-8") as f:
        ip = json.load(f)["ip_scheda"]
    a = Ascolto(Nice(), lambda t: print(t, flush=True), salva_su_file, suona)
    a.nota("Prova audio: se non senti un suono, alza il volume del Mac.")
    suona("Hero")
    errore = None
    try:
        while True:
            try:
                a.nota(f"Mi collego alla Sonoff ({ip})...") if errore is None else None
                for riga in eventi(ip, leggi_segreti()):
                    if errore is not False:
                        a.nota("Collegato. In ascolto.")
                        errore = False
                    a.riga(riga)
            except (OSError, http.client.HTTPException) as e:
                if str(e) != errore:
                    errore = str(e)
                    a.nota(f"Sonoff non raggiungibile ({e}). Continuo a provare.")
                time.sleep(2)
    except KeyboardInterrupt:
        a.nota("Fine ascolto.")


if __name__ == "__main__":
    sys.exit(main())
