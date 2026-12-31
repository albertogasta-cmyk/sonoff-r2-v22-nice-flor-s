// La scheda vista dal terminale (../tende.py): tutte le informazioni e tutti i comandi, senza ricompilare.
//   GET  /console                                stato completo e storico, in JSON
//   POST /console?azione=..&tenda=1..4&valore=.. un ordine
// Protetta da utente e password, come la pagina web. Va incluso DOPO ihost.h.
#pragma once

#include "esphome/components/time_based/cover/time_based_cover.h"

namespace console {

using tende::TENDE;

struct Tempi {
  uint16_t su[TENDE], giu[TENDE];  // decimi di secondo, 0 = quello scritto in tapparella.yaml
};
static Tempi tempi{};
static esphome::ESPPreferenceObject memoria;
static esphome::time_based::TimeBasedCover *corsa[TENDE];

struct Ordine {
  std::string azione;
  int tenda;
  float valore;
  int trame, bit;
};
static Ordine ordine;
static volatile bool in_attesa = false;
static uint32_t arrivato = 0;
static void (*premi)(int tenda, int tasto) = nullptr;  // lo script che trasmette

inline void prepara_memoria(uint32_t base_propria, uint32_t base_telecomando) {  // terza, dopo contatori e permesso dell'iHost: l'ordine conta
  memoria = esphome::global_preferences->make_preference<Tempi>(0x434F5253UL, true);
  if (!memoria.load(&tempi))
    tempi = Tempi{};
  tende::prepara_ultimi();  // quarta
  tende::prepara_propri(base_propria);  // quinta
  tende::base_telecomando = base_telecomando;
}

inline void applica(int t) {
  if (tempi.su[t])
    corsa[t]->set_open_duration(tempi.su[t] * 100UL);
  if (tempi.giu[t])
    corsa[t]->set_close_duration(tempi.giu[t] * 100UL);
}

// Perche' un ordine non si puo' eseguire, nullptr se va bene.
inline const char *controlla(const Ordine &o) {
  if (o.azione == "collega" || o.azione == "riavvia")
    return nullptr;
  if (o.azione == "ascolta")  // il telecomando vero, per qualche minuto; 0 = smetti
    return o.valore >= 0 && o.valore <= 60 ? nullptr : "valore deve essere da 0 a 60 minuti";
  if (o.tenda < 0 || o.tenda >= TENDE)
    return "tenda deve essere da 1 a 4";
  if (o.azione == "su" || o.azione == "giu" || o.azione == "stop")
    return tende::permesso(o.tenda) ? nullptr : tende::RIFIUTO;
  if (o.azione == "vai") {
    if (!(o.valore >= 0 && o.valore <= 100))
      return "valore deve essere da 0 (abbassata) a 100 (alzata)";
    return tende::permesso(o.tenda) ? nullptr : tende::RIFIUTO;
  }
  if (o.azione == "posizione")
    return o.valore >= 0 && o.valore <= 100 ? nullptr : "valore deve essere da 0 (abbassata) a 100 (alzata)";
  // Una pressione della Sonoff come telecomando a se', per l'abbinamento: valore = tasto (1 su, 2 stop,
  // 4 giu', altri = tasti speciali), trame = durata
  if (o.azione == "abbina") {
    if (tende::trasmette)
      return "la radio sta gia' trasmettendo";
    return o.valore >= 1 && o.valore <= 15 && o.trame >= 5 && o.trame <= 200 ? nullptr : "tasto da 1 a 15, trame da 5 a 200";
  }
  // Il motore ha confermato: da qui in poi gli si possono mandare i comandi, a partire almeno dal codice "valore"
  if (o.azione == "abbinata")
    return o.valore >= 1 && o.valore <= 65535 ? nullptr : "il codice deve essere da 1 a 65535";
  if (o.azione == "tempo_su" || o.azione == "tempo_giu")
    return o.valore >= 5 && o.valore <= 180 ? nullptr : "valore deve essere da 5 a 180 secondi";
  return "azione sconosciuta";
}

inline std::string stringa(const std::string &s) {  // tra virgolette, coi caratteri speciali protetti
  JsonDocument d;
  d.set(s);
  return ihost::testo(d);
}

inline void scrivi_stato(Print &p) {
  static const char *const MOTO[] = {"ferma", "sale", "scende"};
  p.printf("{\"acceso_ms\":%u,\"memoria\":%u,\"wifi\":%d,\"telecomando\":%u,\"ascolto\":%u", (unsigned) millis(),
           (unsigned) ESP.getFreeHeap(), (int) WiFi.RSSI(), tende::contatori.telecomando, (unsigned) tende::resta_in_ascolto());
  p.printf(",\"avviso\":%s", stringa(tende::avviso).c_str());
  p.printf(",\"ihost\":%s", stringa(ihost::situazione).c_str());
  p.printf(",\"ultimo_ihost\":%s,\"tende\":[", stringa(ihost::ultimo).c_str());
  for (int t = 0; t < TENDE; t++) {
    p.printf("%s{\"alzata\":%d,\"moto\":\"%s\",\"su\":%u,\"giu\":%u,\"ultimo_telecomando\":%u,\"ultimo_scheda\":%u,\"proprio\":%s}", t ? "," : "",
             (int) (corsa[t]->position * 100 + 0.5f), MOTO[corsa[t]->current_operation], tempi.su[t], tempi.giu[t],
             tende::ultimi.telecomando[t], tende::ultimi.scheda[t], tende::ha_il_suo(t) ? "true" : "false");
  }
  p.print("],\"catture\":[");
  for (uint32_t n = tende::quante_catture > tende::CATTURE ? tende::quante_catture - tende::CATTURE : 0, i = 0;
       n < tende::quante_catture; n++, i++) {
    const auto &c = tende::catture[n % tende::CATTURE];
    p.printf("%s{\"n\":%u,\"bit\":%u,\"trame\":%u,\"ms\":%u,\"dati\":\"%05X%08X\",\"coda\":\"%05X\",\"ultima\":\"%05X\",\"tenute\":%u,\"da\":%d}",
             i ? "," : "", (unsigned) c.numero, c.bit, c.trame, (unsigned) c.durata, (unsigned) (c.dati >> 32),
             (unsigned) c.dati, (unsigned) c.prima_coda, (unsigned) c.ultima_coda, c.tenute,
             c.prima_tenuta == 255 ? -1 : c.prima_tenuta);
  }
  p.printf("],\"quanti\":%u,\"storico\":[", (unsigned) tende::quanti);
  const uint32_t fine = tende::quanti, da = fine > tende::RICORDI ? fine - tende::RICORDI : 0;
  for (uint32_t n = da; n < fine; n++) {
    const auto &e = tende::storico[n % tende::RICORDI];
    p.printf("%s[%u,%u,%u,%u,%u,%u,%d]", n > da ? "," : "", (unsigned) n, (unsigned) e.ms, e.fatto, e.canale, e.tasto,
             e.codice, e.nota);
  }
  p.print("]}");
}

class Console : public AsyncWebHandler {
 public:
  bool canHandle(AsyncWebServerRequest *r) const override {
    return r->url() == "/console" && (r->method() == HTTP_GET || r->method() == HTTP_POST);
  }
  void handleRequest(AsyncWebServerRequest *r) override {
    if (r->method() == HTTP_GET) {
      AsyncResponseStream *p = r->beginResponseStream("application/json");
      scrivi_stato(*p);
      r->send(p);
      return;
    }
    Ordine o{r->arg("azione").c_str(), (int) r->arg("tenda").toInt() - 1, r->hasArg("valore") ? r->arg("valore").toFloat() : NAN,
             (int) r->arg("trame").toInt(), (int) r->arg("bit").toInt()};
    const char *errore = in_attesa ? "sto ancora eseguendo l'ordine di prima" : controlla(o);
    if (!errore) {
      ordine = o;
      arrivato = millis();
      in_attesa = true;
    }
    r->send(errore ? 400 : 200, "text/plain", errore ? errore : "fatto");
  }
};

inline void esegui(const Ordine &o) {
  auto *c = o.tenda >= 0 && o.tenda < TENDE ? corsa[o.tenda] : nullptr;
  if (o.azione == "collega") {
    ihost::collega();
  } else if (o.azione == "riavvia") {
    esphome::App.safe_reboot();
  } else if (o.azione == "su") {
    c->make_call().set_command_open().perform();
  } else if (o.azione == "giu") {
    c->make_call().set_command_close().perform();
  } else if (o.azione == "stop") {
    c->make_call().set_command_stop().perform();
  } else if (o.azione == "vai") {
    c->make_call().set_position(o.valore / 100).perform();
  } else if (o.azione == "abbina") {
    tende::abbina = o.trame;
    tende::abbina_bit = o.bit == 52 ? 52 : 72;
    premi(o.tenda, (int) o.valore);
  } else if (o.azione == "ascolta") {
    tende::ascolta((uint32_t) o.valore);
  } else if (o.azione == "abbinata") {
    tende::propri.attivo |= 1 << o.tenda;
    if (o.valore > tende::propri.prossimo[o.tenda])  // mai indietro: i motori scartano i codici gia' visti
      tende::propri.prossimo[o.tenda] = (uint16_t) o.valore;
    tende::salva_propri();
  } else if (o.azione == "posizione") {  // corregge la stima, non muove nulla
    c->position = o.valore / 100;
    c->publish_state();
  } else {
    (o.azione == "tempo_su" ? tempi.su : tempi.giu)[o.tenda] = (uint16_t) (o.valore * 10 + 0.5f);
    applica(o.tenda);
    if (!memoria.save(&tempi) || !esphome::global_preferences->sync())
      ESP_LOGE("console", "Tempi NON salvati in flash");
  }
}

// Il telecomando vero ha mosso una tenda: si aggiorna la stima, senza trasmettere.
inline void segui(uint8_t t, uint8_t tasto) {
  tende::muta = true;
  if (tasto == 1) {
    corsa[t]->make_call().set_command_open().perform();
  } else if (tasto == 4) {
    corsa[t]->make_call().set_command_close().perform();
  } else if (tasto == 2) {
    corsa[t]->make_call().set_command_stop().perform();
  }
  tende::muta = false;
}

inline void avvia(esphome::time_based::TimeBasedCover *const c[TENDE]) {
  for (int t = 0; t < TENDE; t++) {
    corsa[t] = c[t];
    applica(t);
  }
  tende::segui = segui;
  esphome::web_server_base::global_web_server_base->add_handler(new Console());
}

inline void giro() {
  for (int t = 0; t < TENDE; t++) {
    if (tende::da_fermare >> t & 1) {
      corsa[t]->current_operation = esphome::cover::COVER_OPERATION_IDLE;
      corsa[t]->publish_state();
    }
  }
  tende::da_fermare = 0;
  if (!in_attesa || millis() - arrivato < 250)  // prima deve partire la risposta
    return;
  const Ordine o = ordine;
  in_attesa = false;
  esegui(o);
}

}  // namespace console
