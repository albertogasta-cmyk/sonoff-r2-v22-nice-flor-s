// I messaggi per l'iHost.
#include <cstring>
#include "../scheda/ihost_messaggi.h"
using namespace ihost;
static int errori = 0, prove = 0;
static Comando leggi_comando(const char *s, size_t n) { return ihost::leggi_comando(s, n, [](const char *x) { return strcmp(x, "NUM2") ? -1 : 1; }); }
#define VERO(x) do { prove++; if (!(x)) { errori++; printf("ERRORE riga %d: %s\n", __LINE__, #x); } } while (0)
static Comando c(const std::string &stato, const char *id = "tenda-nice-3", const char *nome = "UpdateDeviceStates") {
  const std::string s = std::string("{\"directive\":{\"header\":{\"name\":\"") + nome + "\",\"message_id\":\"M1\",\"version\":\"1\"},"
      "\"endpoint\":{\"serial_number\":\"S\",\"third_serial_number\":\"" + id + "\"},\"payload\":{\"state\":" + stato + "}}}";
  return leggi_comando(s.data(), s.size());
}
int main() {
  const char *nomi[4] = {"Tenda 1", "Tenda 2", "Tenda 3", "Tenda 4"};
  const int chiuse[4] = {0, 0, 0, 0};
  auto r = c("{\"motor-control\":{\"motorControl\":\"open\"}}");
  VERO(r.tenda == 2 && r.azione == GIU && !r.errore && r.richiesta == "M1");
  VERO(c("{\"motor-control\":{\"motorControl\":\"close\"}}").azione == SU && c("{\"motor-control\":{\"motorControl\":\"stop\"}}").azione == STOP);
  r = c("{\"percentage\":{\"percentage\":30}}", "tenda-nice-1");
  VERO(r.tenda == 0 && r.azione == POSIZIONE && r.posizione > 0.299f && r.posizione < 0.301f);
  VERO(c("{\"percentage\":{\"percentage\":0}}").azione == GIU && c("{\"percentage\":{\"percentage\":100}}").azione == SU);
  for (const char *s : {"{\"percentage\":{\"percentage\":101}}", "{\"percentage\":{\"percentage\":-1}}", "{\"percentage\":{\"percentage\":\"x\"}}", "{\"motor-control\":{\"motorControl\":\"lock\"}}", "{}", "null"})
    VERO(!strcmp(c(s).errore, "INVALID_DIRECTIVE"));
  for (const char *s : {"tenda-nice-0", "tenda-nice-5", "tenda-nice-11", "tenda-nice-", "altro", ""})
    VERO(!strcmp(c("{\"motor-control\":{\"motorControl\":\"open\"}}", s).errore, "NO_SUCH_ENDPOINT"));
  VERO(c("{\"motor-control\":{\"motorControl\":\"open\"}}", "tenda-nice-1", "Altro").errore);
  VERO(leggi_comando("{rotto", 6).errore && leggi_comando("", 0).errore && leggi_comando("[]", 2).errore);
  VERO(risposta("M1", r.versione, nullptr) == "{\"event\":{\"header\":{\"name\":\"UpdateDeviceStatesResponse\",\"message_id\":\"M1\",\"version\":\"1\"},\"payload\":{}}}");
  VERO(risposta("M1", "1", "X").find("\"payload\":{\"type\":\"X\"}") != std::string::npos);
  VERO(scoperta("I", nomi, "X", chiuse).find("\"version\":\"2\"") != std::string::npos && stato("I", 0, "S", 5).find("\"version\":\"2\"") != std::string::npos);
  for (auto &x : {std::make_pair("\"serial_number\":\"NUM2\"", 1), std::make_pair("\"serial_number\":\"ALTRO\"", -1), std::make_pair("\"serial_number\":\"NUM2\",\"third_serial_number\":\"altro\"", -1), std::make_pair("\"serial_number\":\"NUM2\",\"third_serial_number\":\"tenda-nice-4\"", 3)}) {
    const std::string s = std::string("{\"directive\":{\"header\":{\"name\":\"UpdateDeviceStates\"},\"endpoint\":{") + x.first + "},\"payload\":{\"state\":{\"motor-control\":{\"motorControl\":\"open\"}}}}}";
    VERO(leggi_comando(s.data(), s.size()).tenda == x.second);
  }
  VERO(leggi_comando("{}", 2).versione == "2");
  VERO(percentuale(1) == 100 && percentuale(0) == 0 && percentuale(0.3f) == 30);
  // Tapparella normale: alzata = aperta. Tutto si rovescia, lo stop no.
  alzata_chiusa = false;
  VERO(c("{\"motor-control\":{\"motorControl\":\"open\"}}").azione == SU && c("{\"motor-control\":{\"motorControl\":\"close\"}}").azione == GIU);
  VERO(c("{\"motor-control\":{\"motorControl\":\"stop\"}}").azione == STOP);
  VERO(c("{\"percentage\":{\"percentage\":0}}").azione == SU && c("{\"percentage\":{\"percentage\":100}}").azione == GIU);
  r = c("{\"percentage\":{\"percentage\":30}}");
  VERO(r.azione == POSIZIONE && r.posizione > 0.699f && r.posizione < 0.701f);
  VERO(percentuale(1) == 0 && percentuale(0) == 100 && percentuale(0.3f) == 70);
  alzata_chiusa = true;
  int e;
  VERO(leggi_permesso("{\"error\":0,\"data\":{\"token\":\"T\"}}", e) == "T" && e == 0);
  VERO(leggi_permesso("{\"error\":401,\"data\":{}}", e).empty() && e == 401);
  VERO(leggi_permesso("<html>", e).empty() && e == -1);
  std::string s[4];
  VERO(leggi_seriali("{\"header\":{\"name\":\"Response\"},\"payload\":{\"endpoints\":[{\"serial_number\":\"B\",\"third_serial_number\":\"tenda-nice-2\"},{\"serial_number\":\"Z\",\"third_serial_number\":\"altro\"},{\"serial_number\":\"D\",\"third_serial_number\":\"tenda-nice-4\"}]}}", s) == 2 && s[1] == "B" && s[3] == "D" && s[0].empty());
  VERO(accettato("{\"header\":{\"name\":\"Response\"},\"payload\":{}}") && !accettato("{\"header\":{\"name\":\"ErrorResponse\"}}") && !accettato("{\"error\":401}") && !accettato(""));
  VERO(senza_permesso(401, "") && senza_permesso(200, "{\"error\":401}") && senza_permesso(200, "{\"header\":{\"name\":\"ErrorResponse\"},\"payload\":{\"type\":\"AUTH_FAILURE\"}}"));
  VERO(!senza_permesso(200, "{\"payload\":{\"type\":\"INVALID_PARAMETERS\"}}") && !senza_permesso(-1, "") && !senza_permesso(500, "<html>"));
  const std::string una = scoperta("ID", nomi, "X", chiuse, 2, 3);
  VERO(una.find("tenda-nice-3") != std::string::npos && una.find("tenda-nice-1") == std::string::npos && una.size() < 700);
  const std::string id = nuovo_id([] { return 0xFFFFFFFFu; });
  VERO(id == "ffffffff-ffff-4fff-bfff-ffffffffffff");
  printf("messaggi iHost: %d controlli, %d errori\n", prove, errori);
  return errori != 0;
}
