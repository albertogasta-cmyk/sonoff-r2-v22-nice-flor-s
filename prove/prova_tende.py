"""tende.py contro una Sonoff finta: file dei codici, misure e ordini."""
import contextlib
import io
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tende as t  # noqa: E402

t.FILE = os.path.join(tempfile.mkdtemp(), "codici.jsonl")
tenda = {"proprio": False, "alzata": 100, "moto": "ferma", "su": 0, "giu": 307,
         "ultimo_telecomando": 5298, "ultimo_scheda": 0}
S = {"acceso_ms": 100000, "memoria": 20000, "wifi": -55, "telecomando": 5302, "ascolto": 0, "avviso": "nessuno", "ihost": "collegato",
     "ultimo_ihost": "nessuno", "tende": [dict(tenda) for _ in range(4)], "quanti": 0, "storico": []}
ordini = []


def finta(metodo="GET", **dati):
    if metodo == "GET":
        return S
    ordini.append(dati)
    return "fatto"


t.chiedi = finta


def lancia(*a):
    with contextlib.redirect_stdout(io.StringIO()) as f:
        t.main(list(a))
    return f.getvalue()


def rifiutato(*a):
    try:
        lancia(*a)
    except (t.Errore, SystemExit):
        return True
    return False


assert "5298" in lancia() and "30.7" in lancia("stato") and "base" in lancia("stato")
# File: niente doppioni nella stessa accensione, si riparte dopo un riavvio, si segnalano i buchi.
S["storico"] = [[0, 1000, 0, 2, 4, 5301, 0], [1, 31700, 0, 2, 2, 5302, 0]]
assert len(t.registra(S, 1000.0)) == 2 and t.registra(S, 1000.2) == [] and len(t.leggi_file()) == 2
S["storico"].append([2, 36000, 0, 2, 1, 5303, 0]); S["acceso_ms"] = 101000
assert [x["codice"] for x in t.registra(S, 1001.1)] == [5303]
assert oct(os.stat(t.FILE).st_mode & 0o777) == "0o600"
prima = dict(S); S.update(acceso_ms=5000, storico=[[7, 100, 1, 1, 1, 5240, -1], [8, 200, 2, 1, 1, 0, -3], [9, 300, 3, 1, 3, 0, -1]])
with contextlib.redirect_stdout(io.StringIO()) as f:
    assert len(t.registra(S, 5000.0)) == 3
assert "7 eventi" in f.getvalue()
r = lancia("codici")
assert "scheda              tenda 1   su         codice 5240   ne restano -1" in r and "NON trasmesso" in r and "rifiutato" in r, r
assert len(lancia("codici", "2").splitlines()) == 2
# Misure: comprese quelle con una pressione persa, a vuoto, o con la scheda di mezzo.
T = lambda *e: t.corse([[n, int(ms * 1000), *x] for n, (ms, *x) in enumerate(e)])
assert T((0, 0, 2, 4, 1, 0), (30.7, 0, 2, 2, 2, 0), (35, 0, 2, 1, 3, 0), (69.8, 0, 2, 2, 4, 0)) == {(2, "giu"): 30.7, (2, "su"): 34.8}
assert T((0, 0, 1, 4, 1, 0), (30, 0, 1, 2, 3, 1)) == {} and T((0, 0, 1, 4, 1, -1), (30, 0, 1, 2, 2, 0)) == {}
assert T((0, 0, 1, 4, 1, 0), (5, 1, 1, 1, 9, 0), (30, 0, 1, 2, 2, 0)) == {} and T((0, 0, 1, 4, 1, 0), (30, 0, 3, 2, 2, 0)) == {}
assert T((0, 0, 1, 4, 5, 2), (30, 0, 1, 2, 6, 0)) == {(1, "giu"): 30}  # il buco era prima della partenza
# Ordini
S.update(storico=[[0, 0, 0, 2, 4, 1, 0], [1, 30700, 0, 2, 2, 2, 0]], acceso_ms=40000)
ordini.clear(); lancia("misura"); assert ordini == []
lancia("misura", "salva", "3"); assert ordini == []
lancia("misura", "salva", "2"); assert ordini == [{"azione": "tempo_giu", "tenda": 2, "valore": 30.7}], ordini
ordini.clear(); lancia("tempi", "1", "34,8", "30.7"); lancia("su", "tutte"); lancia("vai", "3", "40"); lancia("posizione", "1", "100"); lancia("collega")
assert ordini == [{"azione": "tempo_su", "tenda": 1, "valore": 34.8}, {"azione": "tempo_giu", "tenda": 1, "valore": 30.7}] + \
    [{"azione": "su", "tenda": n} for n in (1, 2, 3, 4)] + [{"azione": "vai", "tenda": 3, "valore": 40.0},
     {"azione": "posizione", "tenda": 1, "valore": 100.0}, {"azione": "collega"}], ordini
