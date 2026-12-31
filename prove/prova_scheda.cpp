// Il codice vero della scheda (tende.h): si decifra ogni trama che trasmetterebbe, e si controlla quando ascolta.
#include <vector>
#include <Arduino.h>
#include "../scheda/codes.h"
#include "../scheda/flor_s.h"
#include "../scheda/tabelle.h"
#include "../scheda/cercatore.h"
#include "../scheda/seriali.h"
#include "../scheda/tende.h"
#include <cstdio>
static int errori = 0, prove = 0;
#define VERO(x) do { prove++; if (!(x)) { errori++; printf("ERRORE riga %d: %s\n", __LINE__, #x); } } while (0)
static const uint32_t B = 0x1000000, P = 0x5000000;  // telecomando e Sonoff, inventati

static void in_aria(const std::vector<int32_t> &v) {  // quello che uscirebbe dal ricevitore
  auto fronte = [](bool alto) { if (alto != livello_rx) { livello_rx = alto; if (interrupt) interrupt(); } };
  us_finti += 16000;
  for (int x : v) { fronte(x > 0); us_finti += x > 0 ? x : -x; tende::giro(); }
  fronte(false);
}
static void pressione(uint32_t seriale, uint16_t codice, int tasto) {
  for (int r = 1; r <= 6; r++)
    in_aria(flor_s::impulsi(flor_s::codifica(seriale, codice, tasto, r, nice::tab_decode, nice::tab_ki)));
  for (int i = 0; i < 60; i++) { us_finti += 10000; tende::giro(); }
}
// Preme un tasto e restituisce il seriale trasmesso, 0 se tace.
static uint32_t premi(int t, int tasto, uint16_t *quale = nullptr) {
  uint16_t codice = 0; uint32_t seriale = 0;
  if (!tende::prepara(t, tasto, codice)) return 0;
  for (int i = 0; i < tende::ripetizioni; i++) {
    const auto v = tende::trama(codice, tasto, i);
    const auto g = flor_s::leggi(v);
    const auto d = flor_s::decifra(g.trama, nice::tab_decode, nice::tab_ki);
    if (!d.valida || d.contatore != codice || d.tasto != tasto || (i && d.seriale != seriale)) { VERO(false); }
    seriale = d.seriale; in_aria(v);
  }
  tende::finito();
  if (quale) *quale = codice;
  return seriale;
}

int main() {
  tende::subito(); tende::prepara_ultimi(); tende::prepara_propri(P); tende::base_telecomando = B;
  // Mai abbinata (o memoria persa): tace con ogni tasto, stop compreso. Prima usava i seriali del telecomando.
  for (int t = 0; t < 4; t++) for (int tasto : {1, 2, 4}) VERO(premi(t, tasto) == 0 && !tende::permesso(t));
  VERO(tende::avviso.find("non abbinata") != std::string::npos && tende::da_fermare == 15);
  // Abbinate: solo il proprio seriale, codici in fila, sei trame.
  tende::propri = {{7, 12, 5, 6}, 15};
  uint16_t c = 0;
  for (int t = 0; t < 4; t++) for (int tasto : {1, 2, 4}) VERO(premi(t, tasto, &c) == P + 1 + t && tende::ripetizioni == 6);
  VERO(c == 8 && tende::propri.prossimo[0] == 10 && tende::avviso == "nessuno");
  // I dati salvati dalla versione precedente si rileggono uguali.
  tende::propri = {}; tende::prepara_propri(P); VERO(tende::propri.prossimo[1] == 15 && tende::propri.attivo == 15);
  // Seriale del telecomando messo per sbaglio come proprio: tace, anche in abbinamento.
  tende::base_propria = B;
  for (int t = 0; t < 4; t++) { tende::abbina = 80; VERO(premi(t, 2) == 0 && !tende::permesso(t) && premi(t, 1) == 0); }
  tende::base_propria = P;
  // Di norma e' sorda; ascolta solo su richiesta, per il tempo chiesto, e non mentre trasmette.
  static int seguite = 0; tende::segui = [](uint8_t, uint8_t) { seguite++; };
  VERO(!interrupt); pressione(B + 2, 6000, 4); VERO(tende::contatori.telecomando == 0 && seguite == 0);
  tende::ascolta(3); VERO(interrupt && tende::resta_in_ascolto() > 170);
  pressione(B + 2, 6001, 4); VERO(tende::contatori.telecomando == 6001 && tende::ultimi.telecomando[1] == 6001 && seguite == 1);
  const uint32_t n = tende::quante_catture; VERO(premi(1, 2) == P + 2 && tende::quante_catture == n && interrupt);
  pressione(B + 3, 6002, 2); VERO(seguite == 2);
  us_finti += 181000000; tende::giro(); VERO(!interrupt && tende::resta_in_ascolto() == 0);
  pressione(B + 3, 6003, 2); VERO(seguite == 2 && premi(2, 4) == P + 3);
  // Mai sentito prima: il primo codice vale anche se e' alto, e non conta pressioni perse.
  tende::contatori = {}; tende::ascolta(1); pressione(B + 1, 50000, 1);
  VERO(tende::contatori.telecomando == 50000 && tende::storico[(tende::quanti - 1) % tende::RICORDI].nota == 0);
  tende::ascolta(5); tende::ascolta(0); VERO(!interrupt);
  printf("scheda: %d controlli, %d errori\n", prove, errori);
  return errori != 0;
}
