// La parte che gira sulla scheda: trasmette coi seriali della Sonoff, e solo quando c'e' un comando da mandare.
// Il telecomando vero si ascolta (attraverso U1, GPIO3) solo su richiesta e a tempo: tende.py ascolta.
// Va incluso DOPO codes.h, flor_s.h, tabelle.h, cercatore.h e seriali.h.
#pragma once

#include <Arduino.h>
#include <string>
#include "esphome/core/log.h"
#include "esphome/core/preferences.h"

namespace tende {

static const uint8_t RADIO_TX = 1, RADIO_RX = 3;  // attraverso U1 col firmware passthrough
static const uint16_t POSTI = 1024;
static const Memoria PARTENZA = {};  // telecomando mai sentito; vale solo alla prima accensione

static volatile uint16_t anello[POSTI];  // bit 15 = livello, bit 0-14 = durata
static volatile uint16_t scrivi = 0, leggi = 0;
static volatile uint32_t ultimo_us = 0;
static volatile bool perso = false, trasmette = false;  // trasmette: sentirebbe se stessa

static Memoria contatori;
static uint32_t base_telecomando = 0;
static bool in_ascolto = false;
static uint32_t fine_ascolto = 0;
static esphome::ESPPreferenceObject memoria;
static ascolto::Cercatore cerca;
static uint64_t prima = 0;
static uint8_t trame = 0;

// Le ultime pressioni sentite, per intero: servono a imitare tasti che non conosciamo ancora.
struct Cattura {
  uint64_t dati;
  uint32_t numero, prima_coda, ultima_coda, durata;
  uint8_t bit, trame, tenute;  // tenute = trame col segno di tasto lasciato
  uint8_t prima_tenuta;        // posto della prima di queste, 255 = nessuna
};
static const uint8_t CATTURE = 6;
static Cattura catture[CATTURE];
static uint32_t quante_catture = 0;
static Cattura in_corso{};
static uint32_t quando = 0, iniziata = 0;
static std::string avviso = "nessuno";

// Storico degli ultimi fatti, per il terminale: resta sulla scheda finche' e' accesa.
enum Fatto : uint8_t { SENTITO, INVIATO, RIFIUTATO, DA_IHOST };
struct Evento {
  uint32_t ms;
  uint16_t codice;
  uint8_t fatto, canale, tasto;
  int8_t nota;  // SENTITO: pressioni perse prima di questa. INVIATO: sempre NOTA_PROPRIO
};
static const uint8_t RICORDI = 48;
static Evento storico[RICORDI];
static uint32_t quanti = 0;  // eventi dall'accensione
inline void registra(uint8_t fatto, uint8_t canale, uint8_t tasto, uint16_t codice, int nota, uint32_t ms) {
  storico[quanti % RICORDI] = {ms, codice, fatto, canale, tasto, (int8_t) (nota > 100 ? 100 : nota < -100 ? -100 : nota)};
  quanti++;
}

// Chiamata quando il telecomando vero muove una tenda: serve ad aggiornare la posizione stimata.
static void (*segui)(uint8_t tenda, uint8_t tasto) = nullptr;

// La Sonoff come telecomando a se': seriale e contatore suoi, uno per tenda. Un bit in "attivo" per ogni
// tenda abbinata; alle altre non si trasmette nulla, salvo le pressioni dell'abbinamento.
struct Propri {
  uint16_t prossimo[TENDE];
  uint16_t attivo;
};
static Propri propri = {{1, 1, 1, 1}, 0};
static esphome::ESPPreferenceObject memoria_propri;
static uint32_t base_propria = 0, seriale_in_uso = 0;
static const uint8_t NORMALE = 6;  // trame per pressione, circa 128 ms l'una: come una pressione breve dell'Era P6
static uint8_t formato = 72;  // 72 = come l'Era P6
static uint8_t abbina_bit = 72;
static uint8_t ripetizioni = NORMALE;
static uint8_t abbina = 0;  // trame della prossima pressione di abbinamento, 0 = pressione normale
static const int NOTA_PROPRIO = 100;
inline bool ha_il_suo(int tenda) { return propri.attivo >> tenda & 1; }
inline void prepara_propri(uint32_t base) {
  base_propria = base;
  memoria_propri = esphome::global_preferences->make_preference<Propri>(0x50524F50UL, true);
  if (!memoria_propri.load(&propri))
    propri = Propri{{1, 1, 1, 1}, 0};
}
inline void salva_propri() {
  if (!memoria_propri.save(&propri) || !esphome::global_preferences->sync())
    ESP_LOGE("tende", "Contatori propri NON salvati in flash");
}
// Si puo' comandare questa tenda? Dipende solo dall'abbinamento, quindi chi puo' farla partire puo' anche fermarla.
static const char *const RIFIUTO = "tenda non abbinata alla Sonoff";
inline bool permesso(int tenda) { return ha_il_suo(tenda) && seriale_sonoff(tenda, base_propria, base_telecomando); }

static uint8_t da_fermare = 0;  // un bit per tenda: comando rifiutato, la stima non deve muoversi
static bool muta = false;  // mentre si segue il telecomando, le azioni delle tende non trasmettono

static void IRAM_ATTR fronte() {
  const uint32_t ora = micros();
  uint32_t us = ora - ultimo_us;
  ultimo_us = ora;
  if (trasmette)
    return;
  const uint16_t dopo = (scrivi + 1) % POSTI;
  if (dopo == leggi) {
    perso = true;
    return;
  }
  if (us > 0x7FFF)
    us = 0x7FFF;
  anello[scrivi] = us | (GPI & (1 << RADIO_RX) ? 0 : 0x8000);  // il livello e' quello PRIMA del fronte
  scrivi = dopo;
}

// Ultimo codice passato per ogni tenda, distinto per chi l'ha mandato. 0 = non ancora visto.
struct Ultimi {
  uint16_t telecomando[TENDE], scheda[TENDE];
};
static Ultimi ultimi{};
static esphome::ESPPreferenceObject memoria_ultimi;
inline void prepara_ultimi() {
  memoria_ultimi = esphome::global_preferences->make_preference<Ultimi>(0x554C5449UL, true);
  if (!memoria_ultimi.load(&ultimi))
    ultimi = Ultimi{};
}

inline void salva() {
  memoria_ultimi.save(&ultimi);
  if (!memoria.save(&contatori) || !esphome::global_preferences->sync())
    ESP_LOGE("tende", "Contatori NON salvati in flash");
}

// Priorita' 1000. U1 accende la radio finche' GPIO1 e' alto, e a riposo la seriale lo tiene alto:
// va messo basso per prima cosa. I contatori vanno chiesti prima di ogni altro dato salvato.
inline void subito() {
  digitalWrite(RADIO_TX, LOW);
  pinMode(RADIO_TX, OUTPUT);
  digitalWrite(RADIO_TX, LOW);
  memoria = esphome::global_preferences->make_preference<Memoria>(0x54454E44UL, true);
  if (!memoria.load(&contatori))
    contatori = PARTENZA;
}

inline void svuota() {
  leggi = scrivi;
  perso = false;
  trame = 0;
  cerca.azzera();
}

// minuti = 0: smette. Cosi' il ricevitore non da' lavoro alla scheda quando non serve.
inline void ascolta(uint32_t minuti) {
  if (minuti && !in_ascolto) {
    svuota();
    pinMode(RADIO_RX, INPUT);
    attachInterrupt(digitalPinToInterrupt(RADIO_RX), fronte, CHANGE);
  } else if (!minuti && in_ascolto) {
    detachInterrupt(digitalPinToInterrupt(RADIO_RX));
    svuota();
  }
  in_ascolto = minuti > 0;
  fine_ascolto = millis() + minuti * 60000UL;
}
inline uint32_t resta_in_ascolto() {  // secondi
  const int32_t ms = fine_ascolto - millis();
  return in_ascolto && ms > 0 ? ms / 1000 + 1 : 0;
}

inline void pressione_finita() {
  if (trame > 0) {
    in_corso.trame = trame;
    in_corso.numero = quante_catture;
    in_corso.durata = quando - iniziata;
    catture[quante_catture++ % CATTURE] = in_corso;
  }
  if (trame >= 2) {  // una trama sola puo' essere un disturbo
    const auto d = flor_s::decifra(prima, nice::tab_decode, nice::tab_ki);
    const uint32_t canale = d.seriale - base_telecomando;
    const bool tenda = d.valida && canale >= 1 && canale <= TENDE;
    const int perse = contatori.telecomando ? (int16_t) (uint16_t) (d.contatore - contatori.telecomando) - 1 : 0;
    if (d.valida && sentito(contatori, base_telecomando, d.seriale, d.contatore)) {
      if (tenda)
        ultimi.telecomando[canale - 1] = d.contatore;
      salva();
      registra(SENTITO, canale, d.tasto, d.contatore, perse, iniziata);
      if (tenda && segui != nullptr)
        segui(canale - 1, d.tasto);
      ESP_LOGI("tende", "Telecomando: canale %u, tasto %u, contatore %u", (unsigned) canale, d.tasto, d.contatore);
    }
  }
  trame = 0;
}

inline void giro() {
  if (!in_ascolto)
    return;
  while (leggi != scrivi) {
    const uint16_t v = anello[leggi];
    leggi = (leggi + 1) % POSTI;
    if (!cerca.impulso(v & 0x8000, v & 0x7FFF))
      continue;
    if (trame == 0) {
      prima = cerca.trama;
      iniziata = millis();
      in_corso = Cattura{};
      in_corso.dati = cerca.trama;
      in_corso.bit = cerca.bit;
      in_corso.prima_coda = cerca.coda;
      in_corso.prima_tenuta = 255;
    }
    if (cerca.bit == 72) {
      in_corso.ultima_coda = cerca.coda;
      if (flor_s::lasciato72(cerca.coda)) {
        if (in_corso.tenute < 255)
          in_corso.tenute++;
        if (in_corso.prima_tenuta == 255)
          in_corso.prima_tenuta = trame;
      }
    }
    if (trame < 255)
      trame++;
    quando = millis();
  }
  if (perso) {
    perso = false;
    cerca.azzera();
  }
  if (trame > 0 && millis() - quando > 400)
    pressione_finita();
  if (trame == 0 && resta_in_ascolto() == 0)
    ascolta(0);
}

// Prende il codice e lo salva. false = non trasmettere.
// Il salvataggio viene PRIMA di trasmettere: un'interruzione salta un codice, ma non lo ripete mai.
inline bool prepara(int tenda, int tasto, uint16_t &codice) {
  giro();
  pressione_finita();
  const uint8_t trame_abbina = abbina;
  abbina = 0;
  seriale_in_uso = seriale_sonoff(tenda, base_propria, base_telecomando);
  if (!seriale_in_uso || !(trame_abbina || ha_il_suo(tenda))) {
    avviso = "Tenda " + std::to_string(tenda + 1) + ": " + RIFIUTO + ", comando NON inviato";
    ESP_LOGW("tende", "%s", avviso.c_str());
    if (tasto != 2)
      da_fermare |= 1 << tenda;
    registra(RIFIUTATO, tenda + 1, tasto, 0, 0, millis());
    return false;
  }
  codice = propri.prossimo[tenda]++;
  formato = trame_abbina ? abbina_bit : 72;
  ripetizioni = trame_abbina ? trame_abbina : NORMALE;
  ultimi.scheda[tenda] = codice;
  salva_propri();
  salva();
  trasmette = true;
  avviso = "nessuno";
  registra(INVIATO, tenda + 1, tasto, codice, NOTA_PROPRIO, millis());
  ESP_LOGI("tende", "Tenda %d, tasto %d, codice %u, %u trame", tenda + 1, tasto, codice, ripetizioni);
  return true;
}

// La trama numero "giro" (da 0) della pressione in corso.
inline std::vector<int32_t> trama(uint16_t codice, int tasto, uint32_t giro) {
  const uint8_t r = (giro + 1) & 0xF;
  const uint64_t t = flor_s::codifica(seriale_in_uso, codice, tasto, r, nice::tab_decode, nice::tab_ki);
  return formato == 72 ? flor_s::impulsi72(t, flor_s::coda72(t, r, giro + flor_s::TRAME_FINALI >= ripetizioni)) : flor_s::impulsi(t);
}

inline void finito() {
  svuota();
  trasmette = false;
}

}  // namespace tende
