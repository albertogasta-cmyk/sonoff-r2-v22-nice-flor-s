#!/usr/bin/env python3
"""Prepara i file personali del progetto. Si puo' rilanciare: non sovrascrive mai quelli che ci sono gia'.

  config.json            indirizzo IP della scheda
  scheda/secrets.yaml    Wi-Fi, password e seriali (privato)
"""
import os
import re
import secrets
import shutil
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
FILE_SEGRETI = os.path.join(QUI, "scheda", "secrets.yaml")
FILE_CONFIG = os.path.join(QUI, "config.json")


def nuovi_segreti():
    # Nella trama entrano 28 bit: i seriali delle tende sono questo +1..+4 e devono restarci dentro.
    proprio = 0x100000 + secrets.randbelow(0x0FFFFF00 - 0x100000)
    return (
        "# Dati privati: non condividere questo file.\n"
        "# Scrivi qui il Wi-Fi di casa a 2,4 GHz (la scheda non vede il 5 GHz).\n"
        'wifi_ssid: "SCRIVI_QUI"\n'
        'wifi_password: "SCRIVI_QUI"\n'
        "\n"
        "# Generati a caso, vanno bene cosi'.\n"
        f'ota_password: "{secrets.token_hex(12)}"\n'
        'web_utente: "tapparella"\n'
        f'web_password: "{secrets.token_hex(12)}"\n'
        f'chiave_ihost: "{secrets.token_hex(16)}"\n'
        "\n"
        "# Seriale del CANALE 1 del telecomando vero, letto con ascolta_telecomando.py (per esempio 0x0ABCDEF).\n"
        "# Serve solo a riconoscerlo e a vietarsi di usarlo: la scheda non trasmette mai con questo.\n"
        'seriale_1: "SCRIVI_QUI"\n'
        "\n"
        "# Seriale della scheda come telecomando a se' (le tende sono +1..+4), scelto a caso.\n"
        "# NON cambiarlo e NON perderlo dopo l'abbinamento: andrebbero riabbinate tutte le tende.\n"
        f'seriale_proprio: "0x{proprio:07X}"\n'
    )


def leggi_segreti():
    with open(FILE_SEGRETI, encoding="utf-8") as f:
        return dict(re.findall(r'^(\w+):\s*"(.*)"\s*$', f.read(), re.M))


def main():
    if os.path.exists(FILE_CONFIG):
        print("config.json esiste gia': non lo tocco.")
    else:
        shutil.copyfile(os.path.join(QUI, "config.example.json"), FILE_CONFIG)
        print("Creato config.json: scrivici l'IP della scheda quando e' in rete.")
    if os.path.exists(FILE_SEGRETI):
        print("scheda/secrets.yaml esiste gia': non lo tocco.")
    else:
        fd = os.open(FILE_SEGRETI, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(nuovi_segreti())
        print("Creato scheda/secrets.yaml: aprilo e scrivi nome e password del Wi-Fi.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
