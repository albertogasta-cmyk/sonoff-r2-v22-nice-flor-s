// La parte che gira sulla scheda: raccoglie i fronti che arrivano da U1 e li passa al Cercatore.
// Scrive nel log due tipi di riga, lette sul Mac da ascolta_telecomando.py:
//   NICE pin=3 bit=72 trame=11 dati=1724A7D9A522F coda=899D6
//   STATO su=35 g3=4210/1/12       (fronti/livello/bit di fila)
#pragma once

#include <Arduino.h>
#include "esphome/core/log.h"
#include "cercatore.h"

namespace ascolto {

static const uint16_t POSTI = 1024;

struct Canale {
  uint8_t pin;
  volatile uint16_t scrivi, leggi;
  volatile uint32_t fronti, persi, ultimo_us;
  volatile uint16_t anello[POSTI];  // bit 15 = livello, bit 0-14 = durata
  Cercatore cerca;
  uint32_t persi_prima, coda, quando;
  uint64_t prima;
  uint16_t trame;
  uint8_t bit;
};

// GPIO3: ricezione attraverso U1 col firmware passthrough.
static const uint8_t QUANTI = 1;
static Canale canali[QUANTI];
static const uint8_t PIEDINI[QUANTI] = {3};

static void IRAM_ATTR fronte(void *arg) {
  Canale *c = (Canale *) arg;
  const uint32_t ora = micros();
  uint32_t us = ora - c->ultimo_us;
  c->ultimo_us = ora;
  c->fronti++;
  const uint16_t dopo = (c->scrivi + 1) % POSTI;
  if (dopo == c->leggi) {
    c->persi++;
    return;
  }
  if (us > 0x7FFF)
    us = 0x7FFF;
  const bool prima_alto = !(GPI & (1 << c->pin));
  c->anello[c->scrivi] = us | (prima_alto ? 0x8000 : 0);
  c->scrivi = dopo;
}

// Col firmware passthrough U1 accende la radio finche' GPIO1 e' alto, e a riposo la seriale lo tiene
// alto: va messo basso appena possibile, altrimenti la Sonoff trasmetterebbe senza sosta.
inline void radio_spenta() {
  digitalWrite(1, LOW);
  pinMode(1, OUTPUT);
  digitalWrite(1, LOW);
}

inline void avvia() {
  for (int i = 0; i < QUANTI; i++) {
    canali[i].pin = PIEDINI[i];
    canali[i].ultimo_us = micros();
    pinMode(PIEDINI[i], INPUT);  // solo ingressi: questo programma non puo' trasmettere
    attachInterruptArg(digitalPinToInterrupt(PIEDINI[i]), fronte, &canali[i], CHANGE);
  }
}

inline void giro() {
  static uint32_t stato = 0;
  for (auto &c : canali) {
    while (c.leggi != c.scrivi) {
      const uint16_t v = c.anello[c.leggi];
      c.leggi = (c.leggi + 1) % POSTI;
      if (!c.cerca.impulso(v & 0x8000, v & 0x7FFF))
        continue;
      if (c.trame == 0) {
        c.bit = c.cerca.bit;
        c.prima = c.cerca.trama;
        c.coda = c.cerca.coda;
      }
      c.trame++;
      c.quando = millis();
    }
    if (c.persi != c.persi_prima) {
      c.persi_prima = c.persi;
      c.cerca.azzera();
    }
    if (c.trame > 0 && millis() - c.quando > 400) {  // pressione finita: una riga sola
      ESP_LOGI("nice", "NICE pin=%u bit=%u trame=%u dati=%05X%08X coda=%05X", c.pin, c.bit, c.trame,
               (unsigned) (c.prima >> 32), (unsigned) c.prima, (unsigned) c.coda);
      c.trame = 0;
    }
  }
  if (millis() - stato >= 1000) {
    stato = millis();
    char t[120];
    int n = 0;
    for (auto &c : canali) {
      n += snprintf(t + n, sizeof(t) - n, " g%u=%u/%d/%u", c.pin, (unsigned) c.fronti, digitalRead(c.pin),
                    c.cerca.migliore);
      c.fronti = 0;
      c.cerca.migliore = 0;
    }
    ESP_LOGI("nice", "STATO su=%u%s", (unsigned) (millis() / 1000), t);
  }
}

}  // namespace ascolto