ordini.clear()
assert all(rifiutato(*a) for a in (("su",), ("su", "5"), ("su", "x"), ("vai", "1", "101"), ("tempi", "1", "2", "30"), ("boh",), ("misura", "boh", "2"), ("misura", "salva"), ("su", "0")))
assert ordini == []
# Abbinamento: la Sonoff manda l'ultima pressione solo dopo tre del telecomando, ne' una di piu' ne' una di meno.
def scena(pressioni, risposta="si", allinea=(107,)):
    """allinea = la pressione di prova (qui dopo 6 non sentite); pressioni = contatore a ogni controllo, dopo gli 8 secondi."""
    ordini.clear()
    S["telecomando"] = 100
    passi = {"ora": iter(allinea)}

    def pausa(s):
        if s == 11:
            passi["ora"] = iter(pressioni)
        elif s == 0.5:
            S["telecomando"] = next(passi["ora"], S["telecomando"])
    risposte = iter(["", risposta])
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            t.abbina(2, "stop", lambda m: next(risposte), pausa)
        except t.Errore as e:
            return [o["azione"] for o in ordini][1:], str(e)
    assert ordini.pop(0) == {"azione": "ascolta", "valore": 10}  # senza, non sentirebbe le pressioni da contare
    return [o["azione"] for o in ordini], None


assert scena([107, 108, 108, 109, 110]) == (["abbina", "abbina", "abbinata"], None)
assert ordini[0] == {"azione": "abbina", "trame": 80, "tenda": 2, "valore": 2} and ordini[1]["trame"] == 40 and ordini[2] == {"azione": "abbinata", "tenda": 2, "valore": 1}
assert scena([108, 109, 110], "no")[0] == ["abbina", "abbina"]
assert scena([110])[0] == ["abbina", "abbina", "abbinata"]  # due non sentite ma contate lo stesso
assert scena([108, 109])[0] == ["abbina"]  # solo due
assert scena([109, 110, 110, 111])[0] == ["abbina"]  # la quarta arriva dopo, come il 30 dicembre
assert scena([108, 109, 110], allinea=())[0] == []  # telecomando mai sentito
ordini.clear(); lancia("riattiva", "3", "40"); lancia("ascolta", "0")
assert ordini == [{"azione": "abbinata", "tenda": 3, "valore": 40}, {"azione": "ascolta", "valore": 0}]
assert "spento" in lancia("stato") and "NON ascolta" in lancia("misura"); S["ascolto"] = 61; assert "ancora 2 min" in lancia("stato")
# Coi seriali del telecomando non si torna indietro.
assert rifiutato("proprio", "3", "no") and rifiutato("riattiva", "3", "0") and rifiutato("ascolta", "61") and rifiutato("abbina", "2", "boh")
assert lancia("stato").count("NON abbinata") == 4; S["tende"][1]["proprio"] = True; assert lancia("stato").count("NON abbinata") == 3
assert scena([108, 109, 110])[0] == [] and "gia' abbinata" in scena([108, 109, 110])[1]  # mai uno stop lungo a un motore che ci conosce
print("comando da terminale: tutto a posto")
