// Trame a 72 bit: esempi pubblici di Flipper Zero, e giro completo attraverso il lettore della scheda.
#include "../scheda/flor_s.h"
#include "../scheda/cercatore.h"
#include <cstdio>
#include <random>
static int errori = 0, prove = 0;
#define VERO(x) do { prove++; if (!(x)) { errori++; printf("ERRORE riga %d: %s\n", __LINE__, #x); } } while (0)
int main() {
  VERO(flor_s::coda72(0x1724A7D9A522FULL, 9, false) == 0x899D6);
  VERO(flor_s::coda72(0x1424A7D9A522FULL, 10, true) == 0x8AB03);
  VERO(!flor_s::lasciato72(0x899D6) && flor_s::lasciato72(0x8AB03));
  std::mt19937_64 g(1);
  for (int n = 0; n < 2000; n++) {
    const uint64_t t = g() & 0xFFFFFFFFFFFFFULL; const uint8_t r = g() & 15; const bool h = g() & 1;
    const uint32_t c = flor_s::coda72(t, r, h);
    auto v = flor_s::impulsi72(t, c);
    ascolto::Cercatore l; bool letta = false; l.impulso(false, 16000);
    for (int x : v) letta |= l.impulso(x > 0, x > 0 ? x : -x);
    letta |= l.impulso(false, 16000); letta |= l.impulso(true, 500);
    if (v.size() != 147 || !letta || l.bit != 72 || l.trama != t || l.coda != c || flor_s::lasciato72(c) != h) { VERO(false); break; }
  }
  VERO(true);
  printf("72 bit: %d controlli, %d errori\n", prove, errori);
  return errori != 0;
}
