// Il Cercatore trova le trame dentro un rumore continuo, senza mai un silenzio.
#include <cstdio>
#include <random>
#include <vector>
#define PROGMEM
#define pgm_read_word(p) (*(p))
#include "../scheda/codes.h"
#include "../scheda/flor_s.h"
#include "../scheda/tabelle.h"
#include "../scheda/cercatore.h"
#define VERO(c) do { if (!(c)) { printf("ERRORE riga %d: %s\n", __LINE__, #c); return 1; } } while (0)

static std::mt19937 g(7);
struct Imp { bool alto; uint32_t us; };
static std::vector<Imp> v;
static void metti(bool alto, uint32_t us) {
  if (!v.empty() && v.back().alto == alto) v.back().us += us; else v.push_back({alto, us});
}
static void rumore(uint32_t us) { bool a = g() & 1; while (us > 0) { uint32_t d = std::min<uint32_t>(us, 20 + g() % 900); metti(a, d); a = !a; us -= d; } }

int main() {
  int giuste = 0, inventate = 0, attese = 0;
  for (int giro = 0; giro < 400; giro++) {
    v.clear();
    const bool lunga = giro % 2; const uint32_t s = g() & 0xFFFFFFF; const uint16_t cont = g();
    const uint32_t coda = g() & 0xFFFFF; std::vector<uint64_t> mandate;
    rumore(20000);
    for (int r = 1; r <= 8; r++) {
      auto imp = nice::trama(s, cont, 1, r);
      mandate.push_back(flor_s::codifica(s, cont, 1, r, nice::tab_decode, nice::tab_ki)); attese++;
      if (lunga) { imp.pop_back(); for (int i = 19; i >= 0; i--) { bool u = coda >> i & 1; imp.push_back(u ? 1000 : 500); imp.push_back(u ? -500 : -1000); } imp.push_back(1500); }
      for (int x : imp) {
        uint32_t d = std::abs(x) + (int) (g() % 201) - 100;
        if (g() % 60 == 0 && d > 400) { metti(x > 0, d / 2 - 20); metti(x < 0, 40); metti(x > 0, d / 2 - 20); }  // disturbo breve
        else metti(x > 0, d);
      }
      metti(false, 1500 + g() % 1500);  // poi il ricevitore torna a fare rumore
      rumore(13000);
    }
    ascolto::Cercatore c;
    for (auto &i : v) if (c.impulso(i.alto, i.us)) {
      bool ok = false;
      for (auto m : mandate) ok |= m == c.trama;
      if (ok && c.bit == (lunga ? 72 : 52) && (!lunga || c.coda == coda)) giuste++; else inventate++;
    }
  }
  int false_ = 0; v.clear(); rumore(600u * 1000 * 1000); ascolto::Cercatore c;  // 10 minuti di solo rumore
  for (auto &i : v) false_ += c.impulso(i.alto, i.us);
  printf("cercatore: %d trame giuste su %d, %d sbagliate, %d inventate in 10 minuti di rumore\n", giuste, attese, inventate, false_);
  VERO(giuste > attese * 95 / 100); VERO(inventate == 0); VERO(false_ == 0);
  return 0;
}
