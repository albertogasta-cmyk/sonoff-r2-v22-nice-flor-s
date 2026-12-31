// Accesso alle tabelle pubbliche di codes.h (scarica_tabelle.sh), che sulla scheda stanno nella flash.
// Va incluso DOPO codes.h e flor_s.h (vedi tapparella.yaml).
#pragma once

#include <cstdint>
#include <vector>

namespace nice {

inline uint16_t tab_decode(uint16_t i) { return pgm_read_word(nice_flor_s_table_decode + i); }
inline uint8_t tab_ki(uint8_t i) { return nice_flor_s_table_ki[i]; }

inline std::vector<int32_t> trama(uint32_t seriale, uint16_t codice, uint8_t tasto, uint32_t ripetizione) {
  return flor_s::impulsi(flor_s::codifica(seriale, codice, tasto, ripetizione & 0xF, tab_decode, tab_ki));
}

}  // namespace nice
