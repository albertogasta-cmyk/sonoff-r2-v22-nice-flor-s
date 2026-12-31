#!/bin/sh
# Scarica codes.h (circa 790 KB, Apache-2.0) dal progetto NiceFlor-ESPHome. Sono solo dati numerici.
set -eu
cd "$(dirname "$0")"
URL="https://raw.githubusercontent.com/anael-root/NiceFlor-ESPHome/main/niceflors/codes.h"
IMPRONTA="6bdeae63ef0fcb0db17032fb983344d717025f3262700301be896c1386a5b131"
curl -fsSL "$URL" -o codes.h.parziale
if [ "$(shasum -a 256 codes.h.parziale | cut -d' ' -f1)" != "$IMPRONTA" ]; then
  echo "ERRORE: il file scaricato non e' quello provato (codes.h.parziale). Mi fermo." >&2
  exit 1
fi
mv codes.h.parziale codes.h
echo "Tabelle a posto. Ora lancia: prove/esegui.sh"
