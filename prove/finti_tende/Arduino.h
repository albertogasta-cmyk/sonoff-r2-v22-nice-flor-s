// Scheda finta per provare tende.h sul Mac.
#pragma once
#include <cstdint>
#include <cstring>
#define IRAM_ATTR
#define PROGMEM
#define pgm_read_word(p) (*(p))
#define pgm_read_byte(p) (*(p))
#define LOW 0
#define HIGH 1
#define INPUT 0
#define OUTPUT 1
#define CHANGE 3
#define GPI (livello_rx ? 8u : 0u)
inline bool livello_rx = false;
inline uint32_t us_finti = 0;
inline void (*interrupt)() = nullptr;
inline uint32_t micros() { return us_finti; }
inline uint32_t millis() { return us_finti / 1000; }
inline void digitalWrite(int, int) {}
inline void pinMode(int, int) {}
inline int digitalPinToInterrupt(int p) { return p; }
inline void attachInterrupt(int, void (*f)(), int) { interrupt = f; }
inline void detachInterrupt(int) { interrupt = nullptr; }
