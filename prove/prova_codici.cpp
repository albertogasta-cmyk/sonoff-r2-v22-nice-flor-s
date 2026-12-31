// Prove dell'algoritmo, con le tabelle vere di codes.h.
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <random>
#include <vector>
#define PROGMEM
#define pgm_read_word(p) (*(p))
#include "../scheda/codes.h"
#include "../scheda/flor_s.h"
#include "../scheda/tabelle.h"

static int errori = 0, prove = 0;
#define VERO(c) do { prove++; if (!(c)) { errori++; printf("ERRORE riga %d: %s\n", __LINE__, #c); } } while (0)

// Riferimento: nice_flor_s_encode di NiceFlor-ESPHome (TimelessNL / anael-root, Apache-2.0).
// La' i bit sono invertiti (XOR finale) e lo e' anche il significato degli impulsi.
static uint64_t riferimento(uint32_t serial, uint32_t code, uint8_t button_id, uint8_t repeat) {
  uint8_t sn[4] = {(uint8_t) serial, (uint8_t) (serial >> 8), (uint8_t) (serial >> 16), (uint8_t) (serial >> 24)};
  uint8_t e[7];
  uint32_t enccode = nice_flor_s_table_decode[code];
  uint8_t ki = nice_flor_s_table_ki[code & 0xff] ^ (enccode & 0xff);
  e[0] = button_id & 0x0f;
  e[1] = ((repeat ^ button_id ^ 0x0f) << 4) | ((sn[3] ^ ki) & 0x0f);
  e[2] = enccode >> 8; e[3] = enccode & 0xff;
  e[4] = sn[2] ^ ki; e[5] = sn[1] ^ ki; e[6] = sn[0] ^ ki;
  uint64_t r = 0;
  r |= ((uint64_t) (e[6] << 4) & 0xF0) << 0;
  r |= ((uint64_t) ((e[5] & 0x0F) << 4) | ((uint64_t) (e[6] & 0xF0) >> 4)) << 8;
  r |= ((uint64_t) ((e[4] & 0x0F) << 4) | ((uint64_t) (e[5] & 0xF0) >> 4)) << 16;
  r |= ((uint64_t) ((e[3] & 0x0F) << 4) | ((uint64_t) (e[4] & 0xF0) >> 4)) << 24;
  r |= ((uint64_t) (e[2] & 0x0F) << 4 | (uint64_t) (e[3] & 0xF0) >> 4) << 32;
  r |= ((uint64_t) (e[1] & 0x0F) << 4 | (uint64_t) (e[2] & 0xF0) >> 4) << 40;
  r |= ((uint64_t) (e[0] & 0x0F) << 4 | (uint64_t) (e[1] & 0xF0) >> 4) << 48;
  return (r ^ 0xFFFFFFFFFFFFF0) >> 4;
}

int main() {
  std::mt19937 g(1);
  static_assert(sizeof(nice_flor_s_table_decode) == 65536 * 2, "tabella decode incompleta");
  static_assert(sizeof(nice_flor_s_table_ki) == 256, "tabella ki incompleta");
  std::vector<bool> visto(65536);
  for (auto v : nice_flor_s_table_decode) visto[v] = true;
  VERO(std::count(visto.begin(), visto.end(), true) == 65536);  // ogni valore una volta sola

  // Stesso risultato del progetto originale, bit per bit e impulso per impulso.
  for (int n = 0; n < 200000; n++) {
    uint32_t s = g() & 0xFFFFFFF; uint16_t c = g(); uint8_t t = 1 << (g() % 4), r = g() & 15;
    uint64_t mio = flor_s::codifica(s, c, t, r, nice::tab_decode, nice::tab_ki);
    if (mio != ((~riferimento(s, c, t, r)) & 0xFFFFFFFFFFFFFULL)) { VERO(false); break; }
  }
  VERO(true);

  // Andata e ritorno passando dagli impulsi radio, con durate sporcate e disturbi attorno.
  for (int n = 0; n < 1000; n++) {
    uint32_t s = g() & 0xFFFFFFF; uint16_t c = g(); uint8_t t = 1 << (g() % 4), r = g() & 15;
    auto pulito = nice::trama(s, c, t, r);
    std::vector<int> v = {300, -700, 180, -2500};
    for (int x : pulito) v.push_back(x + (int) (g() % 301) - 150);
    if (n % 2) {  // versione a 72 bit: 20 bit in piu' prima dell'impulso finale
      v.pop_back();
      for (int i = 0; i < 20; i++) { bool u = g() & 1; v.push_back(u ? 1000 : 500); v.push_back(u ? -500 : -1000); }
      v.push_back(1500);
    }
    auto gr = flor_s::leggi(v);
    auto d = flor_s::decifra(gr.trama, nice::tab_decode, nice::tab_ki);
    if (!(gr.bit == (n % 2 ? 72 : 52) && d.valida && d.seriale == s && d.contatore == c && d.tasto == t && d.ripetizione == r)) { VERO(false); break; }
  }
  VERO(true);

  // Trame vere pubblicate nel sorgente di Flipper Zero: stessa pressione, ripetizioni 9 e 10.
  auto a = flor_s::decifra(0x1724A7D9A522FULL, nice::tab_decode, nice::tab_ki);
  auto b = flor_s::decifra(0x1424A7D9A522FULL, nice::tab_decode, nice::tab_ki);
  VERO(a.tasto == 1 && a.ripetizione == 9 && b.ripetizione == 10 && a.seriale == b.seriale && a.contatore == b.contatore);
  VERO(flor_s::codifica(a.seriale, a.contatore, 1, 9, nice::tab_decode, nice::tab_ki) == 0x1724A7D9A522FULL);

  // Rumore puro: mai scambiato per una trama; trama troncata: rifiutata.
  int falsi = 0;
  for (int n = 0; n < 2000; n++) {
    std::vector<int> v; for (int i = 0; i < 200; i++) v.push_back((i % 2 ? -1 : 1) * (100 + (int) (g() % 3000)));
    falsi += flor_s::leggi(v).bit != 0;
  }
  VERO(falsi == 0);
  auto tronca = nice::trama(0x123456, 5, 1, 1); tronca.resize(60);
  VERO(flor_s::leggi(tronca).bit == 0);
  VERO(flor_s::leggi(std::vector<int>{}).bit == 0);
  VERO(nice::trama(1, 1, 1, 1).size() == 107);

  printf("codici: %d controlli, %d errori\n", prove, errori);
  return errori != 0;
}
