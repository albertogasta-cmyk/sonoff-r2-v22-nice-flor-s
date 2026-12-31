"""Calcolo dei codici Nice Flor-S in Python, con le tabelle di scheda/codes.h.

Stesso algoritmo di scheda/flor_s.h (progetto NiceFlor-ESPHome, Apache-2.0).
"""
import os
import re

TABELLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scheda", "codes.h")


class Nice:
    def __init__(self, percorso=TABELLE):
        with open(percorso, encoding="utf-8") as f:
            testo = f.read()
        self.decode = self._tabella(testo, "nice_flor_s_table_decode", 65536)
        self.ki = self._tabella(testo, "nice_flor_s_table_ki", 256)
        self.inversa = {v: i for i, v in enumerate(self.decode)}
        if len(self.inversa) != 65536:
            raise ValueError("tabella decode non valida")

    @staticmethod
    def _tabella(testo, nome, quanti):
        corpo = re.search(re.escape(nome) + r"\s*\[\d+\]\s*=\s*\{(.*?)\}", testo, re.S).group(1)
        valori = [int(x, 0) for x in re.findall(r"0x[0-9A-Fa-f]+|\d+", corpo)]
        if len(valori) != quanti:
            raise ValueError(f"{nome}: {len(valori)} valori invece di {quanti}")
        return valori

    def codifica(self, seriale, contatore, tasto, ripetizione):
        c = self.decode[contatore]
        k = self.ki[contatore & 0xFF] ^ (c & 0xFF)
        t = tasto & 0xF
        t = t << 4 | (0xF ^ tasto ^ ripetizione) & 0xF
        t = t << 4 | (seriale >> 24 ^ k) & 0xF
        t = t << 16 | c
        for spost in (16, 8, 0):
            t = t << 8 | (seriale >> spost ^ k) & 0xFF
        return t

    def decifra(self, trama):
        c = trama >> 24 & 0xFFFF
        contatore = self.inversa[c]
        k = self.ki[contatore & 0xFF] ^ (c & 0xFF)
        tasto = trama >> 48 & 0xF
        return {
            "seriale": ((trama >> 40 ^ k) & 0xF) << 24 | ((trama >> 16 ^ k) & 0xFF) << 16
            | ((trama >> 8 ^ k) & 0xFF) << 8 | (trama ^ k) & 0xFF,
            "contatore": contatore,
            "tasto": tasto,
            "ripetizione": (trama >> 44 ^ 0xF ^ tasto) & 0xF,
        }
