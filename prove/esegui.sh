#!/bin/sh
# Tutte le prove, senza scheda, senza radio e senza rete. Prima: scheda/scarica_tabelle.sh
set -eu
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
[ -f ../scheda/codes.h ] || { echo "Manca scheda/codes.h: lancia scheda/scarica_tabelle.sh" >&2; exit 1; }
mkdir -p costruite
prova() { # nome, opzioni del compilatore
  nome=$1; shift
  c++ -std=c++17 -O2 -Wall -Wextra "$@" "$nome.cpp" -o "costruite/$nome"
  "./costruite/$nome"
}
prova prova_seriali
prova prova_72
prova prova_codici
prova prova_cercatore
prova prova_scheda -Wno-unused-function -Ifinti_tende
python3 prova_tende.py
python3 prova_telecomando.py
python3 prova_bussa_ft232.py
python3 prova_identifica_u1.py
python3 prova_scrivi_u1.py
if python3 -c 'import serial' 2>/dev/null; then
  python3 prova_ascolto.py
else
  echo "SALTATA prova_ascolto.py: serve pyserial"
fi
JSON=$(find ../scheda/.esphome -path '*ArduinoJson/src/ArduinoJson.h' 2>/dev/null | head -1)
if [ -n "$JSON" ]; then
  prova prova_ihost -I"$(dirname "$JSON")"
else
  echo "SALTATA prova_ihost.cpp: compila prima scheda/tapparella.yaml (scarica ArduinoJson)"
fi
