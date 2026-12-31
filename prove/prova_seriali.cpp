// La Sonoff non deve MAI trasmettere coi seriali del telecomando, qualunque cosa ci sia in secrets.yaml.
#include "../scheda/seriali.h"
#include <cstdio>
#include <random>
using namespace tende;
static int errori = 0, prove = 0;
#define VERO(x) do { prove++; if (!(x)) { errori++; printf("ERRORE riga %d: %s\n", __LINE__, #x); } } while (0)

int main() {
  const uint32_t B = 0x1000000, P = 0x5000000;  // inventati
  for (int t = 0; t < 4; t++) VERO(seriale_sonoff(t, P, B) == P + 1 + t);
  VERO(!seriale_sonoff(-1, P, B) && !seriale_sonoff(4, P, B) && !seriale_sonoff(0, 0, B));
  for (int t = 0; t < 4; t++) VERO(!seriale_sonoff(t, B, B));               // stesso seriale messo per sbaglio
  VERO(!seriale_sonoff(0, B + 0x30000000, B));                              // uguale nei 28 bit che si trasmettono
  VERO(!seriale_sonoff(3, B - 4, B) && seriale_sonoff(0, B - 4, B) == B - 3);  // sovrapposto in parte
  std::mt19937 g(1); bool mai = true;
  for (int i = 0; i < 2000000; i++) {
    const uint32_t b = g() & 0x0FFFFFFF, p = i % 2 ? b + (int) (g() % 40) - 20 : g();
    const uint32_t s = seriale_sonoff(g() % 4, p, b);
    if (s) for (uint32_t c = 0; c <= 6; c++) mai &= (s & 0x0FFFFFFF) != ((b + c) & 0x0FFFFFFF);
  }
  VERO(mai);
  Memoria m{{1, 2, 3, 4}, 5231, 0}; VERO(sizeof(m) == 12);
  VERO(sentito(m, B, B + 1, 5232) && !sentito(m, B, B + 1, 5232) && !sentito(m, B, B + 7, 6000) && !sentito(m, B, P + 1, 6000));
  VERO(sentito(m, B, B, 5240) && m.telecomando == 5240);
  m.telecomando = 0; VERO(sentito(m, B, B + 1, 50000) && !sentito(m, B, B + 1, 49999));  // mai sentito prima
  m.telecomando = 65535; VERO(sentito(m, B, B + 6, 0));                     // giro del contatore
  printf("seriali: %d controlli, %d errori\n", prove, errori);
  return errori != 0;
}
