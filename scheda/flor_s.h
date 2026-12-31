// Codifica e lettura dei codici Nice Flor-S (52 bit) e O-Code / "Nice One" (72 bit).
//
// Nessuna dipendenza da ESPHome: lo stesso file gira sulla scheda e nelle prove sul Mac.
// Le due tabelle arrivano come funzioni, perché sulla scheda vanno lette dalla flash.
//
// Algoritmo: progetto NiceFlor-ESPHome (TimelessNL / anael-root), Apache-2.0.
//
// Trama, dal primo bit trasmesso:
//   P0 (4)  tasto: 1, 2, 4, 8
//   P1 (4)  0xF ^ tasto ^ ripetizione
//   P2 (4)  (seriale bit 24-27) ^ k
//   P3 P4   contatore cifrato con la prima tabella (16 bit)
//   P5..P7  seriale (24 bit bassi), ogni byte ^ k
//   k = ki[contatore & 0xFF] ^ P4
// Nella versione a 72 bit seguono altri 20 bit (tasto, pressione lunga, CRC), qui ignorati.
#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

namespace flor_s {

static const int32_t CORTO = 500;
static const int32_t LUNGO = 1000;
static const int32_t SYNC = 1500;

template<typename Decode, typename Ki>
uint64_t codifica(uint32_t seriale, uint16_t contatore, uint8_t tasto, uint8_t ripetizione, Decode decode, Ki ki) {
  const uint16_t cifrato = decode(contatore);
  const uint8_t k = ki(contatore & 0xFF) ^ (cifrato & 0xFF);
  uint64_t t = tasto & 0xF;
  t = (t << 4) | ((0xF ^ tasto ^ ripetizione) & 0xF);
  t = (t << 4) | (((seriale >> 24) ^ k) & 0xF);
  t = (t << 16) | cifrato;
  t = (t << 8) | (((seriale >> 16) ^ k) & 0xFF);
  t = (t << 8) | (((seriale >> 8) ^ k) & 0xFF);
  t = (t << 8) | ((seriale ^ k) & 0xFF);
  return t;
}

// Impulsi in microsecondi: positivo = radio accesa, negativo = spenta.
// La pausa di ~16 ms tra una trama e l'altra la mette chi trasmette.
inline std::vector<int32_t> impulsi(uint64_t trama) {
  std::vector<int32_t> v;
  v.reserve(2 + 52 * 2 + 1);
  v.push_back(SYNC);
  v.push_back(-SYNC);
  for (int i = 51; i >= 0; i--) {
    const bool uno = (trama >> i) & 1;
    v.push_back(uno ? LUNGO : CORTO);
    v.push_back(uno ? -CORTO : -LUNGO);
  }
  v.push_back(SYNC);
  return v;
}

// I 20 bit in piu' dell'Era P ("Nice One", 72 bit): k (8), k basso con il segno di tasto LASCIATO (4), CRC (8).
// Il segno compare nelle ultime 4 trame di ogni pressione, breve o lunga (visto sull'Era P6 il 30/12/2026):
// cosi' il motore sa quando il tasto e' stato lasciato, e quindi quanto e' durata la pressione.
// Il controllo e' un normale CRC-8 (polinomio 0xE9, inizio 0xFF, senza riflessioni) sui 64 bit che lo precedono.
// Formato documentato dal progetto Flipper Zero; verificato il 30/12/2026 su 40 catture vere su 41.
inline uint8_t crc72(uint64_t bit64) {
  uint8_t crc = 0xFF;
  for (int i = 63; i >= 0; i--) {
    const bool resto = (crc >> 7) != ((bit64 >> i) & 1);
    crc <<= 1;
    if (resto)
      crc ^= 0xE9;
  }
  return crc;
}
inline uint32_t coda72(uint64_t trama, uint8_t ripetizione, bool lasciato) {
  const uint8_t k = ripetizione ^ (ripetizione < 4 ? 0x8F : 0x80);
  const uint32_t testa = (uint32_t) k << 4 | ((k ^ (lasciato ? 1 : 0)) & 0xF);  // 12 bit
  return testa << 8 | crc72(trama << 12 | testa);
}
static const int TRAME_FINALI = 4;
inline bool lasciato72(uint32_t coda) { return ((coda >> 8) ^ (coda >> 12)) & 1; }

inline std::vector<int32_t> impulsi72(uint64_t trama, uint32_t coda) {
  std::vector<int32_t> v = impulsi(trama);
  v.pop_back();
  v.reserve(2 + 72 * 2 + 1);
  for (int i = 19; i >= 0; i--) {
    const bool uno = (coda >> i) & 1;
    v.push_back(uno ? LUNGO : CORTO);
    v.push_back(uno ? -CORTO : -LUNGO);
  }
  v.push_back(SYNC);
  return v;
}

struct Grezza {
  uint8_t bit = 0;     // 52 o 72; 0 = nessuna trama Nice riconosciuta
  uint64_t trama = 0;  // i primi 52 bit
};

// Cerca una trama Nice in una sequenza di impulsi ricevuti, anche con disturbi attorno.
template<typename V> Grezza leggi(const V &v) {
  const size_t n = v.size();
  for (size_t i = 0; i + 1 < n; i++) {
    if (v[i] < 1250 || v[i] > 1950 || v[i + 1] > -1150 || v[i + 1] < -1850)
      continue;
    Grezza g;
    int bit = 0;
    for (size_t j = i + 2; j < n; j += 2) {
      const int32_t alto = v[j];
      if (alto >= 1250 && alto <= 1950) {  // impulso di fine trama
        if (bit == 52 || bit == 72) {
          g.bit = bit;
          return g;
        }
        break;
      }
      if (j + 1 >= n)
        break;
      const int32_t basso = -v[j + 1];
      if (alto < 200 || alto > 1300 || basso < 200 || basso > 1300 || bit >= 72)
        break;
      if (bit < 52)
        g.trama = (g.trama << 1) | (alto > basso ? 1 : 0);
      bit++;
    }
  }
  return Grezza();
}

struct Decifrata {
  bool valida = false;
  uint8_t tasto = 0;
  uint8_t ripetizione = 0;
  uint16_t contatore = 0;
  uint32_t seriale = 0;
};

// Scorre tutta la tabella (65536 valori): da usare una volta per pressione, non per trama.
template<typename Decode, typename Ki> Decifrata decifra(uint64_t trama, Decode decode, Ki ki) {
  Decifrata d;
  const uint16_t cifrato = (trama >> 24) & 0xFFFF;
  for (uint32_t c = 0; c < 65536; c++) {
    if (decode((uint16_t) c) != cifrato)
      continue;
    const uint8_t k = ki(c & 0xFF) ^ (cifrato & 0xFF);
    d.valida = true;
    d.contatore = c;
    d.tasto = (trama >> 48) & 0xF;
    d.ripetizione = (((trama >> 44) & 0xF) ^ 0xF ^ d.tasto) & 0xF;
    d.seriale = ((uint32_t) ((((trama >> 40) & 0xF) ^ k) & 0xF) << 24) |
                ((uint32_t) (((trama >> 16) & 0xFF) ^ k) << 16) | ((uint32_t) (((trama >> 8) & 0xFF) ^ k) << 8) |
                (uint32_t) ((trama & 0xFF) ^ k);
    return d;
  }
  return d;
}

}  // namespace flor_s
