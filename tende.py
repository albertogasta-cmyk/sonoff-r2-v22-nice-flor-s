#!/usr/bin/env python3
"""Le tende Nice dal terminale, attraverso la Sonoff.

  python3 tende.py                     stato completo (uguale a: stato)
  python3 tende.py segui               dal vivo: ogni codice che passa, con un suono (accende l'ascolto)
  python3 tende.py ascolta 10          ascolta il telecomando per 10 minuti (0 = smetti); di norma l'ascolto e' spento
  python3 tende.py codici [N]          gli ultimi N codici passati, dal file sul Mac (30)
  python3 tende.py su|giu|stop 1       MUOVE la tenda 1 (o "tutte")
  python3 tende.py vai 1 40            MUOVE la tenda 1 al 40% (0 = abbassata, 100 = alzata)
  python3 tende.py posizione 1 100     corregge la posizione stimata, non muove nulla
  python3 tende.py tempi 1 34.8 30.7   tempi di corsa: su, giu' (secondi)
  python3 tende.py misura              tempi dalle pressioni del telecomando: prima "ascolta", poi giu', stop, su, stop
  python3 tende.py misura salva 3 4    scrive nella scheda quelli delle tende 3 e 4
  python3 tende.py tasti               gli ultimi 6 tasti sentiti, per intero (per studiare PRG e simili)
  python3 tende.py abbina 2 [su]       guida l'abbinamento della Sonoff alla tenda 2 (tasto: stop)
  python3 tende.py riattiva 2 40       SOLO se la scheda ha perso la memoria: tenda gia' abbinata, riparte dal codice 40
  python3 tende.py collega             ripresenta le tende all'iHost
  python3 tende.py riavvia             riavvia la Sonoff

Ogni volta che gira, salva i codici nuovi in codici.jsonl (dati privati).
La scheda ne ricorda 48 e li perde se si spegne. I codici del telecomando li sente solo mentre ascolta.
La Sonoff trasmette solo col proprio seriale, mai con quelli del telecomando.
"""
import base64
import http.client
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from urllib.parse import urlencode

from prepara import QUI, leggi_segreti

FILE = os.path.join(QUI, "codici.jsonl")
CHI = ("telecomando", "scheda", "scheda (rifiutato)", "iHost")
TASTI = {1: "su", 2: "stop", 4: "giu'"}
AZIONI_IHOST = {1: "su", 2: "stop", 3: "giu'", 4: "posizione"}
SENTITO, INVIATO, RIFIUTATO, DA_IHOST = range(4)
COL_SUO_SERIALE = 100


class Errore(Exception):
    pass


def chiedi(metodo="GET", **dati):
    with open(os.path.join(QUI, "config.json"), encoding="utf-8") as f:
        ip = json.load(f)["ip_scheda"]
    s = leggi_segreti()
    chiave = base64.b64encode(f"{s['web_utente']}:{s['web_password']}".encode()).decode()
    c = http.client.HTTPConnection(ip, 80, timeout=10)
    try:
        c.request(metodo, "/console" + ("?" + urlencode(dati) if dati else ""),
                  headers={"Authorization": "Basic " + chiave, "Content-Length": "0"})
        r = c.getresponse()
        testo = r.read().decode("utf-8", "replace")
    except (OSError, http.client.HTTPException) as e:
        raise Errore(f"la Sonoff non risponde ({e})") from e
    finally:
        c.close()
    if r.status != 200:
        raise Errore(testo or f"la Sonoff risponde {r.status}")
    return json.loads(testo) if metodo == "GET" else testo


def leggi_file():
    try:
        with open(FILE, encoding="utf-8") as f:
            return [json.loads(r) for r in f if r.strip()]
    except FileNotFoundError:
        return []


