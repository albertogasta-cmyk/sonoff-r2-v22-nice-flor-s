// Cerca trame Nice in un flusso continuo di impulsi, anche immerse nel rumore.
// Il ricevitore della Sonoff produce rumore senza sosta: non si puo' aspettare un silenzio
// per capire dove inizia una trama. Nessuna dipendenza da ESPHome: si prova sul Mac.
#pragma once

#include <cstdint>

namespace ascolto {

class Cercatore {
 public:
  uint8_t bit = 0;     // 52 o 72, valido quando impulso() restituisce true
  uint64_t trama = 0;  // primi 52 bit
  uint32_t coda = 0;   // gli altri 20, se ci sono
  uint8_t migliore = 0;  // bit letti nel tentativo non riuscito piu' lungo (diagnosi)

  // Un impulso: livello prima del fronte e durata in microsecondi.
  // I disturbi sotto i 120 us vengono riassorbiti nell'impulso in corso.
  bool impulso(bool alto, uint32_t us) {
    if (us < 120) {
      this->briciole_ += us;
      return false;
    }
    if (alto == this->alto_) {
      this->durata_ += this->briciole_ + us;
      this->briciole_ = 0;
      return false;
    }
    const bool trovata = this->passo_(this->alto_, this->durata_);
    this->alto_ = alto;
    this->durata_ = us + this->briciole_;
    this->briciole_ = 0;
    return trovata;
  }

  void azzera() {
    this->stato_ = CERCA;
    this->durata_ = this->briciole_ = 0;
  }

 protected:
  enum Stato : uint8_t { CERCA, SYNC_BASSO, BIT_ALTO, BIT_BASSO };

  static bool sync(uint32_t us) { return us >= 1250 && us <= 1950; }

  bool passo_(bool alto, uint32_t us) {
    switch (this->stato_) {
      case CERCA:
        break;
      case SYNC_BASSO:
        if (!alto && us >= 1150 && us <= 1850) {
          this->stato_ = BIT_ALTO;
          this->n_ = 0;
          this->t_ = 0;
          this->c_ = 0;
          return false;
        }
        break;
      case BIT_ALTO:
        if (sync(us) && (this->n_ == 52 || this->n_ == 72)) {
          this->bit = this->n_;
          this->trama = this->t_;
          this->coda = this->c_;
          this->stato_ = SYNC_BASSO;  // se segue subito un'altra trama, questo e' il suo sync
          return true;
        }
        if (us >= 200 && us <= 1249 && this->n_ < 72) {
          this->su_ = us;
          this->stato_ = BIT_BASSO;
          return false;
        }
        this->fallita_();
        break;
      case BIT_BASSO:
        if (us >= 200 && us <= 1300) {
          const uint32_t uno = this->su_ > us ? 1 : 0;
          if (this->n_ < 52) {
            this->t_ = (this->t_ << 1) | uno;
          } else {
            this->c_ = (this->c_ << 1) | uno;
          }
          this->n_++;
          this->stato_ = BIT_ALTO;
          return false;
        }
        this->fallita_();
        break;
    }
    // Il primo impulso puo' essere allungato dal rumore che lo precede: conta solo il minimo.
    this->stato_ = alto && us >= 1250 ? SYNC_BASSO : CERCA;
    return false;
  }

  void fallita_() {
    if (this->n_ > this->migliore)
      this->migliore = this->n_;
  }

  Stato stato_{CERCA};
  bool alto_{false};
  uint32_t durata_{0}, briciole_{0}, su_{0};
  uint64_t t_{0};
  uint32_t c_{0};
  uint8_t n_{0};
};

}  // namespace ascolto
