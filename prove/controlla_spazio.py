#!/usr/bin/env python3
"""Il programma compilato entra nella Sonoff via Wi-Fi? Serve posto per quello vecchio (intero) piu' il nuovo (compresso)."""
import gzip
import os
import sys

TOTALE = 1028096  # ricavato dai caricamenti veri del 30/12/2026: uno riuscito per 165 byte, uno rifiutato
QUI = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(QUI, "../scheda/.esphome/build/tapparella/.pioenvs/tapparella/firmware.bin"), "rb") as f:
    dati = f.read()
installato = int(sys.argv[1]) if len(sys.argv) > 1 else len(dati)
compresso = len(gzip.compress(dati, 9))
for nome, vecchio in (("sopra quello installato adesso", installato), ("gli aggiornamenti successivi", len(dati))):
    libero = TOTALE - (vecchio + 4095) // 4096 * 4096
    print(f"{nome}: servono {compresso}, liberi circa {libero}, margine {libero - compresso}")