def converti(stato, adesso):
    eventi = []
    for n, ms, fatto, canale, tasto, codice, nota in stato["storico"]:
        quando = datetime.fromtimestamp(adesso - (stato["acceso_ms"] - ms) / 1000)
        eventi.append({"ora": quando.isoformat(" ", "milliseconds"), "chi": CHI[fatto], "canale": canale,
                       "tasto": tasto, "codice": codice, "nota": nota, "n": n})
    return eventi


def registra(stato, adesso=None):
    """Aggiunge al file gli eventi della scheda che non c'erano ancora. Li restituisce."""
    adesso = time.time() if adesso is None else adesso
    avvio = adesso - stato["acceso_ms"] / 1000
    vecchi = leggi_file()
    ultimo = -1
    if vecchi and abs(vecchi[-1]["avvio"] - avvio) < 60:  # stessa accensione: riparte da dove era
        ultimo, avvio = vecchi[-1]["n"], vecchi[-1]["avvio"]
    nuovi = [{**x, "avvio": round(avvio, 1)} for x in converti(stato, adesso) if x["n"] > ultimo]
    if nuovi:
        saltati = nuovi[0]["n"] - ultimo - 1
        if saltati > 0:
            print(f"(attenzione: {saltati} eventi piu' vecchi non erano gia' piu' nella scheda)")
        fd = os.open(FILE, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in nuovi)
    return nuovi


def descrivi(x):
    da_ihost = x["chi"] == CHI[DA_IHOST]
    tasto = (AZIONI_IHOST if da_ihost else TASTI).get(x["tasto"], f"tasto {x['tasto']}")
    dove = "gruppo " if x["canale"] == 0 else f"canale {x['canale']}" if x["canale"] > 4 else f"tenda {x['canale']}"
    r = f"{x['ora'][11:23]}  {x['chi']:<19} {dove:<9} {tasto:<10}"
    if x["codice"]:
        r += f" codice {x['codice']}"
    if x["chi"] == CHI[SENTITO]:
        r += "   A VUOTO: la scheda era piu' avanti" if x["nota"] < 0 else \
             f"   (prima {x['nota']} pressioni non sentite)" if x["nota"] else ""
    elif x["chi"] == CHI[INVIATO]:
        r += "   col suo seriale" if x["nota"] == COL_SUO_SERIALE else f"   ne restano {x['nota']}"
    elif x["chi"] == CHI[RIFIUTATO]:
        r += "   NON trasmesso"
    elif x["nota"]:
        r += "   rifiutato"
    return r


