// Chi parla con chi: il telecomando vero ha i suoi seriali, la Sonoff i propri. La Sonoff trasmette SOLO coi propri.
// Il seriale del telecomando resta qui per due motivi: riconoscerlo quando si ascolta, e vietarsi di usarlo.
//
// Nessuna dipendenza da ESPHome: si prova sul Mac (prove/prova_seriali.cpp).
#pragma once

#include <cstdint>

namespace tende {

static const uint8_t TENDE = 4;
static const uint32_t CANALI = 6;  // seriali del telecomando: base = gruppo, poi base+1..base+6

// Forma e grandezza NON si cambiano: da qui dipende il posto in flash dei contatori della Sonoff.
struct Memoria {
  uint16_t dismessi[TENDE];
  uint16_t telecomando;  // ultimo codice sentito dal telecomando vero
  uint16_t dismesso;
};

// Nella trama entrano solo 28 bit: due seriali uguali li' per il motore sono lo stesso telecomando.
inline bool del_telecomando(uint32_t seriale, uint32_t base) { return ((seriale - base) & 0x0FFFFFFF) <= CANALI; }

// Il seriale con cui la Sonoff parla a una tenda. 0 = vietato: non trasmettere.
inline uint32_t seriale_sonoff(int tenda, uint32_t base_propria, uint32_t base_telecomando) {
  const uint32_t s = base_propria + 1 + tenda;
  return tenda < 0 || tenda >= TENDE || base_propria == 0 || del_telecomando(s, base_telecomando) ? 0 : s;
}

// Il telecomando vero ha premuto un tasto nuovo? Le ripetizioni e i codici gia' visti non contano.
// Con telecomando = 0 non lo si e' mai sentito: il primo codice vale sempre, qualunque sia.
inline bool sentito(Memoria &m, uint32_t base, uint32_t seriale, uint16_t codice) {
  if (!del_telecomando(seriale, base) || (m.telecomando && (int16_t) (uint16_t) (codice - m.telecomando) <= 0))
    return false;
  m.telecomando = codice;
  return true;
}

}  // namespace tende
