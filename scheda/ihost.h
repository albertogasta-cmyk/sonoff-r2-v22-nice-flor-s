// Collegamento diretto con l'iHost: riceve i comandi e gli comunica lo stato delle tende. Niente Node-RED.
// Va incluso DOPO tende.h e ihost_messaggi.h.
#pragma once

#include <ESP8266WiFi.h>
#include "esphome/core/log.h"
#include "esphome/core/preferences.h"
#include "esphome/components/cover/cover.h"
#include "esphome/components/http_request/http_request.h"
#include "esphome/components/web_server_base/web_server_base.h"

namespace ihost {

static const char *const LOG = "ihost";
static const size_t MASSIMO_CORPO = 2048;

struct Accesso {
  char permesso[72];
  char seriale[TENDE][44];
};

static Accesso accesso{};
static esphome::ESPPreferenceObject memoria;
static esphome::cover::Cover *tenda[TENDE];
static const char *nomi[TENDE];
static esphome::http_request::HttpRequestComponent *rete;
static std::string radice, percorso, situazione = "non collegato";

static Comando coda[8];
static volatile uint8_t entra = 0, esce = 0;
static int detto[TENDE] = {-1, -1, -1, -1};  // ultima percentuale accettata dall'iHost
static uint32_t prossimo = 0, arrivo = 0;
static std::string ultimo = "nessuno";

inline uint32_t caso() { return esphome::random_uint32(); }

// Riceve i comandi dell'iHost. L'indirizzo contiene una chiave segreta al posto della password,
// che l'iHost non sa mandare. Gira fuori dal ciclo principale: controlla, mette in coda e risponde subito.
class Porta : public AsyncWebHandler {
 public:
  bool canHandle(AsyncWebServerRequest *r) const override { return r->method() == HTTP_POST && r->url() == percorso.c_str(); }
  bool isRequestHandlerTrivial() const override { return false; }
  void handleBody(AsyncWebServerRequest *r, uint8_t *dati, size_t n, size_t da, size_t totale) override {
    // totale = 0 quando l'iHost manda il corpo a pezzi senza dirne prima la lunghezza
    const size_t spazio = totale ? totale : MASSIMO_CORPO;
    if (spazio > MASSIMO_CORPO || da + n > spazio)
      return;
    if (da == 0 && r->_tempObject == nullptr)
      r->_tempObject = calloc(spazio + 1, 1);  // la libera il server
    if (r->_tempObject != nullptr)
      memcpy((char *) r->_tempObject + da, dati, n);
  }
  void handleRequest(AsyncWebServerRequest *r) override {
    const char *corpo = r->_tempObject ? (const char *) r->_tempObject : "";
    Comando c = leggi_comando(corpo, strlen(corpo), [](const char *numero) {
      for (uint8_t t = 0; t < TENDE; t++) {
        if (strcmp(numero, accesso.seriale[t]) == 0)
          return (int) t;
      }
      return -1;
    });
    const uint8_t dopo = (entra + 1) % 8;
    // Meglio un rifiuto che far credere all'iHost che la tenda si sia mossa.
    const char *perche = c.errore;
    if (!c.errore && (dopo == esce || !tende::permesso(c.tenda))) {
      c.errore = "ENDPOINT_UNREACHABLE";
      perche = dopo == esce ? "troppi comandi insieme" : tende::RIFIUTO;
    }
    static const char *const AZIONI[] = {"?", "su", "stop", "giu", "posizione"};
    tende::registra(tende::DA_IHOST, c.tenda + 1, c.azione, 0, perche ? -1 : 0, millis());
    ultimo = "Tenda " + std::to_string(c.tenda + 1) + " " + AZIONI[c.azione] + ": " + (perche ? perche : "accettato");
    if (perche && perche != tende::RIFIUTO)
      ultimo += " <- " + std::string(corpo).substr(0, 180);
    const std::string testo = risposta(c.richiesta, c.versione, c.errore);
    if (!c.errore) {
      coda[entra] = c;
      entra = dopo;
      arrivo = millis();
    }
    r->send(200, "application/json", testo.c_str());
  }
};

inline void prepara_memoria() {  // subito dopo i contatori: il posto in flash dipende dall'ordine
  memoria = esphome::global_preferences->make_preference<Accesso>(0x49484F53UL, true);
  if (!memoria.load(&accesso))
    accesso = Accesso{};
}

inline void avvia(esphome::http_request::HttpRequestComponent *r, const char *indirizzo, const char *chiave) {
  rete = r;
  radice = std::string(indirizzo) + "/open-api/v2/rest";
  percorso = std::string("/tende/") + chiave;
  if (accesso.permesso[0])
    situazione = "collegato, in attesa";
  esphome::web_server_base::global_web_server_base->add_handler_without_auth(new Porta());
}

// Restituisce il codice HTTP (negativo se l'iHost non risponde) e il testo.
inline int chiama(const std::string &dove, const std::string &corpo, std::string &testo) {
  using namespace esphome::http_request;
  std::vector<Header> h = {{"Content-Type", "application/json"}};
  if (accesso.permesso[0])
    h.push_back({"Authorization", std::string("Bearer ") + accesso.permesso});
  auto c = corpo.empty() ? rete->get(radice + dove, h) : rete->post(radice + dove, corpo, h);
  testo.clear();
  if (c == nullptr)
    return -1;
  uint8_t pezzo[256];
  uint32_t ultimo = millis();
  while (testo.size() < 4096) {
    const int n = c->read(pezzo, sizeof(pezzo));
    esphome::App.feed_wdt();
    yield();
    const auto esito = http_read_loop_result(n, ultimo, 1500, c->is_read_complete());
    if (esito == HttpReadLoopResult::RETRY)
      continue;
    if (esito != HttpReadLoopResult::DATA)
      break;
    testo.append((const char *) pezzo, n);
  }
  const int codice = c->status_code;
  c->end();
  return codice;
}

inline bool copia(char *dove, size_t spazio, const std::string &s) {
  if (s.empty() || s.size() >= spazio)
    return false;
  strcpy(dove, s.c_str());
  return true;
}

// Presenta le tende una alla volta. false = il permesso salvato non vale.
inline bool presenta() {
  int chiuse[TENDE], n = 0;
  for (uint8_t t = 0; t < TENDE; t++)
    chiuse[t] = percentuale(tenda[t]->position);
  const std::string indirizzo = std::string("http://") + WiFi.localIP().toString().c_str() + percorso;
  std::string motivo;
  for (uint8_t t = 0; t < TENDE; t++) {
    std::string testo, seriali[TENDE];
    const int codice = chiama("/thirdparty/event", scoperta(nuovo_id(caso), nomi, indirizzo, chiuse, t, t + 1), testo);
    if (senza_permesso(codice, testo))
      return false;
    leggi_seriali(testo, seriali);
    if (copia(accesso.seriale[t], sizeof(accesso.seriale[t]), seriali[t])) {
      detto[t] = -1;
      n++;
      continue;
    }
    ESP_LOGW(LOG, "Tenda %u, codice %d, risposta: %.300s", t + 1, codice, testo.c_str());
    motivo = seriali[t].empty() ? ". Risposta " + std::to_string(codice) + ": " + testo.substr(0, 170)
                                : ". Numero troppo lungo: " + std::to_string(seriali[t].size());
    if (codice < 0)
      break;  // non risponde: inutile provare le altre
  }
  if (!memoria.save(&accesso) || !esphome::global_preferences->sync())
    ESP_LOGE(LOG, "Collegamento NON salvato in flash");
  situazione = std::to_string(n) + " tende su 4 nell'iHost" + motivo;
  prossimo = millis() + 5000;  // lascia leggere l'esito prima di "collegato"
  return true;
}

// Pulsante "Collega all'iHost". Ogni conferma nella pagina dell'iHost vale per UN permesso:
// si salva appena arriva, e finche' funziona si riusa quello.
inline void collega() {
  if (accesso.permesso[0] && presenta())
    return;
  std::string testo;
  int errore;
  accesso.permesso[0] = 0;
  const int codice = chiama("/bridge/access_token?app_name=tende-nice", "", testo);
  const std::string permesso = leggi_permesso(testo, errore);
  if (permesso.empty()) {
    situazione = codice < 0        ? "l'iHost non risponde"
                 : errore == 401 ? "CONFERMA nella pagina dell'iHost, poi ripremi"
                                 : "permesso rifiutato, errore " + std::to_string(errore);
    return;
  }
  if (!copia(accesso.permesso, sizeof(accesso.permesso), permesso)) {
    situazione = "permesso troppo lungo: " + std::to_string(permesso.size()) + " caratteri";
    return;
  }
  if (!memoria.save(&accesso) || !esphome::global_preferences->sync())
    ESP_LOGE(LOG, "Permesso NON salvato in flash");
  if (!presenta())
    situazione = "l'iHost ha dato il permesso ma poi lo rifiuta";
}

inline void esegui(const Comando &c) {
  auto chiamata = tenda[c.tenda]->make_call();
  switch (c.azione) {
    case SU: chiamata.set_command_open(); break;
    case GIU: chiamata.set_command_close(); break;
    case STOP: chiamata.set_command_stop(); break;
    case POSIZIONE: chiamata.set_position(c.posizione); break;
    default: return;
  }
  chiamata.perform();
}

// Dal ciclo principale. Una sola chiamata alla volta, mai mentre la radio lavora o una tenda si muove.
inline void giro() {
  if (esce != entra) {
    if (millis() - arrivo < 250)
      return;  // la radio blocca tutto per un secondo: prima deve partire la risposta all'iHost
    const Comando c = coda[esce];
    esce = (esce + 1) % 8;
    ESP_LOGI(LOG, "Dall'iHost: tenda %d, azione %d", c.tenda + 1, c.azione);
    esegui(c);
    prossimo = millis() + 1500;
    return;
  }
  if (!accesso.permesso[0] || (int32_t) (millis() - prossimo) < 0 || !WiFi.isConnected())
    return;
  prossimo = millis() + 1000;
  if (tende::trasmette || tende::trame > 0)
    return;
  for (auto *t : tenda) {  // un iHost lento ritarderebbe lo stop di chi si sta muovendo
    if (t->current_operation != esphome::cover::COVER_OPERATION_IDLE)
      return;
  }
  for (uint8_t t = 0; t < TENDE; t++) {
    const int adesso = percentuale(tenda[t]->position);
    if (!accesso.seriale[t][0] || adesso == detto[t])
      continue;
    std::string testo;
    const int codice = chiama("/thirdparty/event", stato(nuovo_id(caso), t, accesso.seriale[t], adesso), testo);
    if (codice >= 200 && codice < 300 && accettato(testo)) {
      detto[t] = adesso;
      situazione = "collegato";
    } else {
      situazione = codice < 0 ? "l'iHost non risponde" : "l'iHost ha rifiutato lo stato (" + std::to_string(codice) + ")";
      prossimo = millis() + 30000;  // non insistere
    }
    return;
  }
}

}  // namespace ihost