def mostra(s):
    ore, minuti = divmod(s["acceso_ms"] // 60000, 60)
    print(f"Sonoff accesa da {ore} h {minuti} min, Wi-Fi {s['wifi']} dBm, memoria libera {s['memoria']} byte")
    print(f"iHost: {s['ihost']}    ultimo comando: {s['ultimo_ihost']}")
    print(f"Avviso: {s['avviso']}")
    minuti = -(-s["ascolto"] // 60)
    print("Ascolto del telecomando: " + (f"acceso, ancora {minuti} min" if minuti else "spento"))
    print(f"Ultimo codice sentito dal telecomando, su qualunque canale: {s['telecomando']}\n")
    print("tenda  alzata  moto     ultimo sentito  ultimo codice  tempo  tempo")
    print("                        telecomando     scheda         su     giu'")
    for n, t in enumerate(s["tende"], 1):
        c = [str(t[k]) if t[k] else "--" for k in ("ultimo_telecomando", "ultimo_scheda")]
        d = [f"{t[k] / 10:.1f}" if t[k] else "base" for k in ("su", "giu")]
        print(f"  {n}    {t['alzata']:>3}%    {t['moto']:<8} {c[0]:<15} {c[1]:<14} {d[0]:<6} {d[1]:<5}"
              + ("" if t["proprio"] else "  NON abbinata alla Sonoff"))


def descrivi_tasto(c, nice, base):
    d = nice.decifra(int(c["dati"], 16))
    canale = d["seriale"] - base
    dove = "gruppo" if canale == 0 else f"canale {canale}" if 0 < canale < 7 else "ALTRO telecomando"
    tenuto = f"segno di tasto lasciato nelle ultime {c['tenute']}" if c["tenute"] else "senza segno di tasto lasciato"
    return (f"{dove:<10} tasto {d['tasto']:<2} contatore {d['contatore']}  {c['bit']} bit, "
            f"{c['trame']} trame in {c['ms'] / 1000:.1f} s, prima ripetizione {d['ripetizione']}, {tenuto}")


def chi_e():
    from nice import Nice
    return Nice(), int(leggi_segreti()["seriale_1"], 0) - 1


def salva_tasti(catture):
    """Contengono l'identita' del telecomando: file privato."""
    if catture:
        fd = os.open(os.path.join(QUI, "catture_tasti.jsonl"), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.writelines(json.dumps({"ora": datetime.now().isoformat(" ", "seconds"), **c}) + "\n" for c in catture)


def tasti(stato):
    """Le ultime pressioni, con i 20 bit in piu' dell'Era P."""
    nice = chi_e()
    for c in stato["catture"]:
        print(f"{c['n']:>3}  {descrivi_tasto(c, *nice)}")
    salva_tasti(stato["catture"])
    if not stato["catture"]:
        print("Nessun tasto sentito da quando la Sonoff e' accesa.")


def corse(eventi):
    """Dalle pressioni del telecomando: (tenda, "su"/"giu") -> secondi. Vale l'ultima misura buona."""
    tempi, partenza = {}, None
    for n, ms, fatto, canale, tasto, codice, nota in eventi:
        if fatto != SENTITO:
            if canale and partenza and partenza[0] == canale:
                partenza = None  # l'ha mossa anche la scheda: misura non valida
            continue
        if nota != 0:
            partenza = None
        if nota >= 0 and tasto in (1, 4):
            if not (partenza and partenza[:2] == (canale, tasto)):
                partenza = (canale, tasto, ms)
        elif tasto == 2 and partenza and partenza[0] == canale:
            tempi[canale, "su" if partenza[1] == 1 else "giu"] = (ms - partenza[2]) / 1000
            partenza = None
        elif canale != (partenza or (canale,))[0]:
            partenza = None
    return {k: v for k, v in tempi.items() if 1 <= k[0] <= 4 and 5 <= v <= 180}


def avvisa_se_sorda(stato):
    if not stato["ascolto"]:
        print("La Sonoff adesso NON ascolta il telecomando. Per sentirlo: python3 tende.py ascolta 10")


def ordina(azione, tenda=None, valore=None, **altro):
    dati = {"azione": azione, **altro}
    if tenda is not None:
        dati["tenda"] = tenda
    if valore is not None:
        dati["valore"] = valore
    for prova in range(20):
        try:
            chiedi("POST", **dati)
            break
        except Errore as e:
            if "ancora eseguendo" not in str(e) or prova == 19:
                raise
            time.sleep(0.3)
    print(" ".join(str(v) for v in dati.values()) + ": fatto")


def segui():
    print("In ascolto. Ctrl+C per uscire.")
    silenzio, visto = None, None  # conta da se': cosi' funziona anche aperto due volte
    nice, visti = chi_e(), None
    while True:
        try:
            stato = chiedi()
            registra(stato)
            if stato["ascolto"] < 60:  # si rinnova finche' "segui" e' aperto, poi si spegne da solo
                try:
                    chiedi("POST", azione="ascolta", valore=3)
                except Errore:
                    pass  # sta eseguendo un comando: si riprova al prossimo giro
            if visto is None or stato["quanti"] < visto:  # appena aperto, o Sonoff riaccesa
                visto = stato["quanti"] if visto is None else 0
            nuovi = [x for x in converti(stato, time.time()) if x["n"] >= visto]
            visto = stato["quanti"]
            fatte = stato["catture"][-1]["n"] + 1 if stato["catture"] else 0
            if visti is None or fatte < visti:
                visti = fatte if visti is None else 0
            nuove = [c for c in stato["catture"] if c["n"] >= visti]
            visti = fatte
            salva_tasti(nuove)
            for c in nuove:
                print("     tasto intero:", descrivi_tasto(c, *nice), flush=True)
            if silenzio:
                print("Sonoff di nuovo raggiungibile.")
            silenzio = None
        except Errore as e:
            if str(e) != silenzio:
                silenzio = str(e)
                print(f"{e}. Continuo a provare.")
            nuovi = []
        for x in nuovi:
            print(descrivi(x), flush=True)
        if nuovi:
            brutto = any(x["nota"] and x["chi"] == CHI[SENTITO] or x["chi"] == CHI[RIFIUTATO] for x in nuovi)
            subprocess.Popen(["afplay", f"/System/Library/Sounds/{'Basso' if brutto else 'Glass'}.aiff"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1)


def abbina(t, nome, domanda=input, pausa=time.sleep):
    """Procedura "Modo I" senza tasto PRG, uguale in tutti i manuali Nice confrontati (Era Mat, Fit, Plus, Edge):
    nuovo almeno 8 secondi, vecchio 3 volte, nuovo 1 volta. La pagina Nice dell'Era P precisa: pressioni del
    vecchio da un secondo l'una, e l'ultima del nuovo TENUTA finche' il motore si muove."""
    tasto = {"stop": 2, "su": 1, "giu": 4}.get(nome)
    if tasto is None:
        raise Errore("il tasto deve essere stop, su o giu")
    s = chiedi()
    tenda = s["tende"][t - 1]
    # Uno STOP tenuto a lungo da un telecomando GIA' memorizzato apre la programmazione del motore (finecorsa!).
    if tenda["proprio"]:
        raise Errore(f"la tenda {t} e' gia' abbinata: ripetere aprirebbe la programmazione del motore, con rischio "
                     "per i finecorsa. Non serve rifarlo")
    print(f"""Abbinamento della Sonoff alla tenda {t}, tasto {nome}.
Prima di cominciare:
  - porta la tenda {t} a META' CORSA col telecomando, lontana da tutt'e due i finecorsa, e fermala;
  - tieni il telecomando a un metro dalla Sonoff, con SOLO il canale {t} selezionato;
  - se puoi, togli corrente agli altri motori Nice.
Per annullare in qualunque momento: non toccare niente per 60 secondi, il motore fa 6 movimenti ed esce.""")
    domanda("Quando la tenda e' ferma a meta', premi Invio: ")

    def aspetta(partenza, quante, giri):
        """Conta col contatore del telecomando, che non salta: vale anche per una pressione non sentita."""
        contate, zitto = 0, 0
        for _ in range(giri):
            pausa(0.5)
            ora = chiedi()["telecomando"] - partenza
            zitto = zitto + 1 if ora == contate else 0
            if ora != contate:
                contate = ora
                print("   sentito" if quante == 1 else f"   contate {contate}")
            if contate >= quante and zitto >= 3:  # un secondo e mezzo senza altre pressioni
                break
        return contate

    ordina("ascolta", valore=10)
    pausa(1)
    # Una pressione a vuoto per allineare il conto: dopo, ogni numero e' certo.
    print(f"0. Prova di ascolto: premi UNA volta {nome.upper()} sul canale {t}.")
    if aspetta(chiedi()["telecomando"], 1, 60) < 1:
        raise Errore("non ho sentito il telecomando: avvicinalo alla Sonoff e ricomincia")
    print("1. Fermo cosi': la Sonoff tiene premuto il tasto per 10 secondi. NON premere niente...")
    prima = chiedi()["telecomando"]
    ordina("abbina", t, tasto, trame=80)  # 10 secondi
    pausa(11)
    print(f"2. ADESSO premi 3 volte {nome.upper()}, canale {t}: tieni un secondo, lascia un secondo. Tre e basta.")
    contate = aspetta(prima, 3, 60)
    if contate != 3:
        raise Errore(f"ho contato {contate} pressioni invece di 3. Aspetta 60 secondi senza toccare nulla (il motore fa "
                     "6 movimenti), poi ricomincia")
    ordina("abbina", t, tasto, trame=40)  # 5 secondi
    print("3. La Sonoff tiene premuto per 5 secondi. GUARDA IL MOTORE.")
    pausa(6)
    if domanda("Ha fatto 3 movimenti (o 3 bip)? (si/no) ").strip().lower() not in ("si", "s", "sì"):
        print("Non abbinata: resta tutto come prima. Aspetta un minuto prima di riprovare.")
        return
    ordina("abbinata", t, 1)
    print(f"Tenda {t} abbinata. Provala guardandola: python3 tende.py giu {t}, poi stop {t}.")


def numero(testo, minimo, massimo):
    try:
        v = float(testo.replace(",", "."))
    except ValueError:
        v = None
    if v is None or not minimo <= v <= massimo:
        raise Errore(f"\"{testo}\" non va bene: serve un numero da {minimo} a {massimo}")
    return v


def main(a):
    comando, resto = (a[0], a[1:]) if a else ("stato", [])
    quanti = {"stato": (0,), "segui": (0,), "codici": (0, 1), "su": (1,), "giu": (1,), "stop": (1,), "vai": (2,),
              "posizione": (2,), "tempi": (3,), "misura": (0, 2, 3, 4, 5), "abbina": (1, 2), "riattiva": (2,), "ascolta": (1,), "tasti": (0,), "collega": (0,), "riavvia": (0,)}
    if comando not in quanti or len(resto) not in quanti[comando]:
        raise SystemExit(__doc__)
    if comando == "segui":
        return segui()
    if comando in ("su", "giu", "stop"):
        for t in range(1, 5) if resto[0] == "tutte" else [int(numero(resto[0], 1, 4))]:
            ordina(comando, t)
    elif comando in ("vai", "posizione"):
        ordina(comando, int(numero(resto[0], 1, 4)), numero(resto[1], 0, 100))
    elif comando == "tempi":
        t, su, giu = int(numero(resto[0], 1, 4)), numero(resto[1], 5, 180), numero(resto[2], 5, 180)
        ordina("tempo_su", t, su)
        ordina("tempo_giu", t, giu)
    elif comando == "abbina":
        abbina(int(numero(resto[0], 1, 4)), resto[1] if len(resto) > 1 else "stop")
    elif comando == "riattiva":
        ordina("abbinata", int(numero(resto[0], 1, 4)), int(numero(resto[1], 1, 65535)))
    elif comando == "ascolta":
        ordina("ascolta", valore=int(numero(resto[0], 0, 60)))
    elif comando in ("collega", "riavvia"):
        ordina(comando)
    stato = chiedi() if comando in ("stato", "codici", "misura", "tasti") else None
    if stato:
        registra(stato)
    if comando == "stato":
        mostra(stato)
    elif comando == "codici":
        for x in leggi_file()[-int(numero(resto[0], 1, 100000) if resto else 30):]:
            print(x["ora"][:10], descrivi(x))
    elif comando == "tasti":
        avvisa_se_sorda(stato)
        tasti(stato)
    elif comando == "misura":
        avvisa_se_sorda(stato)
        tempi = corse(stato["storico"])
        for t in range(1, 5):
            print(f"tenda {t}:  " + "   ".join(f"{v} {tempi[t, v]:.1f} s" if (t, v) in tempi else f"{v} --" for v in ("giu", "su")))
        if resto and resto[0] != "salva":
            raise SystemExit(__doc__)
        scelte = {int(numero(x, 1, 4)) for x in resto[1:]}
        for (t, v), secondi in sorted(tempi.items()):
            if t in scelte:
                ordina("tempo_" + v, t, round(secondi, 1))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Errore as e:
        sys.exit(f"Errore: {e}")
    except KeyboardInterrupt:
        print()
