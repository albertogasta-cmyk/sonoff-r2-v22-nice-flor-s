// I messaggi tra la Sonoff e l'iHost (API locale di eWeLink CUBE), senza Node-RED.
// Dipende solo da ArduinoJson: si prova sul Mac (prove/prova_ihost.cpp).
#pragma once

#include <cstdio>
#include <cstdlib>
#include <string>
#include <ArduinoJson.h>

namespace ihost {

static const uint8_t TENDE = 4;
static const char *const RADICE = "tenda-nice-";  // l'iHost conosce le tende come tenda-nice-1..4

enum Azione : uint8_t { NIENTE, SU, STOP, GIU, POSIZIONE };

struct Comando {
  int8_t tenda = -1;  // 0..3
  Azione azione = NIENTE;
  float posizione = 0;  // 1 = tutta alzata
  std::string richiesta, versione = "2";  // si risponde con la versione usata dall'iHost
  const char *errore = nullptr;
};

// true = tenda alzata vuol dire CHIUSA: sull'iHost "apri" abbassa e "chiudi" alza. Si sceglie in tapparella.yaml.
static bool alzata_chiusa = true;
// Sulla scheda posizione 1 = tutta alzata; l'iHost usa la percentuale di chiusura. Vale nei due versi.
inline float gira(float posizione) { return alzata_chiusa ? posizione : 1 - posizione; }
inline int percentuale(float posizione) { return (int) (gira(posizione) * 100 + 0.5f); }

inline int quale(const char *id) {
  if (id == nullptr || strncmp(id, RADICE, strlen(RADICE)) != 0)
    return -1;
  const char *n = id + strlen(RADICE);
  return n[0] >= '1' && n[0] < '1' + TENDE && n[1] == 0 ? n[0] - '1' : -1;
}

// cerca(numero): quale tenda ha quel serial_number, -1 se nessuna. L'iHost a volte manda solo quello.
template<typename Cerca> Comando leggi_comando(const char *corpo, size_t lungo, Cerca cerca) {
  Comando c;
  JsonDocument d;
  if (deserializeJson(d, corpo, lungo)) {
    c.errore = "INVALID_DIRECTIVE";
    return c;
  }
  JsonObject dir = d["directive"];
  c.richiesta = dir["header"]["message_id"] | "";
  c.versione = dir["header"]["version"] | "2";
  c.tenda = quale(dir["endpoint"]["third_serial_number"]);
  const char *numero = dir["endpoint"]["serial_number"];
  if (c.tenda < 0 && dir["endpoint"]["third_serial_number"].isNull() && numero != nullptr && *numero)
    c.tenda = cerca(numero);
  if (c.tenda < 0) {
    c.errore = "NO_SUCH_ENDPOINT";
    return c;
  }
  if (std::string(dir["header"]["name"] | "") == "UpdateDeviceStates") {
    JsonObject stato = dir["payload"]["state"];
    const std::string motore = stato["motor-control"]["motorControl"] | "";
    JsonVariant p = stato["percentage"]["percentage"];
    if (motore == "open") {
      c.azione = alzata_chiusa ? GIU : SU;
    } else if (motore == "close") {
      c.azione = alzata_chiusa ? SU : GIU;
    } else if (motore == "stop") {
      c.azione = STOP;
    } else if (motore.empty() && p.is<float>() && p.as<float>() >= 0 && p.as<float>() <= 100) {
      c.posizione = gira(p.as<float>() / 100);
      c.azione = c.posizione >= 1 ? SU : c.posizione <= 0 ? GIU : POSIZIONE;
    }
  }
  if (c.azione == NIENTE)
    c.errore = "INVALID_DIRECTIVE";
  return c;
}

inline std::string testo(const JsonDocument &d) {
  std::string s;
  serializeJson(d, s);
  return s;
}

inline void testata(JsonObject evento, const char *nome, const std::string &id, const std::string &versione = "2") {
  JsonObject h = evento["header"].to<JsonObject>();
  h["name"] = nome;
  h["message_id"] = id;
  h["version"] = versione;  // CUBE 2.16 rifiuta la 1: "header.version != 2!"
}

template<typename Caso> std::string nuovo_id(Caso caso) {
  char s[37];
  const uint32_t a = caso(), b = caso(), c = caso(), d = caso();
  snprintf(s, sizeof(s), "%08x-%04x-4%03x-%04x-%04x%08x", (unsigned) a, (unsigned) (b >> 16), (unsigned) (b & 0xFFF),
           (unsigned) ((c >> 16 & 0x3FFF) | 0x8000), (unsigned) (c & 0xFFFF), (unsigned) d);
  return s;
}

inline std::string risposta(const std::string &richiesta, const std::string &versione, const char *errore) {
  JsonDocument d;
  JsonObject e = d["event"].to<JsonObject>();
  testata(e, errore ? "ErrorResponse" : "UpdateDeviceStatesResponse", richiesta, versione);
  JsonObject p = e["payload"].to<JsonObject>();
  if (errore)
    p["type"] = errore;
  return testo(d);
}

// Presenta all'iHost le tende da..a-1.
inline std::string scoperta(const std::string &id, const char *const nomi[TENDE], const std::string &indirizzo,
                            const int chiuse[TENDE], uint8_t da = 0, uint8_t a = TENDE) {
  JsonDocument d;
  JsonObject e = d["event"].to<JsonObject>();
  testata(e, "DiscoveryRequest", id);
  JsonArray lista = e["payload"]["endpoints"].to<JsonArray>();
  for (uint8_t t = da; t < a; t++) {
    JsonObject x = lista.add<JsonObject>();
    x["third_serial_number"] = RADICE + std::to_string(t + 1);
    x["name"] = nomi[t];
    x["display_category"] = "curtain";
    JsonArray c = x["capabilities"].to<JsonArray>();
    JsonObject m = c.add<JsonObject>();
    m["capability"] = "motor-control";
    m["permission"] = "1100";
    JsonObject q = c.add<JsonObject>();
    q["capability"] = "percentage";
    q["permission"] = "1100";
    JsonObject r = q["settings"]["percentageRange"].to<JsonObject>();
    r["permission"] = "01";
    r["type"] = "numeric";
    r["min"] = 0;
    r["max"] = 100;
    r["step"] = 1;
    x["state"]["motor-control"]["motorControl"] = "stop";
    x["state"]["percentage"]["percentage"] = chiuse[t];
    x["manufacturer"] = "DIY";
    x["model"] = "RF Bridge R2 - Nice";
    x["firmware_version"] = "1.0.0";
    x["service_address"] = indirizzo;
  }
  return testo(d);
}

inline std::string stato(const std::string &id, uint8_t t, const char *seriale, int chiusa) {
  JsonDocument d;
  JsonObject e = d["event"].to<JsonObject>();
  testata(e, "DeviceStatesChangeReport", id);
  e["endpoint"]["serial_number"] = seriale;
  e["endpoint"]["third_serial_number"] = RADICE + std::to_string(t + 1);
  e["payload"]["state"]["percentage"]["percentage"] = chiusa;
  return testo(d);
}

// Restituisce "" se il permesso non c'e' ancora; errore = codice dell'iHost (401 = manca la conferma).
inline std::string leggi_permesso(const std::string &corpo, int &errore) {
  JsonDocument d;
  errore = -1;
  if (deserializeJson(d, corpo))
    return "";
  errore = d["error"] | -1;
  return errore == 0 ? std::string(d["data"]["token"] | "") : std::string();
}

// Quante tende ha accettato l'iHost, con il numero che ha dato a ciascuna.
inline int leggi_seriali(const std::string &corpo, std::string seriali[TENDE]) {
  JsonDocument d;
  if (deserializeJson(d, corpo))
    return 0;
  int n = 0;
  for (JsonObject e : d["payload"]["endpoints"].as<JsonArray>()) {
    const int t = quale(e["third_serial_number"]);
    const char *s = e["serial_number"];
    if (t < 0 || s == nullptr || *s == 0 || !seriali[t].empty())
      continue;
    seriali[t] = s;
    n++;
  }
  return n;
}

// Il permesso salvato non vale piu' (o non c'e'): bisogna chiederne uno nuovo.
inline bool senza_permesso(int codice, const std::string &corpo) {
  JsonDocument d;
  if (codice == 401)
    return true;
  if (deserializeJson(d, corpo))
    return false;
  return (d["error"] | 0) == 401 || std::string(d["payload"]["type"] | "") == "AUTH_FAILURE";
}

// L'iHost risponde 200 anche quando rifiuta: l'errore e' scritto dentro.
inline bool accettato(const std::string &corpo) {
  JsonDocument d;
  if (deserializeJson(d, corpo))
    return false;
  return (d["error"] | 0) == 0 && std::string(d["header"]["name"] | "") != "ErrorResponse";
}

}  // namespace ihost
